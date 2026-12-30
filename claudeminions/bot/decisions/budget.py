"""How much of the gold may be spent this month."""
from __future__ import annotations

from ..questions.land_production import income
from .month import Month

SURE = 0.8                      # share of the income shown that is there next month. In 120 recorded months of Caelum it was 0.79 to 1.12, after upkeep

GROWS = 0.1                     # and so much more for each month after that: 0.92 of it was there two months later in 9 of 10 recorded months of 18 nations


LASTS = 1.5                     # what a gold piece counts for that is put into something for the rest of the game, a mage or a fort, where soldiers in peace count 1


def beats_soldiers(m: Month, cost: float, fights: float = 0) -> bool:
    """Whether gold is better spent on this than on soldiers, who are worth more the more even our war is. *fights* is the gold of soldiers that it is
    as good as in battle."""
    return LASTS * cost + fights * m.soldier_worth >= cost * m.soldier_worth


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
    now, heads = income(m.view), m.memory.get("heads", 0)
    brings = lambda months: sum(max(0, (SURE + GROWS * i) * now - heads) for i in range(max(1, months)))                 # noqa: E731
    need, cost = 0, 0
    for gold, months in sorted(bills, key=lambda bill: bill[1]):
        cost += gold
        need = max(need, cost - int(brings(months)))
    return min(need, m.f.gold)


def to_keep(m: Month, cost: int, months: int) -> int:
    """What to keep back for a building whose builder is there in so many *months*. Only for one that can be paid and begun next month:
    gold that waits longer does nothing, and by then more has come in."""
    lacking = max(0, cost - int(SURE * income(m.view)))
    return lacking if months <= 1 and lacking <= m.f.gold else 0
