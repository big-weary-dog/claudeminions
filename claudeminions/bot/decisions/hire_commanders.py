"""Who are this month's commanders in a fort or laboratory, and the scouts hired elsewhere."""
from __future__ import annotations

from collections import Counter

from ...dominions import game_tables, order_codes
from ..questions import commander_skills, land_production, recruitable_units, situation
from ..questions.borders import front
from . import assign_leaders, budget, choose_attacks, choose_soldiers, hire_mages, land_worth, win_chances
from .month import Month
from .swappable_parts import Part


def spies_wanted(m: Month, local: bool) -> int:
    """How many should look around. Reports come from next door anyway, so one scout is worth a mage's place in a fort, and more only to
    those who love spying. *local* says that some can be hired elsewhere."""
    return m.temper.scouts if local or m.temper.scouts > 2 else min(1, m.temper.scouts)


def scouts(m: Month) -> None:
    """Hire scouts away from the forts, whose one commander a month is better spent on a mage or a captain."""
    f, v = m.f, m.view
    m.local_scouts = False
    for n in sorted((n for n in v.mine if not v.reports[n].fort and v.reports[n].fort_holder == f.nation), key=lambda n: (-front(v, n), n)):
        pick = commander_skills.scout(v, n, plain=True)
        if not pick or (v.reports[n].unrest or 0) >= 30:
            continue
        m.local_scouts = True
        if commander_skills.spies(v) < spies_wanted(m, True) and f.turn > 1 and pick[1] <= f.gold - 40 and not f.provinces[n].commanders:
            m.do({"do": "hire", "at": n, "commanders": {str(pick[0]): 1}})
        return


def queued(m: Month, n: int) -> list[game_tables.Kind]:
    """The captains who wait to be raised here."""
    return [k for k in (game_tables.kind(x) for x, _ in m.f.provinces[n].commanders) if k.leads >= 40 and not k.mage]


def room(m: Month, n: int) -> int:
    """How many more soldiers the captains in this land could lead, with those about to be raised. Those who march off lead nobody here."""
    squad = assign_leaders.LEAD(m).squad
    return sum(k.leads for k in queued(m, n)) + sum(max(0, squad(c) - len(situation.led(m.view, c))) for c in m.f.commanders
               if not game_tables.kind(c.unit.kind).mage and c.unit.province == n and c.order != order_codes.MOVE)


OFFICERS = Part("officers", "whether a fort hires another captain before its next mage", scores="Recruiting", keeps=("sent out",), usual="crowd")


@OFFICERS.version("crowd")
def crowd(m: Month, n: int, waiting: int) -> bool:
    """For a crowd without a leader, and until there are as many captains as the first half-year wants."""
    return waiting >= m.dials.captain_for and room(m, n) < waiting or m.f.turn < 6 and commander_skills.ours(
        m.view, lambda k: k.leads >= 40 and not k.mage) + len(queued(m, n)) < m.dials.captains


@OFFICERS.version("winning")
def winning(m: Month, n: int, waiting: int) -> bool:
    """Also for soldiers who are no crowd, but good enough: those who will stand here next month, if no captain at home has room for them
    and they would likely win a land that none of our armies goes for. Every other month at most, because mages want the place too."""
    if crowd(m, n, waiting):
        return True
    pick, sent = commander_skills.leader(m.view, n), m.memory.setdefault("sent out", {})
    if not pick or pick[1] > m.f.gold or sent.get(str(n), -9) >= m.f.turn - 1:
        return False
    men = Counter(u.kind for u in situation.idle_troops(m.view, n)) + Counter(k for k, _ in m.f.provinces[n].troops) + Counter(
        choose_soldiers.BUYER(m, n, max(0, min(budget.allowance(m), m.f.gold - pick[1])), m.elite, land_production.beside(land_production.means(m.view, n), pick[0])))
    if not men or room(m, n) >= men.total():
        return False
    prize = land_worth.PRIZE(m)
    if any(t.land not in m.claimed and prize(t) > 0 and t.curve.chance(choose_attacks.dared(m, t), (t.holder or 0) > 4, men.total()) >= m.dials.sure
           for t in win_chances.targets(m, [], n, men)):
        sent[str(n)] = m.f.turn
        return True
    return False


def wanted(m: Month, n: int, can: dict[int, int]) -> list[tuple[int, int] | None]:
    """Who we would like to have from here, as (type, gold), whoever is needed most first."""
    f, v, t = m.f, m.view, m.temper
    fort = bool(v.reports[n].fort)
    lead = assign_leaders.LEAD(m)
    waiting = lead.waiting(n)
    wants = []
    if building := fort and m.builder and f.turn > 2:
        wants.append(commander_skills.builder(can))
        m.builder = False
    elif fort and (queued(m, n) or m.memory.get("led", {}).get(str(n), -9) < f.turn - lead.pause(waiting)) and OFFICERS(m, n, waiting):
        wants.append(commander_skills.leader(v, n))              # not two months in a row: mages want the place too
    if fort and not m.local_scouts and commander_skills.spies(v) < spies_wanted(m, False) and f.turn > 1 and m.chance(0.5):
        sly = [k for k in can if game_tables.kind(k).stealthy and (game_tables.kind(k).assassin or game_tables.kind(k).spy)]
        wants.append((sly[0], can[sly[0]]) if sly and t.scouts > 2 and m.chance(0.6) else commander_skills.scout(v, n))
    learned = hire_mages.specialists(m, n, can)
    first = len(wants) if not hire_mages.behind(m) else int(building)
    return wants[:first] + learned + wants[first:]


def commander(m: Month, n: int) -> None:
    """The commanders of a month in a fort or laboratory, mages unless something else is needed more. The first may take longer than
    the month, others only what is left of it. Whoever has waited since last month comes first."""
    f, can = m.f, recruitable_units.hiring(m.view, n)["commanders"]
    if f.provinces[n].commanders:
        return
    for turn in range(m.dials.heads):
        free = land_production.places(m.view, n)
        pick = next((w for w in wanted(m, n, can) if w and w[1] <= f.gold and (not turn or game_tables.kind(w[0]).place <= free)), None)
        if f.gold <= 40 or not pick:
            return
        m.do({"do": "hire", "at": n, "commanders": {str(pick[0]): 1}})
        if game_tables.kind(pick[0]).leads >= 40 and not game_tables.kind(pick[0]).mage:
            m.memory.setdefault("led", {})[str(n)] = f.turn
