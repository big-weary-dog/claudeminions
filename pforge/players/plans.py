"""The longer view of a scripted player: which mages to hire, where a fort belongs, and what the mages work towards.

The rules are the usual advice of experienced players. The numbers behind them, such as spell levels, paths and
resources, are read from the game's own files.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from . import brief, gamedata, steward
from .dials import Dials
from .gamedata import PATHS
from .orders import FORT_GOLD

# Spells worth working towards, and how much. The ones a computer player casts well by itself count most: straight damage,
# raising soldiers, and blessings for a whole army.
BATTLE = {
    "Lightning Bolt": 4, "Fireball": 5, "Magma Bolts": 5, "Acid Bolt": 4, "Cold Blast": 3, "Geyser": 2, "Mind Burn": 3,
    "Thunder Strike": 8, "Blade Wind": 6, "Fire Cloud": 6, "Acid Rain": 6, "Falling Fires": 9, "Orb Lightning": 6, "Gifts from Heaven": 7,
    "Shadow Blast": 7, "Nether Darts": 7, "Rain of Stones": 6, "Wrathful Skies": 7, "Paralyze": 5, "Soul Slay": 7, "Enslave Mind": 8,
    "Raise Skeletons": 6, "Horde of Skeletons": 10, "Flaming Arrows": 7, "Strength of Giants": 4, "Weapons of Sharpness": 7,
    "Soldiers of Steel": 6, "Legions of Steel": 8, "Wooden Warriors": 7, "Marble Warriors": 8, "Body Ethereal": 4, "Swarm": 5,
    "Curse of Stones": 5, "Destruction": 4, "Howl": 5, "Foul Vapors": 7, "Tangle Vines": 2, "Quickness": 3}
SEARCHES = {"Dark Knowledge": 4, "Auspex": 4, "Gnome Lore": 4, "Haruspex": 4, "Voice of Apsu": 4, "Augury": 4}     # find magic sites from afar
SCHOLARS = 4                                            # an item that helps research, for each one we could forge


@dataclass(frozen=True)
class Goal:
    name: str
    school: str
    level: int
    value: float
    battle: bool = False


# mages

def research(kind: gamedata.Kind) -> float:
    """What one of them adds to research a month, roughly: something for being a mage and more for each level."""
    if not kind.mage:
        return 0
    chances = sum(chance / 100 for path, chance in kind.magic if path >= 10)
    return max(0, 5 + 2 * (sum(n for p, n in kind.levels.items() if p != "holy") + chances) + kind.value(gamedata.RESEARCH_BONUS))


def mage(view, province: int, purse: int, wanted: dict[str, int] | None = None) -> tuple[int, int] | None:
    """The best mage to hire here. A commander's place is scarce, so with a full purse the strong ones are worth their price."""
    can = [(gamedata.kind(k), price) for k, price in brief.hiring(view, province)["commanders"].items() if price <= purse]
    dear = 0.045 if purse < 500 else 0.025 if purse < 1000 else 0.012

    def value(x):
        k, price = x
        paths = sum(1.5 for p, n in (wanted or {}).items() if k.levels.get(p, 0) >= n)
        return (research(k) + paths) / (1.6 if k.slow else 1) - dear * price
    best = max((x for x in can if x[0].mage), key=value, default=None)
    return (best[0].number, best[1]) if best else None


# forts and laboratories

def forts(view) -> list[int]:
    return [n for n in view.mine if view.reports[n].fort or view.reports[n].building]


def income(view) -> int:
    rows = view.scores.get(view.orders.nation)
    return rows[-1].income if rows else 400


def fort_sites(view) -> list[int]:
    """Own provinces where a fort would do most, best first.

    A fort frees the other half of its own province's resources and draws on the neighbours that have none themselves. Two
    forts that share neighbours take from the same pot, and a fort next door takes the whole province out of it. So
    a place next to a fort is only used when there is no other and the gold is there: its laboratory still trains mages.
    """
    have, me = forts(view), view.orders.nation
    circles = {n: set(view.links.get(n, [])) for n in have}
    iron = lambda n: (view.reports[n].resources or 0) if n in view.reports else 0            # noqa: E731
    out = []
    for n in view.mine:
        now = view.reports[n]
        if n in have or now.fort_holder != me or (now.unrest or 0) > 40:
            continue
        inside = sum(n in c for c in circles.values())
        ring = [m for m in view.links.get(n, []) if m not in have]
        shared = [m for m in ring if any(m in c for c in circles.values())]
        value = iron(n) + 0.3 * sum(iron(m) if m in view.mine else 40 for m in ring) - 0.6 * sum(max(iron(m), 60) for m in shared)
        value += (now.population or 0) / 150 + (60 if now.throne else 0) + (25 if now.lab else 0)
        value -= 60 * sum((view.holders.get(m) or 0) > 4 and m not in view.mine for m in ring)
        out.append((inside, value, n))
    free = [x for x in out if not x[0]]
    if not free and view.orders.turn >= 4 and view.orders.gold > 0.3 * FORT_GOLD:
        free = [x for x in out if x[0] == 1]
    return [n for _, _, n in sorted(free, reverse=True)]


