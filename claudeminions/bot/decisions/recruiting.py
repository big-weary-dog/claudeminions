"""What the month's gold is spent on besides buildings, and in which order."""
from __future__ import annotations

from collections import Counter

from ..questions.land_production import equipped, means
from . import assign_leaders, building, hire_commanders, hire_mages, local_guards, mercenaries, raise_soldiers
from .budget import allowance
from .month import Month
from .swappable_parts import Part


def offices(m: Month) -> list[int]:
    """Where we can hire more than the local people: forts and laboratories, the capital first."""
    v = m.view
    return [n for n in sorted(v.mine, key=lambda n: (n != v.home, n)) if (v.reports[n].fort or v.reports[n].lab) and v.reports[n].fort_holder == m.f.nation]


RECRUIT = Part("recruiting", "everything the month's gold is spent on, except buildings, and the first new fort if the gold for it is left",
               scores="Recruiting", keeps=("led", "queued", "no mercs", "heads", "idle", "homeward"))


@RECRUIT.version("rules")
def purse(m: Month) -> None:
    """Scouts, commanders where there is a fort or a laboratory, local guards beside rivals, soldiers in all lands from one purse, mercenaries, other guards, better mages for idle gold. In this order."""
    before = m.f.gold
    assign_leaders.hire(m)
    hire_commanders.scouts(m)
    mercenaries.MERCS(m).first()
    for n in offices(m):
        hire_commanders.commander(m, n)
    paid = before - m.f.gold
    m.memory["heads"] = (m.memory.get("heads", paid) + paid) // 2         # what a month's commanders cost, for `budget.hold`
    if m.f.gold < m.saving:
        m.saving = min(m.f.gold, m.due)                 # the mages took so much that a building without a date cannot be paid next month
    local_guards.beside_rivals(m)
    waits = assign_leaders.captain_at_home(m)
    m.saving += waits[2] if waits else 0
    raise_soldiers.soldiers(m)
    if waits:                                       # ordered after the soldiers, or some would be raised where he is hired, for him to lead
        m.saving -= waits[2]
        if m.do({"do": "hire", "at": waits[0], "commanders": {str(waits[1]): 1}}):
            m.memory["homeward"] = [waits[0], m.f.turn]
    mercenaries.MERCS(m).last()
    local_guards.guards(m)
    local_guards.walls(m)
    building.with_idle_gold(m)
    hire_mages.better(m)
    m.memory["idle"] = allowance(m)                 # nobody had a use for it: see `building.lacking_gold`


def rehearsed(m: Month) -> Month:
    """The month after `RECRUIT` with the gold there is now. Nothing is really bought."""
    trial = m.rehearsal()
    RECRUIT(trial)
    return trial


def ready(trial: Month) -> dict[int, Counter]:
    """The soldiers that each land will have raised by next month: of those in the queues whoever can be equipped in time."""
    lots = {n: Counter(equipped(trial.view, n, means(trial.view, n))[0]) for n in sorted(trial.view.mine)}
    return {n: lot for n, lot in lots.items() if lot}
