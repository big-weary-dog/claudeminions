"""The soldiers of the forts, and whatever gold is left over."""
from __future__ import annotations

from ..best_party import Means
from ..questions import commander_skills, situation
from ..questions.borders import front, quiet
from ..questions.land_production import in_time, late, means
from . import choose_soldiers
from .budget import allowance, spare
from .month import Month


def dismiss(m: Month, n: int, have: Means) -> None:
    """Take whoever would wait for months out of the queue."""
    if slow := late(m.view, n, have):
        m.do({"do": "unhire", "at": n, "troops": {str(k): many for k, many in slow.items()}}, quiet=True)


def note_queue(m: Month, n: int, have: Means) -> None:
    """Put those who can be equipped this month first, and keep how many wait, for `leading` next month."""
    m.f.line_up(n, in_time(m.view, n, have))
    m.memory.setdefault("queued", {})[str(n)] = [round(have.arms), round(have.points), len(m.f.provinces[n].troops)]


def garrison(m: Month, n: int) -> None:
    """This month's soldiers in a fort."""
    have = means(m.view, n)
    dismiss(m, n, have)
    if troops := choose_soldiers.BUYER(m, n, allowance(m), m.elite, have):
        m.do({"do": "hire", "at": n, "troops": {str(k): many for k, many in troops.items()}})
    note_queue(m, n, have)


def leftovers(m: Month) -> None:
    """Gold that lies around does nothing. Beyond what we save for a fort, it becomes soldiers."""
    f, v = m.f, m.view
    for n in sorted(quiet(v), key=lambda n: (n != v.home, not v.reports[n].fort, -front(v, n), n)):
        if spare(m) < 100:
            return
        waiting = len(situation.idle_troops(v, n))
        if waiting > 60 or not v.reports[n].fort and len(f.provinces[n].troops) > 30:
            continue
        lot = choose_soldiers.BUYER(m, n, spare(m), m.elite, means(v, n))
        if sum(lot.values()) < 5:
            continue
        if not commander_skills.staying(v, n, m.on_site) and not f.provinces[n].commanders and not v.reports[n].fort:
            if not (lead := commander_skills.leader(v, n, spare(m) - 60)) or lead[1] > spare(m) - 60 or not m.do({"do": "hire", "at": n, "commanders": {str(lead[0]): 1}}):
                continue
            lot = choose_soldiers.BUYER(m, n, spare(m), m.elite, means(v, n))
        if lot:
            m.do({"do": "hire", "at": n, "troops": {str(k): many for k, many in lot.items()}})
            f.line_up(n, in_time(v, n, means(v, n)))
