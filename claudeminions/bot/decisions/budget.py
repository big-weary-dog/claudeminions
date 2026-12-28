"""How much of the gold may be spent this month."""
from __future__ import annotations

from ..questions.land_production import income
from .month import Month

SURE = 0.8                      # share of the income shown that is there next month. In 120 recorded months of Caelum it was 0.79 to 1.12, after upkeep


def allowance(m: Month) -> int:
    """The gold for this month's soldiers: all that is not kept for a building of next month."""
    return max(0, m.f.gold - m.saving)


def spare(m: Month) -> int:
    """Gold that nobody has a use for."""
    return allowance(m) - 60


def to_keep(m: Month, cost: int, months: int) -> int:
    """What to keep back for a building whose builder is there in so many *months*. Only for one that can be paid and begun next month:
    gold that waits longer does nothing, and by then more has come in."""
    lacking = max(0, cost - int(SURE * income(m.view)))
    return lacking if months <= 1 and lacking <= m.f.gold else 0
