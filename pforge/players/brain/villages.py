"""Raising the people of conquered provinces."""
from __future__ import annotations

from .. import brief
from ..ask import captains
from . import buying
from .month import Month


def villagers(m: Month) -> None:
    """Raise the people of conquered provinces, with a leader of their own where nobody can lead them."""
    f, v = m.f, m.view
    lands = [n for n in v.mine if not v.reports[n].fort and v.reports[n].fort_holder == f.nation and (v.reports[n].unrest or 0) < 30
             and (v.reports[n].resources or 0) >= m.dials.locals_iron]
    spare, most = m.dials.locals_spare, m.dials.locals_lands
    for n in sorted(lands, key=lambda n: -v.reports[n].resources)[:most and most + int(f.gold > 900) + int(f.gold > 1800) + int(f.gold > 3000)]:
        if f.gold < spare + m.saving:
            break
        queue, idle = f.provinces[n], len(brief.idle_troops(v, n))
        lot = buying.BUYER(m, n, f.gold - m.saving - spare // 2, 0.3)
        if sum(lot.values()) + idle + len(queue.troops) < m.dials.locals_lot:
            continue
        if not captains.staying(v, n, m.on_site) and not queue.commanders:
            if not (lead := captains.leader(v, n)) or not m.do({"do": "hire", "at": n, "commanders": {str(lead[0]): 1}}):
                continue
        if lot and idle + len(queue.troops) < 40:
            m.do({"do": "hire", "at": n, "troops": {str(k): many for k, many in lot.items()}})
