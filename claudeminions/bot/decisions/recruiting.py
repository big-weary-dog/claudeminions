"""What the month's gold is spent on besides buildings, and in which order."""
from __future__ import annotations

from collections import Counter

from ..questions.land_production import equipped, means
from . import assign_leaders, building, hire_commanders, local_guards, mercenaries, raise_soldiers
from .budget import allowance
from .many_mages import MAGES, saves
from .month import Month
from .swappable_parts import Part


def offices(m: Month) -> list[int]:
    """Where we can hire more than the local people: forts and laboratories, the capital first."""
    v = m.view
    return [n for n in sorted(v.mine, key=lambda n: (n != v.home, n)) if (v.reports[n].fort or v.reports[n].lab) and v.reports[n].fort_holder == m.f.nation]


RECRUIT = Part("recruiting", "everything the month's gold is spent on, except buildings, and the first new fort if the gold for it is left",
               scores="Recruiting", keeps=("led", "queued", "no mercs", "heads"))


@RECRUIT.version("rules")
def purse(m: Month) -> None:
    """Scouts, commanders where there is a fort or a laboratory, local guards beside rivals, soldiers in all lands for what is not kept for a building,
    mercenaries, other guards. In this order: a mage's place in a fort lapses with the month, and soldiers can be raised in the next."""
    before = m.f.gold
    assign_leaders.hire(m)
    hire_commanders.scouts(m)
    mercenaries.MERCS(m).first()
    for n in offices(m):
        hire_commanders.commander(m, n)
    paid = before - m.f.gold
    m.memory["heads"] = (m.memory.get("heads", paid) + paid) // 2         # what a month's commanders cost, for `budget.hold`
    if m.f.gold < m.saving:
        m.saving = min(m.f.gold, m.saving if MAGES(m) else m.due)      # in the first year a building without a date gives way to soldiers
    local_guards.beside_rivals(m)
    raise_soldiers.soldiers(m, allowance(m))
    mercenaries.MERCS(m).last()
    if not saves(m):
        local_guards.guards(m)
        local_guards.walls(m)
    building.with_idle_gold(m)


def next_month(m: Month) -> dict[int, Counter]:
    """The soldiers that each land will have raised by next month: what `RECRUIT` would buy with the gold there is now, rehearsed, and of
    those in the queues whoever can be equipped in time."""
    trial = m.rehearsal()
    RECRUIT(trial)
    lots = {n: Counter(equipped(trial.view, n, means(trial.view, n))[0]) for n in sorted(trial.view.mine)}
    return {n: lot for n, lot in lots.items() if lot}
