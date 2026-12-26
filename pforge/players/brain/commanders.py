"""Who gets this month's one commander in a fort or laboratory, and the scouts hired elsewhere."""
from __future__ import annotations

from .. import codes, gamedata
from ..ask import captains, hiring
from ..ask.borders import front
from . import leading, mages
from .month import Month


def spies_wanted(m: Month, local: bool) -> int:
    """How many should look around. Reports come from next door anyway, so one scout is worth a mage's place in a fort, and more only to
    those who love spying. *local* says that some can be hired elsewhere."""
    return m.temper.scouts if local or m.temper.scouts > 2 else min(1, m.temper.scouts)


def scouts(m: Month) -> None:
    """Hire scouts away from the forts, whose one commander a month is better spent on a mage or a captain."""
    f, v = m.f, m.view
    m.local_scouts = False
    for n in sorted((n for n in v.mine if not v.reports[n].fort and v.reports[n].fort_holder == f.nation), key=lambda n: (-front(v, n), n)):
        pick = captains.scout(v, n, plain=True)
        if not pick or (v.reports[n].unrest or 0) >= 30:
            continue
        m.local_scouts = True
        if captains.spies(v) < spies_wanted(m, True) and f.turn > 1 and pick[1] <= f.gold - 40 and not f.provinces[n].commanders:
            m.do({"do": "hire", "at": n, "commanders": {str(pick[0]): 1}})
        return


def room(m: Month, n: int) -> int:
    """How many more soldiers the captains in this land could lead. Those who march off lead nobody here."""
    squad = leading.LEAD(m).squad
    return sum(max(0, squad(c) - len(m.f.army(c))) for c in m.f.commanders
               if not gamedata.kind(c.unit.kind).mage and c.unit.province == n and c.order != codes.MOVE)


def wanted(m: Month, n: int, can: dict[int, int]) -> list[tuple[int, int] | None]:
    """Who we would like to have from here, as (type, gold), whoever is needed most first."""
    f, v, t = m.f, m.view, m.temper
    fort = bool(v.reports[n].fort)
    lead = leading.LEAD(m)
    waiting = lead.waiting(n)
    wants = []
    if fort and m.builder and f.turn > 2:
        wants.append(captains.builder(can))
        m.builder = False
    elif fort and m.memory.get("led", {}).get(str(n), -9) < f.turn - lead.pause(waiting) and (
            waiting >= m.dials.captain_for and room(m, n) < waiting
            or f.turn < 6 and captains.ours(v, lambda k: k.leads >= 40 and not k.mage) < m.dials.captains):
        wants.append(captains.leader(v, n))              # not two months in a row: mages want the place too
    if fort and not m.local_scouts and captains.spies(v) < spies_wanted(m, False) and f.turn > 1 and m.chance(0.5):
        sly = [k for k in can if gamedata.kind(k).stealthy and (gamedata.kind(k).assassin or gamedata.kind(k).spy)]
        wants.append((sly[0], can[sly[0]]) if sly and t.scouts > 2 and m.chance(0.6) else captains.scout(v, n))
    return wants + mages.specialists(m, n, can)


def commander(m: Month, n: int) -> None:
    """One commander a month in every fort and laboratory, a mage unless something else is needed more."""
    f, can = m.f, hiring.hiring(m.view, n)["commanders"]
    if f.provinces[n].commanders or f.gold <= 40:
        return
    if pick := next((w for w in wanted(m, n, can) if w and w[1] <= f.gold), None):
        m.do({"do": "hire", "at": n, "commanders": {str(pick[0]): 1}})
        if gamedata.kind(pick[0]).leads >= 40 and not gamedata.kind(pick[0]).mage:
            m.memory.setdefault("led", {})[str(n)] = f.turn
