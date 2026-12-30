"""How much stronger the mages with an army make it: what the forecasts of the fights, which know only soldiers, leave out.

What a mage is worth was measured in staged fights, see docs/bot/findings.md, "What mages are worth to an army".
"""
from __future__ import annotations

from collections import Counter

from ...dominions import game_tables
from ...dominions.order_file import Commander
from ..questions import commander_skills, situation, unit_strength
from . import battle_mages
from .month import Month
from .swappable_parts import Part

WORTH = 120                     # gold in soldiers that one mage is as good as, for each level that our schools are above `USELESS` on average
USELESS = 1                     # with so little research he adds nothing
LEAST = 200                     # gold in soldiers: with fewer the measured fights say nothing

MAGE_STRENGTH = Part("mage_strength", "how many times as strong its mages make an army", scores="Odds, real attacks", usual="counted")


@MAGE_STRENGTH.version("none")
def none(m: Month, team: list[Commander], more: Counter = Counter()) -> float:
    """The odds are those of the soldiers alone."""
    return 1.0


@MAGE_STRENGTH.version("counted")
def counted(m: Month, team: list[Commander], more: Counter = Counter()) -> float:
    """Every battle mage who stands where the army stands is as good as some soldiers, the more the more we have studied."""
    if not m.casters or not (mages := with_them(m, team)):
        return 1.0
    worth = WORTH * max(0.0, battle_mages.knowledge(m) - USELESS)
    kinds = unit_strength.soldiers(m.view, team, more)
    return 1 + mages * worth / max(LEAST, sum(n * max(1, game_tables.gold(k)) for k, n in kinds.items()))


def with_them(m: Month, team: list[Commander]) -> float:
    """How many battle mages it can count on: its share of those in the same lands, if other big armies there want them too."""
    room = battle_mages.places(m, team)
    if not room:
        return 0.0
    here, men = _by_land(m)
    ours: Counter = Counter()
    for c in team:
        ours[c.unit.province] += len(situation.led(m.view, c))
    return min(room, sum(here[land] * min(1.0, n / max(1, men[land])) for land, n in ours.items()))


def _by_land(m: Month) -> tuple[Counter, Counter]:
    """Battle mages who have no order yet, and the soldiers of big armies, land by land. A plan asks thousands of times, so it is kept until somebody moves."""
    kept = m.__dict__.setdefault("mages by land", {})
    if len(m.moved) not in kept:
        kept.clear()
        men: Counter = Counter()
        for army in commander_skills.armies(m.view, battle_mages.BIG):
            men[army[0].unit.province] += sum(len(situation.led(m.view, c)) for c in army)
        kept[len(m.moved)] = Counter(c.unit.province for c in m.casters.values() if c.number not in m.moved), men
    return kept[len(m.moved)]
