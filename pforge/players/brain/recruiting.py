"""What the month's gold buys: commanders, soldiers, mercenaries and local guards."""
from __future__ import annotations

from .. import brief, codes, gamedata
from . import building, buying, captains, leading, scholars, strength
from .month import Month
from .parts import Part


def scout(view, province: int, plain: bool = False) -> tuple[int, int] | None:
    """The cheapest who can hide. *plain* asks for real scouts, who lead nobody and cast nothing."""
    can = [(k, price) for k, price in brief.hiring(view, province)["commanders"].items()
           if gamedata.kind(k).stealthy and gamedata.kind(k).leads < captains.CAPTAIN
           and not (plain and (gamedata.kind(k).leads or gamedata.kind(k).mage or gamedata.kind(k).assassin))]
    return min(can, key=lambda x: x[1], default=None)


def spies(m: Month) -> int:
    """How many of ours look around: scouts, and assassins."""
    return sum(captains.scouting(k) or k.assassin for c in m.f.commanders for k in [gamedata.kind(c.unit.kind)])


def scouts(m: Month) -> None:
    """Hire scouts away from the forts, whose one commander a month is better spent on a mage or a captain."""
    f, v = m.f, m.view
    m.local_scouts = False
    front = lambda n: -sum(x not in v.mine for x in v.near(n))                                      # noqa: E731
    for n in sorted((n for n in v.mine if not v.reports[n].fort and v.reports[n].fort_holder == f.nation), key=lambda n: (front(n), n)):
        pick = scout(v, n, plain=True)
        if not pick or (v.reports[n].unrest or 0) >= 30:
            continue
        m.local_scouts = True
        if spies(m) < m.temper.scouts and f.turn > 1 and pick[1] <= f.gold - 40 and not f.provinces[n].commanders:
            m.do({"do": "hire", "at": n, "commanders": {str(pick[0]): 1}})
        return


def recruit(m: Month, n: int) -> None:
    """One commander a month in every fort and laboratory, a mage unless something else is needed more. Then soldiers."""
    f, v, t = m.f, m.view, m.temper
    fort, queue, can = bool(v.reports[n].fort), f.provinces[n], brief.hiring(v, n)["commanders"]
    kinds = [gamedata.kind(c.unit.kind) for c in f.commanders]
    count = lambda test: sum(map(test, kinds))                                                      # noqa: E731
    year = min(1.0, 0.3 + f.turn / 12)
    cheapest = lambda test: min(((k, price) for k, price in can.items() if test(gamedata.kind(k))), key=lambda x: x[1], default=None)    # noqa: E731
    if not queue.commanders and f.gold > 40:
        room = sum(max(0, min(gamedata.kind(c.unit.kind).leads, captains.FULL_SQUAD) - len(f.army(c))) for c in f.commanders
                   if not gamedata.kind(c.unit.kind).mage and c.unit.province == n and c.order != codes.MOVE)      # those who march off lead nobody here
        lead = leading.LEAD(m)
        waiting = lead.waiting(n)
        wants = []
        heads = count(lambda k: k.leads >= 40 and not k.mage)
        if fort and m.builder and f.turn > 2:
            wants.append(cheapest(lambda k: not k.stealthy and not k.mage))
            m.builder = False
        elif fort and m.memory.get("led", {}).get(str(n), -9) < f.turn - lead.pause(waiting) and (
                waiting >= m.dials.captain_for and room < waiting or f.turn < 6 and heads < m.dials.captains):
            wants.append(captains.leader(v, n))              # not two months in a row: mages want the place too
        # reports come from next door anyway, so one scout is worth a mage's place, and more only to those who love spying
        if fort and not m.local_scouts and spies(m) < (t.scouts if t.scouts > 2 else min(1, t.scouts)) and f.turn > 1 and m.chance(0.5):
            sly = [k for k in can if gamedata.kind(k).stealthy and (gamedata.kind(k).assassin or gamedata.kind(k).spy)]
            wants.append((sly[0], can[sly[0]]) if sly and t.scouts > 2 and m.chance(0.6) else scout(v, n))
        if fort and count(lambda k: k.priest and not k.mage) < t.priests * year and m.chance(0.4):
            wants.append(cheapest(lambda k: k.priest and not k.mage))
        # for the second fort a mage can wait a month, but not for the ones after it: mages are what forts are for
        near = len(building.forts(v)) < 2 and m.saving and f.gold < m.saving <= f.gold + 0.9 * buying.income(v)
        if not near and f.turn >= m.dials.mage_month and count(lambda k: k.mage) < 3 + t.mages * f.turn / 6 + 2 * len(building.forts(v)):
            goal = m.memory.get("goal") or [""]
            needs = next((s.needs for s in gamedata.spells() if s.name == goal[0]), {})
            wants.append(scholars.mage(v, n, f.gold, needs))
        if pick := next((w for w in wants if w and w[1] <= f.gold), None):
            m.do({"do": "hire", "at": n, "commanders": {str(pick[0]): 1}})
            if gamedata.kind(pick[0]).leads >= 40 and not gamedata.kind(pick[0]).mage:
                m.memory.setdefault("led", {})[str(n)] = f.turn
    if not fort:
        return
    have = buying.measured(m, n)
    if late := buying.late(v, n, have):
        m.do({"do": "unhire", "at": n, "troops": {str(k): many for k, many in late.items()}}, quiet=True)
    purse = f.gold
    massing = m.memory.get("massing") or [0, 0, 0]
    if m.saving:                                 # a fort is worth more than this month's soldiers, a fight nearly won is not
        purse = min(purse, max(f.gold - m.saving, int((m.dials.fort_share + (0.2 if massing[0] and massing[2] <= 25 or len(building.forts(v)) > 1 else 0)) * buying.income(v))))
    if troops := buying.BUYER(m, n, purse, m.elite, have):
        m.do({"do": "hire", "at": n, "troops": {str(k): many for k, many in troops.items()}})
    m.memory.setdefault("queued", {})[str(n)] = [round(have.arms), round(have.points), len(f.provinces[n].troops)]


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
        here = [c for c in f.commanders if c.unit.province == n and gamedata.kind(c.unit.kind).leads >= 40]
        if not here and not queue.commanders:
            if not (lead := captains.leader(v, n)) or not m.do({"do": "hire", "at": n, "commanders": {str(lead[0]): 1}}):
                continue
        if lot and idle + len(queue.troops) < 40:
            m.do({"do": "hire", "at": n, "troops": {str(k): many for k, many in lot.items()}})


