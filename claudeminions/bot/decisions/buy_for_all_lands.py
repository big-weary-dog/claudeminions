"""Two more versions of recruiting, which leave the choice to recruiting_plan.py: one plan for all lands instead of one land after another.

"hire" buys the soldiers that "rules" would, "monthly" the party that does best against the garrisons ahead. Priests, mages, mercenaries
and local guards are the same as with "rules".
"""
from __future__ import annotations

from ...battles import quick_battle
from ...dominions import game_tables
from .. import best_party, recruiting_plan
from ..best_party import Means
from ..questions import commander_skills, land_production, recruitable_units, situation
from . import (
    budget, choose_soldiers, fort_soldiers, hire_commanders, hire_mages, local_guards, mercenaries, recruiting, win_chances)
from .month import Month
from .recruiting import RECRUIT

FOES = 12                       # garrisons to prepare for: more take longer and change little


def ahead(m: Month) -> list[quick_battle.Force]:
    """The garrisons our soldiers will meet, as far as scouts have told: first the one we gather for, then the nearest to the capital."""
    v, aim, way = m.view, (m.memory.get("massing") or [0])[0], m.view.paths(m.view.home)
    lands: dict[int, int] = {}
    for n in v.mine:
        for x in v.near(n):
            if x not in v.mine and (v.holders.get(x) or 0) <= 4:
                lands[x] = min(lands.get(x, 99), way.get(n, (99,))[0])
    known = (win_chances.Foe.of(m, x) for x in sorted(lands, key=lambda x: (x != aim, lands[x], x)))
    return [foe.line() for foe in known if foe.share and foe.units][:FOES]


def march(m: Month) -> int:
    """Months from the capital to the nearest land that we could take."""
    v, way = m.view, m.view.paths(m.view.home)
    return max(1, min((way[n][0] for n in v.mine if n in way and any(x not in v.mine and (v.holders.get(x) or 0) <= 4 for x in v.near(n))), default=1))


def shops(m: Month, offices: list[int], measured: dict[int, Means]) -> list[recruiting_plan.Shop]:
    """What every land offers this month, less whatever is in its queue."""
    v, out = m.view, []
    villages = [n for n in sorted(v.mine) if n not in offices and v.reports[n].fort_holder == m.f.nation and (v.reports[n].unrest or 0) < 30]
    for n in offices + villages:
        can, fort = recruitable_units.hiring(v, n), bool(v.reports[n].fort)
        leaders = {k: price for k, price in can["commanders"].items() if not game_tables.kind(k).mage}
        raises = fort or (v.reports[n].resources or 0) >= m.dials.locals_iron
        out.append(recruiting_plan.Shop(n, can["troops"] if raises else {}, {} if m.f.provinces[n].commanders else leaders,
                             land_production.left(v, n, measured.get(n) or land_production.means(v, n)), fort))
    return out


def needs(m: Month, offers: list[recruiting_plan.Shop], gold: float) -> recruiting_plan.Need:
    v, f, idle = m.view, m.f, [c for c in m.f.commanders if not m.f.army(c) and commander_skills.CAPTAIN <= game_tables.kind(c.unit.kind).leads and not game_tables.kind(c.unit.kind).mage]
    forts = [s.land for s in offers if s.fort]
    away = any(not s.fort and commander_skills.scout(v, s.land, plain=True) for s in offers)
    return recruiting_plan.Need(gold, ahead(m), waiting=sum(max(0, len(situation.idle_troops(v, n)) - m.coming[n]) + len(f.provinces[n].troops) for n in sorted(v.mine)),
                     room=sum(hire_commanders.room(m, n) for n in sorted(v.mine)), scouts=max(0, hire_commanders.spies_wanted(m, away) - commander_skills.spies(v)) if f.turn > 1 else 0,
                     months=march(m), ferries=sum(c.unit.province not in forts for c in idle))


def cost(picks: dict[int, tuple[int, int]]) -> int:
    return sum(price for _, price in picks.values())


def shop(m: Month, choose: recruiting_plan.Choice) -> None:
    """The whole month. Gold for the priest or mage that a fort should have is set aside first; they come where no captain or scout took the place."""
    f, v = m.f, m.view
    mercenaries.MERCS(m).first()
    offices = recruiting.offices(m)
    measured = {n: land_production.means(v, n) for n in offices if v.reports[n].fort}
    for n, have in measured.items():
        fort_soldiers.dismiss(m, n, have)
    learned: dict[int, tuple[int, int]] = {}
    for n in offices:
        if f.provinces[n].commanders:
            continue
        can = recruitable_units.hiring(v, n)["commanders"]
        if n in measured and m.builder and f.turn > 2 and (pick := commander_skills.builder(can)) and pick[1] <= f.gold:
            m.builder = not m.do({"do": "hire", "at": n, "commanders": {str(pick[0]): 1}})
        elif pick := next((w for w in hire_mages.specialists(m, n, can) if w and w[1] <= f.gold - cost(learned)), None):
            learned[n] = pick
    offers = shops(m, offices, {n: land_production.beside(have, learned[n][0]) if n in learned else have for n, have in measured.items()})
    raises = {s.land: s.troops for s in offers}
    plan = lambda: recruiting_plan.recruit(offers, needs(m, offers, max(0, budget.allowance(m) - cost(learned))), choose)         # noqa: E731
    buys = plan()
    if taken := [n for n in learned if any(x.land == n and x.kind not in raises[n] for x in buys)]:
        for n in taken:                                     # a captain or scout has the place, so soldiers get the gold
            del learned[n]
        buys = plan()
    for x in buys:
        m.do({"do": "hire", "at": x.land, "troops" if x.kind in raises[x.land] else "commanders": {str(x.kind): x.count}})
    for n, (kind, price) in learned.items():
        if not f.provinces[n].commanders and price <= f.gold:
            m.do({"do": "hire", "at": n, "commanders": {str(kind): 1}})
    for n, have in measured.items():
        fort_soldiers.note_queue(m, n, have)
    mercenaries.MERCS(m).last()
    local_guards.guards(m)
    local_guards.walls(m)


@RECRUIT.version("hire")
def hired(m: Month) -> None:
    foes = choose_soldiers.prey(m, m.view.home)
    shop(m, lambda prices, gold, have, chief, garrisons: choose_soldiers.raised(prices, gold, have, m.elite, foes, m.dials.tailor))


@RECRUIT.version("monthly")
def monthly(m: Month) -> None:
    shop(m, best_party.monthly)
