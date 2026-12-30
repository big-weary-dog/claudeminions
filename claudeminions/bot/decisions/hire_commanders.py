"""Who are this month's commanders in a fort or laboratory, and the scouts hired elsewhere."""
from __future__ import annotations

from ...dominions import game_tables, order_codes
from ..questions import commander_skills, land_production, recruitable_units, situation
from ..questions.borders import front
from ..questions.leaderless_soldiers import only_mages
from . import assign_leaders, hire_mages, mage_strength
from .budget import beats_soldiers
from .march_range import Range
from .month import Month


ARMY = 600                      # gold of soldiers that is an army of its own
A_MONTH = 2                     # lands that hire a scout in one month at most


def spies_wanted(m: Month, local: bool) -> int:
    """How many should look around. Reports come from next door anyway, so one scout is worth a mage's place in a fort, and more only to
    those who love spying. *local* says that some can be hired elsewhere."""
    if m.spies is not None:
        return m.spies if local else min(sum(bool(m.view.reports[n].fort) for n in m.view.mine), m.spies)      # one from each fort
    return m.temper.scouts if local or m.temper.scouts > 2 else min(1, m.temper.scouts)


def scouts(m: Month) -> None:
    """Hire scouts away from the forts, whose places for commanders are better spent on mages and captains."""
    f, v = m.f, m.view
    m.local_scouts, hired = False, 0
    for n in sorted((n for n in v.mine if not v.reports[n].fort and v.reports[n].fort_holder == f.nation), key=lambda n: (-front(v, n), n)):
        pick = commander_skills.scout(v, n, plain=True)
        if not pick or (v.reports[n].unrest or 0) >= 30:
            continue
        m.local_scouts = True
        if commander_skills.spies(v) < spies_wanted(m, True) and f.turn > 1 and pick[1] <= f.gold - 40 and not f.provinces[n].commanders:
            m.do({"do": "hire", "at": n, "commanders": {str(pick[0]): 1}})
        if not m.spies or commander_skills.spies(v) >= m.spies or (hired := hired + 1) == A_MONTH:
            return


def queued(m: Month, n: int) -> list[game_tables.Kind]:
    """The captains who wait to be raised here."""
    return [k for k in (game_tables.kind(x) for x, _ in m.f.provinces[n].commanders) if k.leads >= 40 and not k.mage]


def room(m: Month, n: int) -> int:
    """How many more soldiers the captains in this land could lead, with those about to be raised and a freed one called here. Those who march
    off lead nobody here."""
    return sum(k.leads for k in queued(m, n)) + m.called[n] + sum(max(0, assign_leaders.room(c) - len(situation.led(m.view, c))) for c in m.f.commanders
               if not game_tables.kind(c.unit.kind).mage and c.unit.province == n and c.order != order_codes.MOVE)


def few(m: Month) -> bool:
    """Whether there are fewer captains than the soldiers we own could make armies: one for each `ARMY` gold of them."""
    v = m.view
    men = sum(game_tables.gold(u.kind) for c in m.f.commanders for u in m.f.army(c) if not u.rider)
    men += sum(game_tables.gold(u.kind) for n in v.mine for u in situation.idle_troops(v, n) if not u.rider)
    men += sum(game_tables.gold(k) for n in v.mine for k, _ in m.f.provinces[n].troops)
    return commander_skills.ours(v, lambda k: k.leads >= 40 and not k.mage) < max(m.dials.captains if m.f.turn < 6 else 0, men // ARMY)


def crowd(m: Month, n: int, waiting: int) -> bool:
    """Whether a captain comes before the next mage of a fort: so many wait there for a leader, or the war plan wants to have those who do."""
    return (waiting >= m.dials.captain_for or n in m.awaited) and room(m, n) < waiting


def freed_one_comes(m: Month, n: int, waiting: int) -> bool:
    """Send a captain whom merge_armies.py freed, if he is here next month and can lead all who wait. Then nobody has to be hired."""
    go = Range(m)
    for c in m.f.commanders:
        if c.number in m.freed - m.moved and c.number != m.memory.get("mason") and not m.f.army(c) and c.unit.province != n:
            months, step = go.paths(n, [c]).get(c.unit.province, (99, 0))
            if months <= 1 and room(m, n) + assign_leaders.room(c) >= waiting and m.do({"do": "move", "who": c.number, "to": step}, quiet=True):
                m.moved.add(c.number)
                m.called[n] += assign_leaders.room(c)
                return True
    return False


def wanted(m: Month, n: int, can: dict[int, int], left_over: bool = False) -> list[tuple[int, int] | None]:
    """Who we would like to have from here, as (type, gold), whoever is needed most first."""
    f, v, t = m.f, m.view, m.temper
    fort = bool(v.reports[n].fort)
    if only_mages(v, n, can):
        return [w for w in hire_mages.specialists(m, n, can) if w and game_tables.kind(w[0]).mage]
    waiting = assign_leaders.waiting(m, n)
    wants = []
    if fort and m.builder and f.turn > 2:
        wants.append(commander_skills.builder(can))
        m.builder = False
    elif fort and (queued(m, n) or m.memory.get("led", {}).get(str(n), -9) < f.turn) and (
            few(m) or crowd(m, n, waiting) and not freed_one_comes(m, n, waiting)):
        wants.append(commander_skills.leader(v, n))              # not two months in a row: mages want the place too
    if fort and not m.local_scouts and commander_skills.spies(v) < spies_wanted(m, False) and f.turn > 1 and m.chance(0.5):
        sly = [k for k in can if game_tables.kind(k).stealthy and (game_tables.kind(k).assassin or game_tables.kind(k).spy)]
        wants.append((sly[0], can[sly[0]]) if sly and t.scouts > 2 and m.chance(0.6) else commander_skills.scout(v, n))
    return wants + [w for w in hire_mages.specialists(m, n, can) if w and (
        left_over or beats_soldiers(m, w[1], mage_strength.skill(m, game_tables.kind(w[0]).levels)))]


def commander(m: Month, n: int, left_over: bool = False) -> None:
    """The commanders of a month in a fort or laboratory, mages unless something else is needed more. A month's places are all used: who takes
    more than are left begins now and comes next month, and only what is still missing then is taken there. Whoever else was ordered here,
    by another part or by a person, takes places too. *left_over* gold, that no soldier could take, goes to mages however the war stands."""
    f, can = m.f, recruitable_units.hiring(m.view, n)["commanders"]
    free = land_production.free_places(m.view, n)
    while free > 0 and f.gold > 40:
        pick = next((w for w in wanted(m, n, can, left_over) if w and w[1] <= f.gold), None)
        if not pick or not m.do({"do": "hire", "at": n, "commanders": {str(pick[0]): 1}}):
            break
        kind = game_tables.kind(pick[0])
        free -= kind.place
        if kind.leads >= 40 and not kind.mage:
            m.memory.setdefault("led", {})[str(n)] = f.turn
