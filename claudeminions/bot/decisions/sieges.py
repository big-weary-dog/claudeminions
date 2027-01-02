"""What an army does before the walls of a rival's fort, and who comes to help it."""
from __future__ import annotations

from collections import Counter

from ...battles import fort_sieges
from ...dominions import order_codes
from ...dominions.order_file import Commander
from ..questions import unit_strength
from . import army_moves, battle_mages, fort_probes, mage_strength
from .mage_strength import MAGE_STRENGTH
from .march_range import Range
from .month import Month
from .swappable_parts import Part

SURE, WANTED = 0.7, 0.8         # the chance from which we storm, and the one for which we call others
FAR = 3                         # months that the others may march
UNHARMED = "is unharmed, we need more men to breach it"      # what the game tells us in every month in which our siege does nothing to the walls

DAMAGED = {"unharmed": (0.97, 1.0), "going very slowly": (0.97, 1.0), "undamaged": (0.97, 1.0), "hardly damaged": (0.95, 0.98), "lightly damaged": (0.85, 0.95),
           "moderately damaged": (0.5, 0.85), "severely damaged": (0.15, 0.5), "critically damaged": (0.01, 0.15)}     # and what is left of them, by its words (99 months of sieges)

SIEGE = Part("siege", "whether an army before a rival's fort storms, waits, or leaves, and whether others come to help", usual="by odds")
PULLS = 40                  # portions in which campaign.py says what tearing down walls is worth


def worth_at_walls(m: Month, land: int, pull: float) -> float:
    """What it is worth, on the scale of the war plan, to have so much more *pull* at a rival's walls from this land. Every further portion less."""
    out = 0.0
    for each in m.memory.get("sappers", {}).get(str(land), []):
        out += each * min(pull, PULLS)
        pull -= min(pull, PULLS)
    return out


def men(m: Month, team: list[Commander]) -> Counter:
    heads = {c.number for c in team}
    return Counter(u.kind for c in team for u in m.f.army(c) if u.number not in heads)


def hopeless(m: Month, land: int) -> bool:
    """Whether all our men there will never breach the fort: too weak even for its own men, or the game says that they did nothing to the walls."""
    if any(n.province == land and UNHARMED in n.text for n in m.view.news):
        return True
    ours = Counter(u.kind for u in m.f.units.values() if u.province == land and u.owner == m.f.nation)
    return fort_sieges.months_to_breach(m.f.facts(land)["fort"], ours) is None


def damage(m: Month, land: int) -> tuple[float, float] | None:
    """Between which shares of a rival's walls what we besiege has left, as the game tells us each month. None if it says nothing of it."""
    return next((share for n in m.view.news if n.province == land for words, share in DAMAGED.items() if words in n.text), None)


def mended_faster(m: Month, land: int) -> bool:
    return any(n.province == land and "repairing the fort faster" in n.text for n in m.view.news)


def breached(m: Month, team: list[Commander]) -> bool:
    land = team[0].unit.province
    return not m.f.why_not(team[0], order_codes.STORM) and not damage(m, land) and not mended_faster(m, land)


def lined_up(m: Month, team: list[Commander]) -> bool:
    """Whether they stand before a rival's fort. Either way they stand in order of battle."""
    for c in team:
        army_moves.arrange(m, c, men=any(m.f.army(x) for x in team))
    return m.f.besieges(team[0].unit.province)


def give(m: Month, team: list[Commander], order: str) -> bool:
    land = team[0].unit.province
    if order == "storm":
        fort_probes.goes_in(m, land)
    m.all(battle_mages.before_walls(m, team, men(m, team), fort_probes.soldiers(m, land), order == "storm") if m.casters else team, order)
    return True


@SIEGE.version("at once")
def at_once(m: Month, team: list[Commander]) -> bool:
    """Whoever stands there storms as soon as the walls are breached, a small army four times in ten, and leaves only what it can never breach.
    True if they have their orders."""
    if not lined_up(m, team) or not (down := breached(m, team)) and hopeless(m, team[0].unit.province):
        return False
    return give(m, team, "storm" if down and (unit_strength.army(m.view, team) > 1500 or m.chance(0.4)) else "defend")


@SIEGE.version("by odds")
def by_odds(m: Month, team: list[Commander]) -> bool:
    """Storms only with a good chance, and after somebody has looked inside. Until then they wait before the walls, and the nearest armies are called if with them it would be enough."""
    if not lined_up(m, team):
        return False
    land, ours = team[0].unit.province, men(m, team)
    mages = (MAGE_STRENGTH(m, team, storm=True) - 1) * mage_strength.gold(m, team) if m.casters else 0.0
    down, chance = breached(m, team), fort_sieges.chance_to_storm(m.f.facts(land)["fort"], ours, fort_probes.soldiers(m, land), mages, fort_probes.mages(m, land))
    if chance < SURE:
        m.short[land] = ours
    if not down and hopeless(m, land):
        return False                                # `reinforce` keeps them there if others come
    if down and fort_probes.FORT_PROBES(m, team):
        return give(m, [c for c in team if c.number not in m.moved], "defend")
    return give(m, team, "storm" if down and chance >= SURE else "defend")


def reinforce(m: Month, teams: list[list[Commander]]) -> list[list[Commander]]:
    """Sends mages and the nearest *teams* to the sieges that lack strength, as few soldiers as it takes, and gives back the others. Nobody goes where
    all who are near would not be enough."""
    go = Range(m)
    for land, ours in sorted(m.short.items(), key=lambda x: -sum(x[1].values())):
        fort, foes = m.f.facts(land)["fort"], fort_probes.soldiers(m, land)
        left = battle_mages.breach_in(m, land, ours, foes) if m.casters else 0
        ways = [(way[0], -fort_sieges.gold(more), i, way[1], more) for i, team in enumerate(teams)
                if (way := go.paths(land, team).get(team[0].unit.province)) and 0 < way[0] <= FAR and (more := men(m, team))]
        ways.sort(key=lambda x: x[:3])
        for n in range(len(ways) + 1):
            ours = ours + ways[n - 1][4] if n else ours
            mages, worth = battle_mages.for_storm(m, land, ours, foes) if m.casters else ([], 0.0)
            if fort_sieges.chance_to_storm(fort, ours, foes, worth, fort_probes.mages(m, land)) < (WANTED if n else SURE):
                continue
            battle_mages.to_siege(m, land, mages, left)
            for _, _, i, step, _ in ways[:n]:
                m.all(teams[i], "move", to=step)
            for here in [t for t in teams if t[0].unit.province == land]:
                m.all(here, "defend")
            teams = [t for i, t in enumerate(teams) if i not in {x[2] for x in ways[:n]} and t[0].unit.province != land]
            break
    return teams
