"""How much of the gold may be spent this month."""
from __future__ import annotations

from ..questions.land_production import income, upkeep
from .month import Month


def allowance(m: Month) -> int:
    """The gold for this month's soldiers: all that is not kept for a building of next month."""
    return max(0, m.f.gold - m.saving)


def spare(m: Month) -> int:
    """Gold that nobody has a use for."""
    return allowance(m) - 60


def hold(m: Month, bills: list[tuple[int, int]]) -> int:
    """What to keep back this month for buildings with a date, as (gold, months until it is paid): only what the months until then will not
    bring after their mages and captains, at the pace of the last months."""
    if not bills:
        return 0
    left = max(0, income(m.view) - upkeep(m.view) - m.memory.get("heads", 0))
    need, cost = 0, 0
    for gold, months in sorted(bills, key=lambda bill: bill[1]):
        cost += gold
        need = max(need, cost - int(left * max(1, months)))
    return min(need, m.f.gold)


def to_keep(m: Month, cost: int, months: int) -> int:
    """What to keep back for a building whose builder is there in so many *months*. Only for one that can be paid and begun next month:
    gold that waits longer does nothing, and by then more has come in."""
    lacking = max(0, cost - int(income(m.view) - upkeep(m.view)))
    return lacking if months <= 1 and lacking <= m.f.gold else 0
