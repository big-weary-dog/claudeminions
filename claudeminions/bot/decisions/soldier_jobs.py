"""What soldiers are needed for after the first year: to hold against an army that is stronger than all of ours, and to take the rival fort that is
weakest. More soldiers than that win next to nothing, and their gold trains mages.

Everything is in gold of soldiers (`unit_strength.worth` over `WORTH_OF_GOLD`), those who wait to be raised counted among ours.
"""
from __future__ import annotations

from ..questions import army_future, fighting_god, unit_strength
from . import fort_probes, mage_strength, win_chances
from .month import Month

SURE = 2.0                      # so much stronger than they are we want to attack: `fight_outcome.odds_words` calls that a sure thing


def ours(m: Month) -> float:
    """All our soldiers, with our god if he fights and the mages who can stand behind them."""
    gold = sum(unit_strength.worth(k) * n for k, n in army_future.force(m.view).items()) / unit_strength.WORTH_OF_GOLD
    if (god := fighting_god.awake(m.view)) and fighting_god.fights(m.view, god):
        gold += unit_strength.army(m.view, [god]) / unit_strength.WORTH_OF_GOLD
    return gold + mage_strength.aid([mage_strength.worth(m, c) for c in (m.casters or {}).values()], gold)


def rivals(m: Month) -> list[int]:
    """Their lands beside ours."""
    v = m.view
    return sorted(n for n in {n for x in v.mine for n in v.near(x)} - set(v.mine) if (v.holders.get(n) or 0) > 4 and win_chances.open_to_us(m, n))


def to_hold(m: Month) -> int:
    """The gold for the soldiers that we lack to be as strong as the strongest army that a rival has beside us."""
    foes = [win_chances.Foe.of(m, n).might / unit_strength.WORTH_OF_GOLD for n in rivals(m)]
    return round(max(0.0, max(foes, default=0.0) - ours(m)))


def to_take(m: Month) -> int:
    """The gold for the soldiers that we lack to take the weakest rival fort within reach for sure, or while there is none, the open land of a rival that
    is held best."""
    v, near = m.view, rivals(m)
    forts = [n for n in v.mine if m.f.besieges(n)] + [n for n in near if v.reports[n].fort and v.reports[n].fort_holder != m.f.nation]
    needs = min((fort_probes.holds(m, n) for n in forts), default=0.0) or max((win_chances.Foe.of(m, n).might / unit_strength.WORTH_OF_GOLD for n in near), default=0.0)
    return round(max(0.0, SURE * needs - ours(m)))
