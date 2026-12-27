"""What everyone does who has no other orders."""
from __future__ import annotations

from .. import codes, gamedata
from ..ask import captains, situation
from . import leading, magic
from .marching import MARCHING
from .month import Month
from .parts import Part


def household(view, wandered: dict[str, int]) -> list[dict]:
    """What everyone does without being asked: mages study, priests preach, scouts look around."""
    out, f = [], view.orders
    for c in f.commanders:
        if f.army(c) or c.order not in (codes.DEFEND, codes.HIDE):          # who hid last month still has that order, and moves on
            continue
        kind, here = gamedata.kind(c.unit.kind), c.unit.province
        if not f.why_not(c, codes.RESEARCH):
            out.append({"do": "research", "who": c.number})
        elif captains.scouting(kind) and view.near(here):
            fresh = [n for n in view.near(here) if n not in view.mine]
            if here in view.mine and not fresh:
                fresh = view.near(here)
            if fresh and (here in view.mine or wandered.get(str(here), 0) < f.turn - 1):
                out.append({"do": "sneak", "who": c.number, "to": min(fresh, key=lambda n: (wandered.get(str(n), 0), n))})
            elif here not in view.mine:
                out.append({"do": "hide", "who": c.number})
        elif kind.stealthy and kind.leads >= captains.CAPTAIN and not kind.mage and here != view.home and f.levels(c).get("holy", 0) < 3:
            continue                                        # nobody to lead here: `errands` sends them to where soldiers are
        elif not f.why_not(c, codes.PREACH) and here in view.mine and c.unit.kind not in view.silent:
            out.append({"do": "preach", "who": c.number})
    return out


def come_out(view) -> list[dict]:
    """Whoever hid last month and has been given soldiers who cannot hide: the game would refuse the old order."""
    f = view.orders
    return [{"do": "defend", "who": c.number} for c in f.commanders
            if c.order == codes.HIDE and any(not gamedata.kind(u.kind).stealthy for u in f.army(c))]


ERRANDS = Part("errands", "scouts, priests, assassins, and leaders and mages who were left behind", scores="Scouting", keeps=("wandered",))


@ERRANDS.version("household")
def errands(m: Month) -> None:
    """The household goes about its work, and whoever was left behind goes where they are of use."""
    f, v = m.f, m.view
    wandered = m.memory.setdefault("wandered", {})
    priests = [c for c in f.commanders if f.levels(c).get("holy") and c.number not in m.moved and c.unit.province in v.mine
               and not f.army(c)]
    for c in priests:                                   # those who love temples build them away from home
        here = v.reports[c.unit.province]
        if m.temper.priests > 2 and not here.temple and f.gold > f.bill(c.unit.province, codes.TEMPLE) + 300 and m.do({"do": "build temple", "who": c.number}):
            m.moved.add(c.number)
    for a in household(v, wandered):
        if a["who"] in m.moved:
            continue
        if m.do(a, quiet=True) and a["do"] == "sneak":
            wandered[str(a["to"])] = f.turn
    for c in f.commanders:
        if c.unit.province not in v.mine and gamedata.kind(c.unit.kind).assassin and not f.why_not(c, codes.ASSASSINATE) and m.chance(0.5):
            m.do({"do": "assassinate", "who": c.number})
    leading.LEAD(m).walk()
    lost = [c for c in f.commanders if c.number not in m.moved and not f.army(c) and gamedata.kind(c.unit.kind).leads
            and not gamedata.kind(c.unit.kind).mage and c.unit.province in v.mine and c.unit.province != v.home
            and c.order == codes.DEFEND and not situation.idle_troops(v, c.unit.province)]
    go = MARCHING(m)
    for c in lost if v.home in v.mine else ():          # leaders without soldiers go home to fetch some
        if c.unit.province in (way := go.paths(v.home, [c])):
            m.do({"do": "move", "who": c.number, "to": way[c.unit.province][1]}, quiet=True)
    busy = {c.unit.province for c in f.commanders if f.army(c)}
    for c in f.commanders:                              # mages left behind by an army look for the nearest laboratory
        here = c.unit.province
        if c.number in m.moved or not gamedata.kind(c.unit.kind).mage or f.army(c) or here not in v.mine or v.reports[here].lab \
                or here in busy or c.order != codes.DEFEND:
            continue
        if labs := [(way[here][0], n) for n in v.mine if v.reports[n].lab and here in (way := go.paths(n, [c]))]:
            m.do({"do": "move", "who": c.number, "to": go.paths(min(labs)[1], [c])[here][1]}, quiet=True)
    for a in come_out(v):
        if a["who"] not in m.moved:
            m.do(a, quiet=True)
    magic.hand_out(m)
