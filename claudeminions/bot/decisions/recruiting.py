"""What the month's gold is spent on besides buildings, and in which order."""
from __future__ import annotations

from collections import Counter

from ..questions.land_production import equipped, means
from . import assign_leaders, fort_soldiers, hire_commanders, local_guards, local_recruits, mercenaries
from .month import Month
from .swappable_parts import Part


def offices(m: Month) -> list[int]:
    """Where we can hire more than the local people: forts and laboratories, the capital first."""
    v = m.view
    return [n for n in sorted(v.mine, key=lambda n: (n != v.home, n)) if (v.reports[n].fort or v.reports[n].lab) and v.reports[n].fort_holder == m.f.nation]


def recruit(m: Month, n: int) -> None:
    """The commander of the month, then soldiers where there is a fort."""
    hire_commanders.commander(m, n)
    if m.view.reports[n].fort:
        fort_soldiers.garrison(m, n)


RECRUIT = Part("recruiting", "everything the month's gold is spent on, except buildings",
               scores="Recruiting", keeps=("led", "begun", "queued", "no mercs"))


@RECRUIT.version("rules")
def purse(m: Month) -> None:
    """Scouts, commanders and soldiers where there is a fort or a laboratory, mercenaries, villagers, local guards. In this order."""
    assign_leaders.hire(m)
    hire_commanders.scouts(m)
    mercenaries.MERCS(m).first()
    for n in offices(m):
        recruit(m, n)
    mercenaries.MERCS(m).last()
    local_recruits.villagers(m)
    local_guards.guards(m)
    fort_soldiers.leftovers(m)
    local_guards.walls(m)


def next_month(m: Month) -> dict[int, Counter]:
    """The soldiers that each land will have raised by next month: what `RECRUIT` would buy with the gold there is now, rehearsed, and of
    those in the queues whoever can be equipped in time."""
    trial = m.rehearsal()
    RECRUIT(trial)
    lots = {n: Counter(equipped(trial.view, n, means(trial.view, n))[0]) for n in sorted(trial.view.mine)}
    return {n: lot for n, lot in lots.items() if lot}