def forts_wanted(view, eager: int, mages: int = 0, dials: Dials = Dials()) -> int:
    """How many forts to have by now. Each one with a laboratory trains a mage a month, so the more *mages* a player
    wants, the more forts. One more every few months, as far as land and income carry them, and sooner with gold to spare."""
    rich = view.orders.gold > 1200                          # more than can be spent in the forts there are
    most = max(1, eager, mages // 2) + int(income(view) // 400)
    turn, lands = view.orders.turn, len(view.mine)
    early = 0 if turn < dials.fort_month and lands < dials.fort_lands else 1          # the first months belong to the armies that win land
    return 1 + min(most + rich, early + max(0, (turn - 5) // dials.fort_pace) + rich, max(early, lands // 3))      # more once the realm can carry them


def lab_sites(view) -> list[int]:
    """Where a laboratory would let us hire mages who live there: forts without one, then land with mages of its own."""
    out = []
    for n in view.mine:
        now = view.reports[n]
        if now.lab or now.fort_holder != view.orders.nation:
            continue
        if now.fort and not now.building:
            out.append((100, n))
            continue
        heads = [*(k for s in now.sites for k in gamedata.site(s).commanders),
                 *(gamedata.locals_of(now.people or 0)[1] if n != view.home else ())]
        if best := max((research(gamedata.kind(k)) for k in heads), default=0):
            out.append((best, n))
    return [n for _, n in sorted(out, reverse=True)]


# what to study

def reach(view) -> dict[str, int]:
    """The highest level in each path among our mages and those we could hire now."""
    best: Counter = Counter()
    for c in view.orders.commanders:
        for p, n in view.orders.levels(c).items():
            best[p] = max(best[p], n)
    for n in view.mine:
        if view.reports[n].lab:
            for k in brief.hiring(view, n)["commanders"]:
                for p, level in _likely(gamedata.kind(k)).items():
                    best[p] = max(best[p], level)
    return dict(best)


def _likely(kind: gamedata.Kind) -> dict[str, int]:
    """Its levels, with one more in each path that a certain extra level could fall on."""
    out = Counter(kind.levels)
    for mask, chance in kind.magic:
        if mask >= 10 and chance >= 100:
            for i, p in enumerate(PATHS[:9]):
                if mask >> 7 + i & 1:
                    out[p] = kind.levels.get(p, 0) + 1
    return out


def goals(view) -> list[Goal]:
    """Everything worth researching that somebody of ours could use, not yet known. In no order."""
    f, levels, out = view.orders, reach(view), []
    able = lambda needs: all(levels.get(p, 0) >= n for p, n in needs.items())                # noqa: E731
    for s in gamedata.spells():
        if not s.school or s.level <= f.research.get(s.school, 9) or s.nations and f.nation not in s.nations or not able(s.needs):
            continue
        value = BATTLE.get(s.name, 0) or SEARCHES.get(s.name, 0)
        if s.nations and s.ritual and s.effect in steward.SUMMONS:
            value = max(value, 5)                       # the nation's own creatures
        if value:
            out.append(Goal(s.name, s.school, s.level, value, s.name in BATTLE))
    for i in gamedata.items():
        if i.level > f.research["Construction"] and "researchbonus" in i.abilities and not i.nations and able(i.needs) and sum(i.gems.values()) < 20:
            out.append(Goal(i.name, "Construction", i.level, SCHOLARS))
    return out


def effort(known: int, level: int) -> int:
    """How much research lies between two levels of a school. Each level takes about one step more than the last."""
    return sum(range(known + 1, level + 1))


def rank(view, liked: tuple[str, ...] = ()) -> list[Goal]:
    """The goals, best first: what a school's levels give on the way counts too, and so does how far away it is."""
    known, found = view.orders.research, goals(view)

    def worth(g: Goal) -> float:
        way = [x for x in found if x.school == g.school and x.level <= g.level and x is not g]
        total = g.value + 0.4 * sum(x.value for x in way)
        return total * (1.35 if g.school in liked[:2] else 1.1 if g.school in liked else 1) / effort(known[g.school], g.level) ** 0.85
    return sorted(found, key=lambda g: (-worth(g), g.level, g.name))


def study(view, goal: Goal) -> list[str]:
    """The research queue for a goal: its school as often as it still has to rise."""
    return [goal.school] * min(4, max(1, goal.level - view.orders.research[goal.school]))


def battle_magic(view, who) -> int:
    """How useful a mage is to an army with what we know now."""
    levels, known = view.orders.levels(who), view.orders.research
    return sum(BATTLE[s.name] for s in gamedata.spells() if s.name in BATTLE and s.school and s.level <= known.get(s.school, -1)
               and (not s.nations or view.orders.nation in s.nations) and all(levels.get(p, 0) >= n for p, n in s.needs.items()))

