"""What the mages work towards: the school that makes our armies strongest over the next two years, by all that it brings on the way up.

A level of a school is worth what its spells make of the mages we have (`mage_strength`), a great spell what it did in staged fights
(`questions/great_spells.py`), both in gold of soldiers. What helps otherwise, like a search for magic sites, counts for some gold too.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass

from ...battles import spell_worth
from ...dominions import game_tables
from ...dominions.order_file import SCHOOLS
from ..questions import great_spells, mage_value, recruitable_units, situation, spells
from ..questions.great_spells import CASTERS, TESTED
from . import arming, mage_strength
from .month import Month
from .swappable_parts import Part

SOLDIERS, LEADER = 1, 21    # effects of rituals that bring troops, or a commander, to where the caster is
SUMMONS = {SOLDIERS, LEADER}
POINT = 60                  # gold for each point of what makes no mage stronger in battle, a guess: a good search for sites is as good as two soldiers' squads
OWN_CREATURES = 5           # such points for a ritual that brings creatures of our own nation
SEARCHES = {"Dark Knowledge": 4, "Auspex": 4, "Gnome Lore": 4, "Haruspex": 4, "Voice of Apsu": 4, "Augury": 4}     # find magic sites from afar
SCHOLARS = 4                # an item that helps research, for each one we could forge
AHEAD = 24                  # months that a study is judged by: what it brings counts from when we know it until then


@dataclass(frozen=True)
class Goal:
    name: str
    school: str
    level: int
    value: float            # gold


class Staff:
    """What our battle mages are good for at any state of research, in gold of soldiers."""

    def __init__(self, view):
        f = self.f = view.orders
        mages = [c for c in situation.present(view) if game_tables.kind(c.unit.kind).mage]
        self.pace = max(1.0, sum(mage_value.research(game_tables.kind(c.unit.kind)) for c in mages))              # points a month if all study
        self.ordinary: Counter = Counter()
        for c in mages:
            self.ordinary[tuple(sorted((p, n) for p, n in f.skill(c).items() if n))] += 1
        self.deep = {levels: self.awake(dict(levels)) for levels in self.ordinary}
        self.ways = self.great(view, mages)

    def awake(self, levels: dict[str, int]) -> list[tuple[int, str]]:
        """(level, school) of the battle spells that he can cast without falling asleep once we know them, the deepest first."""
        able = (s for s in game_tables.spells() if s.school and s.needs and not s.ritual and s.open_to(self.f.nation)
                and all(levels.get(p, 0) >= n for p, n in s.needs.items()) and spell_worth.tires(s, levels[next(iter(s.needs))]) < spell_worth.TIRED)
        return sorted(((s.level, s.school) for s in able), reverse=True)

    def great(self, view, mages: list) -> list[tuple[great_spells.Way, int]]:
        """Each great spell that somebody of ours, or whom we can hire, could come to cast, in the cheapest way, and how many could."""
        f, out = self.f, []
        smiths = [f.skill(c) for c in mages]
        stored = [game_tables.item(i) for i in f.treasury if i > 0]
        asked = Counter((c.unit.kind, tuple(sorted(f.skill(c).items())), tuple(i for i in f.worn(c).values() if i > 0)) for c in mages)
        for k in {k for n in view.mine if view.reports[n].lab for k in recruitable_units.hiring(view, n)["commanders"]}:
            if game_tables.kind(k).mage:
                asked[k, tuple(sorted(mage_value.likely(game_tables.kind(k)).items())), ()] += CASTERS
        for s in great_spells.tested():
            if s.open_to(f.nation):
                found = [(w, n) for (k, levels, worn), n in asked.items()
                         if (w := great_spells.cheapest_way(s, game_tables.kind(k), dict(levels), smiths, map(game_tables.item, worn), stored))
                         and all(f.gems.get(p, 0) for p in w.gems_to_cast + w.gems_to_forge)]
                if found:
                    out.append((min((w for w, _ in found), key=lambda w: (w.research(f.research), sum(w.gems_to_forge.values()))), sum(n for _, n in found)))
        return out

    def worth(self, known: Mapping[str, int]) -> float:
        """Of all of them together, if we knew so much."""
        total = 0.0
        for levels, many in self.ordinary.items():
            best = [level for level, school in self.deep[levels] if level <= known.get(school, 0)][:mage_strength.BEST]
            total += many * mage_strength.WORTH * max(0.0, sum(best) / mage_strength.BEST - mage_strength.USELESS)
        great = max((min(n, CASTERS) * TESTED[w.spell.name].gold for w, n in self.ways if all(known.get(x, 0) >= level for x, level in w.levels.items())), default=0.0)
        return (total + great) * mage_strength.IN_WAR


def useful(view) -> list[Goal]:
    """What helps us otherwise than in battle, and somebody of ours could use."""
    out = []
    for s in spells.unresearched(view):
        value = POINT * max(SEARCHES.get(s.name, 0), OWN_CREATURES if s.nations and s.ritual and s.effect in SUMMONS else 0)
        if value:
            out.append(Goal(s.name, s.school, s.level, value))
    for i in spells.unforged(view):
        if "researchbonus" in i.abilities and not i.nations and sum(i.gems.values()) < 20:
            out.append(Goal(i.name, "Construction", i.level, POINT * SCHOLARS))
    return out


def goals(view) -> list[Goal]:
    """Everything worth researching that somebody of ours could use, not yet known. In no order. A level of a school goes by one of its battle spells."""
    out, staff, known = useful(view), Staff(view), view.orders.research
    now = staff.worth(known)
    names = {(s.school, s.level): s.name for s in spells.unresearched(view) if not s.ritual}
    names |= {("Construction", i.level): i.name for w, _ in staff.ways for i in w.to_forge if i.level > known["Construction"]}
    for (school, level), name in sorted(names.items()):
        if (more := staff.worth(known | {school: level}) - now) > 0:
            out.append(Goal(name, school, level, more))
    return out


class Ladders:
    """How much the schools bring if the mages of today go up in one of them, and then in the one after it that brings most."""

    def __init__(self, view, more: Iterable[Goal] = ()):
        self.staff, self.known, self.aside = Staff(view), dict(view.orders.research), Counter()
        for g in (*useful(view), *more):
            self.aside[g.school, g.level] += g.value
        self.kept: dict[tuple, float] = {}

    def strong(self, known: dict[str, int]) -> float:
        key = tuple(known.values())
        if key not in self.kept:
            self.kept[key] = self.staff.worth(known)
        return self.kept[key]

    def up(self, school: str, known: dict[str, int], month: float) -> Iterator[tuple[float, dict[str, int], float]]:
        """After each level that comes in time: the gold so far, counted over the months that it serves, what we know then, and when that is."""
        total = 0.0
        while known[school] < 9 and (month := month + great_spells.points(known[school], known[school] + 1) / self.staff.pace) < AHEAD:
            better = known | {school: known[school] + 1}
            total += (self.strong(better) - self.strong(known) + self.aside[school, better[school]]) * (AHEAD - month)
            known = better
            yield total, known, month

    def brings(self, school: str) -> float:
        best = 0.0
        for total, known, month in self.up(school, self.known, 0.0):
            then = max((more for other in SCHOOLS if other != school for more, *_ in self.up(other, known, month)), default=0.0)
            best = max(best, total + then)
        return best


def rank(view, liked: tuple[str, ...] = (), more: Iterable[Goal] = ()) -> list[Goal]:
    """The goals and *more*: those of the school first that brings most, its nearest levels before the others."""
    more = list(more)
    ladders = Ladders(view, more)
    brings = {school: ladders.brings(school) * (1.35 if school in liked[:2] else 1.1 if school in liked else 1) for school in SCHOOLS}
    return sorted([*goals(view), *more], key=lambda g: (-brings[g.school], g.level, g.name))


def queue(view, school: str, level: int) -> list[str]:
    """What to research to get there: the school as often as it still has to rise."""
    return [school] * min(4, max(1, level - view.orders.research[school]))


STUDY = Part("study", "which spell or item the research is for", keeps=("goal",))


@STUDY.version("most gold")
def study(m: Month) -> None:
    """Work towards one good spell at a time. memory["goal"] is [its name, school, level]; a person may have picked it."""
    f, goal = m.f, m.memory.get("goal")
    if goal and f.research.get(goal[1], 9) >= goal[2]:
        goal = None
    if not goal:
        best = rank(m.view, m.temper.schools, [Goal(*g) for g in arming.goals(m)])
        if best:
            pick = m.dice.choice(best[:m.temper.whim])
            goal = [pick.name, pick.school, pick.level]
        else:                                       # nothing special in reach: read widely
            school = min((s for s in SCHOOLS[:6] if f.research[s] < 9), key=lambda s: f.research[s], default="")
            goal = ["", school, f.research[school] + 1] if school else None
        m.memory["goal"] = goal
    if goal and f.studying != goal[1]:
        m.do({"do": "study", "schools": queue(m.view, goal[1], goal[2])}, quiet=True)
