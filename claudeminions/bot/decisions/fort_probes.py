"""Who holds a rival's fort: a besieger is not shown it, so before we storm one of our captains goes in alone, looks and runs.

The battle report of a storm names everybody inside, however few we were, and the siege goes on outside: docs/bot/findings.md, "One captain looks
into a fort". Until somebody has looked we reckon with as many mages as rivals usually have in there.
"""
from __future__ import annotations

from collections import Counter

from ...battles import fort_sieges
from ...dominions import game_tables, order_codes
from ...dominions.order_file import Commander
from ..questions import fight_outcome, situation, unit_strength
from . import mage_strength
from .month import Month
from .swappable_parts import Part

FRESH = 3                       # months for which we believe what we saw
MAGES_A_MONTH = 0.08            # so many mages more are in a rival's fort with every month of the game, on average
TYPICAL = 660                   # gold in soldiers that a mage is as good as, if we have none of our own to compare with

FORT_PROBES = Part("fort_probes", "whether somebody looks into a fort before it is stormed", keeps=("inside", "leaders inside", "looked inside", "sent inside", "storming", "probing"), usual="one captain")


def seen(m: Month, land: int) -> Counter | None:
    """Everybody whom we saw in there last, less the dead. None if we never did."""
    kinds = m.memory.get("inside", {}).get(str(land))
    return None if kinds is None else Counter({int(k): n for k, n in kinds.items()})


def soldiers(m: Month, land: int) -> Counter:
    return Counter({k: n for k, n in (seen(m, land) or {}).items() if not game_tables.kind(k).mage})


def mages(m: Month, land: int) -> float:
    """The gold in soldiers that the mages inside are as good as. Until we have seen them, he is taken to have as many for
    his income of all months as we have for ours, shared out over the forts that the graphs count. Without graphs, as many as rivals usually have. We
    don't know their spells and take ours."""
    if (there := seen(m, land)) is not None:
        return sum(n * mage_strength.skill(m, game_tables.kind(k).levels) for k, n in there.items() if game_tables.kind(k).mage)
    own = [mage_strength.worth(m, c) for c in (m.casters or {}).values()]
    v = m.view
    whose = holder(m, land)
    earned = lambda nation: sum(row.income or 0 for row in v.scores.get(nation, ()))       # noqa: E731
    if own and earned(whose) and earned(m.f.nation):
        return sum(own) * earned(whose) / earned(m.f.nation) / max(1, v.scores[whose][-1].forts)
    return MAGES_A_MONTH * m.f.turn * (sum(own) / len(own) if own else TYPICAL)


def god(m: Month, land: int) -> float:
    """The gold in soldiers that a rival's god is as good as whom we saw in there, the same as in the open (`fight_outcome.GOD`)."""
    if m.view.gods.get(holder(m, land)) not in m.memory.get("leaders inside", {}).get(str(land), ()):
        return 0.0
    alone = sum((seen(m, land) or {}).values()) == 1
    return (fight_outcome.GOD_ALONE if alone else fight_outcome.GOD) * unit_strength.PER_HEALTH / unit_strength.WORTH_OF_GOLD


def holds(m: Month, land: int) -> float:
    """What a rival's fort holds against a storm, in gold of soldiers."""
    return fort_sieges.defence(m.view.reports[land].fort, soldiers(m, land), mages(m, land)) + god(m, land)


def holder(m: Month, land: int) -> int | None:
    """Whose fort it is: a land that we besiege counts as ours."""
    return m.view.holders.get(land) if land not in m.view.mine else m.f.facts(land)["fort_holder"]


def looked(m: Month, land: int) -> bool:
    """Whether somebody of ours went in lately. Now and then the game reports no fight of a captain alone: then nobody is sent after him, and we go by the guess."""
    return m.f.turn - max(m.memory.get(what, {}).get(str(land), -FRESH - 1) for what in ("looked inside", "sent inside")) <= FRESH


def goes_in(m: Month, land: int) -> None:
    """Whoever storms sees who is there, if it comes to the storm: `learn_from_battles` writes it into "looked inside"."""
    m.memory.setdefault("storming", {})[str(land)] = m.f.turn


@FORT_PROBES.version("nobody")
def nobody(m: Month, team: list[Commander]) -> bool:
    """The army storms without having looked."""
    return False


@FORT_PROBES.version("one captain")
def one_captain(m: Month, team: list[Commander]) -> bool:
    """Before a breached fort into which nobody has looked lately, the captain whom the army misses least goes in without soldiers and runs at once. The
    others take his men over and wait. False if there is nothing to find out or nobody to send."""
    land = team[0].unit.province
    if looked(m, land) or not (who := spare(m, land)):
        return False
    men = Counter(u.kind for u in situation.led(m.view, who))
    if men:
        m.do({"do": "dismiss", "who": who.number}, quiet=True)
        for c in sorted(others(m, land, who), key=lambda c: -room(m, c)):
            take, left = Counter(), room(m, c)
            for kind in sorted(men, key=lambda k: -game_tables.gold(k)):
                if some := min(men[kind], left):
                    take[kind], left = some, left - some
            if take and m.do({"do": "gather", "who": c.number, "troops": {str(k): n for k, n in take.items()}}, quiet=True):
                men -= take
    m.do({"do": "battle script", "who": who.number, "steps": []},
         {"do": "battle place", "who": who.number, "order": "retreat", "x": -order_codes.SQUAD_X}, quiet=True)
    m.all([who], "storm")
    if who.number not in m.moved:
        return False
    goes_in(m, land)
    m.memory.setdefault("probing", []).append(who.number)
    m.memory.setdefault("sent inside", {})[str(land)] = m.f.turn
    return True


def spare(m: Month, land: int) -> Commander | None:
    """Whose going costs least: soldiers whom nobody else there can lead stay out of the next storm, and he may not get away. An army with a single
    captain has none to spare."""
    def cost(c: Commander) -> float:
        left = len(situation.led(m.view, c)) - sum(room(m, x) for x in others(m, land, c))
        each = sum(game_tables.gold(u.kind) for u in situation.led(m.view, c)) / max(1, len(situation.led(m.view, c)))
        return max(0, left) * each + game_tables.gold(c.unit.kind, True)
    can = [c for c in captains(m, land) if c.number not in m.moved and not any(game_tables.kind(u.kind).needs_leader_for for u in m.f.army(c))
           and any(m.f.army(x) or room(m, x) >= len(situation.led(m.view, c)) for x in others(m, land, c))]
    return min(can, key=lambda c: (cost(c), len(m.f.army(c)), c.number), default=None)


def captains(m: Month, land: int) -> list[Commander]:
    return [c for c in m.f.commanders if c.unit.province == land and not game_tables.kind(c.unit.kind).mage and c.name != m.view.gods.get(m.f.nation)
            and c.number != m.memory.get("prophet")]


def others(m: Month, land: int, who: Commander) -> list[Commander]:
    """The captains who stay outside with the army."""
    return [c for c in captains(m, land) if c.number != who.number and game_tables.kind(c.unit.kind).leads]


def room(m: Month, c: Commander) -> int:
    return max(0, situation.leads(m.view, c) - len(situation.led(m.view, c)))


def back(m: Month) -> None:
    """Whoever looked into a fort last month no longer runs from a fight: the order stays with a commander until he gets another."""
    if mine := m.memory.pop("probing", []):
        m.do(*({"do": "battle place", "who": c.number} for c in m.f.commanders if c.number in mine), quiet=True)