def leftovers(m: Month, rivals: set[int]) -> None:
    """Gold that lies around does nothing. Beyond what we save for a fort, it becomes soldiers and walls."""
    f, v = m.f, m.view
    spare = lambda: f.gold - m.saving - 60                                                       # noqa: E731
    lands = [n for n in v.mine if v.reports[n].fort_holder == f.nation and (v.reports[n].unrest or 0) < 40]
    front = lambda n: sum(x not in v.mine for x in v.near(n))                                       # noqa: E731
    for n in sorted(lands, key=lambda n: (n != v.home, not v.reports[n].fort, -front(n), n)):
        if spare() < 100:
            return
        waiting = len(brief.idle_troops(v, n))
        heads = [c for c in f.commanders if c.unit.province == n and gamedata.kind(c.unit.kind).leads >= 40]
        if waiting > 60 or not v.reports[n].fort and len(f.provinces[n].troops) > 30:
            continue
        lot = buying.BUYER(m, n, spare(), m.elite, buying.measured(m, n, False))
        if sum(lot.values()) < 5:
            continue
        if not heads and not f.provinces[n].commanders and not v.reports[n].fort:
            if not (lead := captains.leader(v, n)) or lead[1] > spare() - 60 or not m.do({"do": "hire", "at": n, "commanders": {str(lead[0]): 1}}):
                continue
            lot = buying.BUYER(m, n, spare(), m.elite, buying.measured(m, n, False))
        if lot:
            m.do({"do": "hire", "at": n, "troops": {str(k): many for k, many in lot.items()}})
    for step in (10, 15, 20, 25):                       # walls never march, so they come last
        for n in sorted(lands, key=lambda n: (-sum(x in rivals for x in v.near(n)), -front(n), n)):
            if spare() < 150 or not front(n):
                break
            now, level = f.facts(n)["defence"], min(step, (v.reports[n].population or 0) // 10)
            if now < level and sum(range(now + 1, level + 1)) <= spare():
                m.do({"do": "raise defence", "at": n, "level": level}, quiet=True)


RECRUIT = Part("recruiting", "everything the month's gold is spent on, except buildings",
               scores="Recruiting", keeps=("led", "queued", "better", "no mercs"))


@RECRUIT.version("rules")
def purse(m: Month) -> None:
    """Scouts, commanders and soldiers where there is a fort or a laboratory, mercenaries, villagers, local guards. In this order."""
    f, v, t = m.f, m.view, m.temper
    leading.LEAD(m).hire()
    scouts(m)
    for n in sorted(v.mine, key=lambda n: (n != v.home, n)):
        if (v.reports[n].fort or v.reports[n].lab) and v.reports[n].fort_holder == f.nation:
            recruit(m, n)
    free = [c for c in v.companies if c.employer < 0 and c.troop and c.troops and c.number not in f.bids]
    if free and v.home in v.mine and f.turn >= m.memory.get("no mercs", 0) and m.chance(
            max(t.mercs, 0.95 if f.gold - m.saving > 400 or f.turn < 5 and f.gold > 400 else 0)):
        best = max(free, key=lambda c: c.troops * strength.worth(c.troop))
        price = int(best.troops * max(9, gamedata.gold(best.troop)) * m.dice.uniform(0.8, 1.3))
        if price < f.gold - 100 - m.saving:
            m.do({"do": "bid", "company": best.number, "gold": price, "at": v.home})
    villagers(m)
    rivals = {n for n, h in v.holders.items() if (h or 0) > 4 and n not in v.mine and v.treaties.get(h, 0) >= 0}
    for n in sorted(v.mine, key=lambda n: (n != v.home, n)):        # local guards where a rival could walk in
        exposed = any(x in rivals for x in v.near(n))
        level = 15 if v.reports[n].fort and f.turn > 7 else 10 if exposed else 0
        level = min(level, (v.reports[n].population or 0) // 10)
        if level > f.facts(n)["defence"] and v.reports[n].fort_holder == f.nation and f.gold > 350 + m.saving // 3:
            m.do({"do": "raise defence", "at": n, "level": level}, quiet=True)
    if t.defence and f.gold > 250 + m.saving:
        for n in sorted(v.mine):
            if any(x not in v.mine for x in v.near(n)) and v.reports[n].fort_holder == f.nation and f.gold > 200:
                level = min(t.defence, (v.reports[n].population or 0) // 10, 100)
                if f.facts(n)["defence"] < level:
                    m.do({"do": "raise defence", "at": n, "level": level}, quiet=True)
    leftovers(m, rivals)
