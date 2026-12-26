"""The soldiers of the forts, whatever gold is left over, and mercenaries."""
from __future__ import annotations

from .. import gamedata
from ..ask import captains, situation, strength
from ..ask.borders import front, quiet
from ..ask.means import late
from ..party import Means
from . import buying
from .month import Month
from .purse import allowance, spare


def dismiss(m: Month, n: int, have: Means) -> None:
    """Take whoever would wait for months out of the queue."""
    if slow := late(m.view, n, have):
        m.do({"do": "unhire", "at": n, "troops": {str(k): many for k, many in slow.items()}}, quiet=True)


def note_queue(m: Month, n: int, have: Means) -> None:
    """For `buying.measured` next month."""
    m.memory.setdefault("queued", {})[str(n)] = [round(have.arms), round(have.points), len(m.f.provinces[n].troops)]


def garrison(m: Month, n: int) -> None:
    """This month's soldiers in a fort."""
    have = buying.measured(m, n)
    dismiss(m, n, have)
    if troops := buying.BUYER(m, n, allowance(m), m.elite, have):
        m.do({"do": "hire", "at": n, "troops": {str(k): many for k, many in troops.items()}})
    note_queue(m, n, have)


def mercenaries(m: Month) -> None:
    f, v = m.f, m.view
    free = [c for c in v.companies if c.employer < 0 and c.troop and c.troops and c.number not in f.bids]
    if free and v.home in v.mine and f.turn >= m.memory.get("no mercs", 0) and m.chance(
            max(m.temper.mercs, 0.95 if f.gold - m.saving > 400 or f.turn < 5 and f.gold > 400 else 0)):
        best = max(free, key=lambda c: c.troops * strength.worth(c.troop))
        price = int(best.troops * max(9, gamedata.gold(best.troop)) * m.dice.uniform(0.8, 1.3))
        if price < f.gold - 100 - m.saving:
            m.do({"do": "bid", "company": best.number, "gold": price, "at": v.home})


def leftovers(m: Month) -> None:
    """Gold that lies around does nothing. Beyond what we save for a fort, it becomes soldiers."""
    f, v = m.f, m.view
    for n in sorted(quiet(v), key=lambda n: (n != v.home, not v.reports[n].fort, -front(v, n), n)):
        if spare(m) < 100:
            return
        waiting = len(situation.idle_troops(v, n))
        if waiting > 60 or not v.reports[n].fort and len(f.provinces[n].troops) > 30:
            continue
        lot = buying.BUYER(m, n, spare(m), m.elite, buying.measured(m, n, False))
        if sum(lot.values()) < 5:
            continue
        if not captains.staying(v, n, m.on_site) and not f.provinces[n].commanders and not v.reports[n].fort:
            if not (lead := captains.leader(v, n)) or lead[1] > spare(m) - 60 or not m.do({"do": "hire", "at": n, "commanders": {str(lead[0]): 1}}):
                continue
            lot = buying.BUYER(m, n, spare(m), m.elite, buying.measured(m, n, False))
        if lot:
            m.do({"do": "hire", "at": n, "troops": {str(k): many for k, many in lot.items()}})
