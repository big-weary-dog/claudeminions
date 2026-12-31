"""What everyone does who has no other orders."""
from __future__ import annotations

from ...dominions import game_tables, order_codes
from ..questions import commander_skills, fighting_god, situation
from . import assign_leaders, magic
from .march_range import Range
from .month import Month
from .swappable_parts import Part


def household(view, wandered: dict[str, int]) -> list[dict]:
    """What everyone does without being asked: mages study, priests preach, scouts look around. While our god is dead,
    every priest calls him back, mages too: nobody else spreads our faith as he does (manual, "Call God" and "Increasing your dominion")."""
    out, f, mourning = [], view.orders, fighting_god.dead(view)
    for c in f.commanders:
        kind, here = game_tables.kind(c.unit.kind), c.unit.province
        calls = mourning and here in view.mine and not f.why_not(c, order_codes.CALL_GOD)
        # Orders last until there are new ones. Who hid last month moves on, and who called our god goes back to work once he lives.
        if f.army(c) or c.order not in (order_codes.DEFEND, order_codes.HIDE, order_codes.CALL_GOD, *((order_codes.PREACH, order_codes.RESEARCH) if calls else ())):
            continue
        if calls:
            out.append({"do": "call god", "who": c.number})
        elif not f.why_not(c, order_codes.RESEARCH):
            out.append({"do": "research", "who": c.number})
        elif commander_skills.scouting(kind) and view.near(here):
            fresh = [n for n in view.near(here) if n not in view.mine]
            if here in view.mine and not fresh:
                fresh = view.near(here)
            if fresh and (here in view.mine or wandered.get(str(here), 0) < f.turn - 1):
                out.append({"do": "sneak", "who": c.number, "to": min(fresh, key=lambda n: (wandered.get(str(n), 0), n))})
            elif here not in view.mine:
                out.append({"do": "hide", "who": c.number})
        elif kind.stealthy and kind.leads >= commander_skills.CAPTAIN and not kind.mage and here != view.home and f.levels(c).get("holy", 0) < 3:
            continue                                        # nobody to lead here: `errands` sends them to where soldiers are
        elif not f.why_not(c, order_codes.PREACH) and here in view.mine and c.unit.kind not in view.silent:
            out.append({"do": "preach", "who": c.number})
    return out


def come_out(view) -> list[dict]:
    """Whoever hid last month and has been given soldiers who cannot hide: the game would refuse the old order."""
    f = view.orders
    return [{"do": "defend", "who": c.number} for c in f.commanders
            if c.order == order_codes.HIDE and any(not game_tables.kind(u.kind).stealthy for u in f.army(c))]


ERRANDS = Part("errands", "scouts, priests, assassins, and leaders and mages who were left behind", scores="Scouting", keeps=("wandered",))


@ERRANDS.version("household")
def errands(m: Month) -> None:
    """The household goes about its work, and whoever was left behind goes where they are of use."""
    f, v = m.f, m.view
    wandered = m.memory.setdefault("wandered", {})
    if god := fighting_god.awake(v):                    # the attack plan had nothing for him
        magic.works(m, god)
    priests = [c for c in f.commanders if f.levels(c).get("holy") and c.number not in m.moved and c.unit.province in v.mine
               and not f.army(c)]
    for c in priests:                                   # those who love temples build them away from home
        here = v.reports[c.unit.province]
        if m.temper.priests > 2 and not here.temple and f.gold > f.bill(c.unit.province, order_codes.TEMPLE) + 300 and m.do({"do": "build temple", "who": c.number}):
            m.moved.add(c.number)
    for a in household(v, wandered):
        if a["who"] in m.moved:
            continue
        if m.do(a, quiet=True) and a["do"] == "sneak":
            wandered[str(a["to"])] = f.turn
    for c in f.commanders:
        if c.unit.province not in v.mine and game_tables.kind(c.unit.kind).assassin and not f.why_not(c, order_codes.ASSASSINATE) and m.chance(0.5):
            m.do({"do": "assassinate", "who": c.number})
    assign_leaders.walk(m)
    lost = [c for c in f.commanders if c.number not in m.moved and not f.army(c) and game_tables.kind(c.unit.kind).leads
            and not game_tables.kind(c.unit.kind).mage and c.unit.province in v.mine and c.unit.province != v.home
            and c.order == order_codes.DEFEND and not situation.idle_troops(v, c.unit.province)]
    go = Range(m)
    for c in lost if v.home in v.mine else ():          # leaders without soldiers go home to fetch some
        if c.unit.province in (way := go.paths(v.home, [c])):
            m.do({"do": "move", "who": c.number, "to": way[c.unit.province][1]}, quiet=True)
    busy = {c.unit.province for c in f.commanders if f.army(c)}
    for c in f.commanders:                              # mages left behind by an army look for the nearest laboratory
        here = c.unit.province
        if c.number in m.moved or not game_tables.kind(c.unit.kind).mage or f.army(c) or here not in v.mine or v.reports[here].lab \
                or here in busy or c.order != order_codes.DEFEND:
            continue
        if labs := [(way[here][0], n) for n in v.mine if v.reports[n].lab and here in (way := go.paths(n, [c]))]:
            m.do({"do": "move", "who": c.number, "to": go.paths(min(labs)[1], [c])[here][1]}, quiet=True)
    for a in come_out(v):
        if a["who"] not in m.moved:
            m.do(a, quiet=True)
    magic.hand_out(m)
