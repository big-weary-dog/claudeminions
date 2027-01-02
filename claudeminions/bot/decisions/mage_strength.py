"""What a mage is worth in a fight, and how much stronger the mages with an army make it: the forecasts of the fights know only soldiers.

Measured in staged fights, see docs/bot/findings.md, "What mages are worth to an army".
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Iterable

from ...battles import spell_worth
from ...dominions import game_tables
from ...dominions.order_file import Commander
from ..questions import commander_skills, situation, spells, unit_strength
from ..questions.great_spells import CASTERS
from . import great_casters
from .month import Month
from .swappable_parts import Part

WORTH = 56                      # gold in soldiers that a mage at the front is as good as whose best spells are of level 1 on average
RISES = 1.63                    # the power of that level with which it grows
IN_WAR = 0.75                   # and so much of it showed in 1,066 battles of small wars
IN_STORM = 0.8                  # and where they storm a fort (576 storms from the front)
BEST = 5                        # so many of his spells count: he casts about as many in a fight
LEAST = 200                     # gold in soldiers: with fewer the measured fights say nothing
ORDINARY = WORTH * 9 ** RISES                           # the most that anybody is good for without a great spell
SCREEN, SCREEN_IN_STORM = 100, 20           # gold in soldiers who stand before each mage: nobody has tried with fewer

MAGE_STRENGTH = Part("mage_strength", "how many times as strong its mages make an army", scores="Odds, real attacks", usual="counted")


def worth(m: Month, c: Commander) -> float:
    """The gold in soldiers that this mage is as good as, by the deepest battle spells that he can cast without falling asleep,
    or by a great one that he has the gems and boosters for."""
    return max(skill(m, m.f.skill(c)), great_casters.worth(m, c))


def skill(m: Month, levels: dict[str, int]) -> float:
    """The same of anybody with these levels who knows what we know."""
    levels = {p: n for p, n in levels.items() if n}
    key, known = tuple(sorted(levels.items())), m.__dict__.setdefault("mages' worth", {})
    if key not in known:
        awake = [s.level for s in spells.for_battle(m.view, levels) if spell_worth.tires(s, levels[next(iter(s.needs))]) < spell_worth.TIRED]
        known[key] = of_levels(awake)
    return known[key]


def of_levels(levels: Iterable[int]) -> float:
    """The same of whoever can cast battle spells of these levels and stay awake."""
    return WORTH * (sum(sorted(levels, reverse=True)[:BEST]) / BEST) ** RISES


def gold(m: Month, team: list[Commander], more: Counter = Counter()) -> float:
    """What the soldiers of these commanders cost."""
    return max(LEAST, sum(n * max(1, game_tables.gold(k)) for k, n in unit_strength.soldiers(m.view, team, more).items()))


@MAGE_STRENGTH.version("none")
def none(m: Month, team: list[Commander], more: Counter = Counter(), storm: bool = False) -> float:
    """The odds are those of the soldiers alone."""
    return 1.0


@MAGE_STRENGTH.version("counted")
def counted(m: Month, team: list[Commander], more: Counter = Counter(), storm: bool = False) -> float:
    """Every battle mage who stands where the army stands is as good as some soldiers, by what he can cast."""
    if not m.casters:
        return 1.0
    ours = gold(m, team, more)
    return 1 + aid(with_them(m, team), ours, storm) / ours


def aid(worths: list[float], ours: float, storm: bool = False) -> float:
    """The gold in soldiers that mages worth so much are as good as at the front of an army of *ours* gold. More great casters than were ever tried count
    as ordinary mages: a second Army of Gold changes nothing."""
    room = int(ours // (SCREEN_IN_STORM if storm else SCREEN))
    behind = sorted(worths, reverse=True)[:room]
    return (sum(behind[:CASTERS]) + sum(min(w, ORDINARY) for w in behind[CASTERS:])) * (IN_STORM if storm else IN_WAR)


def with_them(m: Month, team: list[Commander]) -> list[float]:
    """What the battle mages are worth on whom it can count, the best first: its share of those in the same lands, if other armies stand there too."""
    here, men = _by_land(m)
    ours: Counter = Counter()
    for c in team:
        ours[c.unit.province] += len(situation.led(m.view, c))
    return sorted((w for land, n in ours.items() for w in here.get(land, [])[:round(len(here.get(land, [])) * min(1.0, n / max(1, men[land])))]), reverse=True)


def _by_land(m: Month) -> tuple[dict[int, list[float]], Counter]:
    """What the battle mages are worth who have no order yet, the best first, and the soldiers, land by land. A plan asks thousands of times, so it is
    kept until somebody moves."""
    kept = m.__dict__.setdefault("mages by land", {})
    if len(m.moved) not in kept:
        kept.clear()
        men: Counter = Counter()
        for army in commander_skills.armies(m.view, 1):
            men[army[0].unit.province] += sum(len(situation.led(m.view, c)) for c in army)
        here: dict[int, list[float]] = {}
        for c in m.casters.values():
            if c.number not in m.moved and (w := worth(m, c)) > 0:
                here.setdefault(c.unit.province, []).append(w)
        kept[len(m.moved)] = {n: sorted(x, reverse=True) for n, x in here.items()}, men
    return kept[len(m.moved)]
