"""How much of the gold each kind of buying may have."""
from __future__ import annotations

from ..questions import buildings
from ..questions.land_production import income
from .month import Month


def allowance(m: Month) -> int:
    """The gold for this month's soldiers. A fort is worth more than they are, a fight nearly won is not."""
    if not m.saving:
        return m.f.gold
    massing = m.memory.get("massing") or [0, 0, 0]
    share = m.dials.fort_share + (0.2 if massing[0] and massing[2] <= 25 or len(buildings.forts(m.view)) > 1 else 0)
    return min(m.f.gold, max(m.f.gold - m.saving, int(share * income(m.view))))


def spare(m: Month) -> int:
    """Gold that nobody has a use for."""
    return m.f.gold - m.saving - 60
