"""Who of ours could cast a spell that is too high for him, with which boosters, and how much research lies before it.

    way = cheapest_way(spell, kind, levels, smiths)         # None if nothing lifts him so far
    way.boosters, way.gems_to_forge, way.gems_to_cast, way.research(known)
    TESTED["Army of Bronze"].gold                           # how good one of three casters is then, in gold of soldiers

A mage is asked about by himself: two of whom one has the fire and the other the earth cast no spell that needs both. Artifacts are left out, since each
exists only once in the world, and so are items that only some nations forge.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from functools import lru_cache
from itertools import combinations

from ...battles import spell_effects, spell_worth
from ...dominions import game_tables

CASTERS = 3                         # so many cast in the staged fights: nobody knows yet what a fourth adds
SCENE = 2400                        # gold of our soldiers there
SECOND_YEAR = 0.57                  # of their gold in enemies, and the fight was even with such mages of a second year


@dataclass(frozen=True)
class Tested:
    """What a spell did in staged fights: see docs/bot/findings.md, "Great spells turn battles"."""
    times: float                    # how many times as large an enemy it lets the same army beat, with three casters, against a second year's research
    casts: int = 0                  # how often each is told to cast it. 0: left alone they did as well, or better

    @property
    def gold(self) -> float:
        """What one caster is worth, in gold of soldiers."""
        return (self.times - 1) * SECOND_YEAR * SCENE / CASTERS


# Spells of fights where they were cast. Fends and resistances are not here: they are worth what the enemy makes of them.
TESTED = {
    "Fields of the Dead": Tested(7.0, 1), "Army of Bronze": Tested(7.0, 1), "Awaken Forest": Tested(4.9, 1), "Niefel Flames": Tested(4.7, 5),
    "Army of Lead": Tested(4.5), "Army of Gold": Tested(4.5), "Army of Mist": Tested(3.0, 1), "Flame Storm": Tested(2.9, 5),
    "Lightning Field": Tested(2.9, 5), "Army of Giants": Tested(2.9), "Astral Tempest": Tested(2.5, 5), "Marble Warriors": Tested(2.1, 3),
    "Iron Warriors": Tested(1.8), "Army Regeneration": Tested(1.7), "Pillar of Fire": Tested(1.7, 5), "Earth Shatter Army": Tested(1.5)}
WHOLE_FIELD = 666                   # an area
FAR_BACK, NEAR, BEHIND_THE_FOOT, AMONG_THE_FOOT = -19, -3, -7, 5          # where the casters stood
LONG = 40                           # squares: who reaches so far strikes from behind the foot
LEVEL_COSTS = (50, 100, 200, 400, 700, 1300, 2400, 4400, 8100)     # research points for each level of a school, the first first
MOST_BOOSTERS = 3


def points(known: int, level: int) -> int:
    """The research points between two levels of a school."""
    return sum(LEVEL_COSTS[known:level])


@lru_cache(1)
def tested() -> tuple[game_tables.Spell, ...]:
    return tuple(s for s in game_tables.spells() if s.school and not s.ritual and s.name in TESTED)


def place(spell: game_tables.Spell) -> int:
    """How far forward its casters stood in the staged fights."""
    if spell.effect not in spell_effects.DAMAGE:
        return FAR_BACK if spell.area == WHOLE_FIELD else NEAR
    need = next(iter(spell.needs.values()))
    reach = spell_effects.at_level(spell.distance, need, need) % 5000
    return BEHIND_THE_FOOT if not reach or reach >= LONG else AMONG_THE_FOOT


@lru_cache(1)
def boosters() -> tuple[game_tables.Item, ...]:
    """What anybody can forge, as often as he likes, that raises its bearer's magic."""
    return tuple(i for i in game_tables.items() if i.lifts and 0 < i.level < 9 and not i.nations)


@dataclass(frozen=True)
class Way:
    """How one mage gets to cast one spell. *boosters* are what he needs besides what he wears; *ready* of them lie in the treasury."""
    spell: game_tables.Spell
    boosters: tuple[game_tables.Item, ...]
    ready: tuple[game_tables.Item, ...]
    bill: tuple[tuple[str, int], ...]

    @property
    def to_forge(self) -> tuple[game_tables.Item, ...]:
        return tuple((Counter(self.boosters) - Counter(self.ready)).elements())

    @property
    def gems_to_forge(self) -> Counter:
        return sum((Counter(i.gems) for i in self.to_forge), Counter())

    @property
    def gems_to_cast(self) -> Counter:
        return Counter(dict(self.bill))

    @property
    def levels(self) -> dict[str, int]:
        """What we have to know for it, forging included."""
        levels = {self.spell.school: self.spell.level}
        for i in self.to_forge:
            levels["Construction"] = max(levels.get("Construction", 0), i.level)
        return levels

    def research(self, known: Mapping[str, int]) -> int:
        """The points that are missing for that."""
        return sum(points(known.get(school, 0), level) for school, level in self.levels.items())


def cheapest_way(spell: game_tables.Spell, kind: game_tables.Kind, levels: Mapping[str, int], smiths: Iterable[Mapping[str, int]],
                 worn: Iterable[game_tables.Item] = (), treasury: Iterable[game_tables.Item] = ()) -> Way | None:
    """The boosters that cost the fewest gems with which a mage of this *kind* and these *levels* casts it. *levels* count what he wears already, and *smiths* are the
    levels of everybody who could forge."""
    smiths, worn, stored = list(smiths), tuple(worn), Counter(i for i in treasury if i.lifts)
    short = {p for p, n in spell.needs.items() if levels.get(p, 0) < n}
    if any(not levels.get(p, 0) for p in spell.needs):
        return None
    lot = []
    for i in sorted({*boosters(), *stored}, key=lambda i: i.number):
        if short & set(i.lifts):
            forged = i in boosters() and any(all(s.get(p, 0) >= n for p, n in i.needs.items()) for s in smiths)
            lot += [i] * (2 if forged else min(2, stored[i]))
    best = None
    for many in range(MOST_BOOSTERS + 1):
        for chosen in combinations(lot, many):
            if not kind.can_wear((*worn, *chosen)):
                continue
            lifted = {p: n + sum(i.lifts.get(p, 0) for i in chosen) for p, n in levels.items() if n}
            if (bill := spell_worth.gem_bill(spell, lifted)) is None:
                continue
            way = Way(spell, chosen, tuple((Counter(chosen) & stored).elements()), tuple(bill.items()))
            price = (sum(way.gems_to_forge.values()), sum(bill.values()), [i.number for i in chosen])
            if best is None or price < best[0]:
                best = price, way
    return best and best[1]
