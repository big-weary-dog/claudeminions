"""Soldiers without a leader and leaders without soldiers: who goes to whom, and where somebody is hired instead.

    trips, coming = fetch(view, moved, mason)       # orders for captains without soldiers, and how many each land's crowd loses to them
    hires(view, coming)                             # orders to hire a captain on the spot, outside the forts

Nothing here gives orders or remembers anything. `Bot` does that, if `Dials.fetch` is on.
"""
from __future__ import annotations

from collections import Counter
from typing import Callable

from . import brief, codes, gamedata, steward
from .orders import Commander

FEW = 8                         # so many soldiers are worth a captain's walk, or a captain's price


def room(c: Commander) -> int:
    return min(gamedata.kind(c.unit.kind).leads, steward.FULL_SQUAD)


def crowds(view) -> dict[int, int]:
    """Soldiers without a leader: {land: how many}."""
    return {n: many for n in sorted(view.mine) if (many := len(brief.idle_troops(view, n))) >= FEW}


def free(view, moved: set[int], mason: int = 0) -> list[Commander]:
    """Captains on our land with neither soldiers nor orders. One of them stays at home for the recruits."""
    f = view.orders
    out = [c for c in f.commanders if c.number not in moved and c.number != mason and c.order == codes.DEFEND and not f.army(c)
           and c.unit.province in view.mine and not gamedata.kind(c.unit.kind).mage and gamedata.kind(c.unit.kind).leads >= steward.CAPTAIN
           and c.name != view.gods.get(f.nation)]
    stays = next((c for c in out if c.unit.province == view.home), None)
    return [c for c in out if c is not stays]


def pairs(view, heads: list[Commander], waiting: dict[int, int], hire: Callable[[int], bool]) -> list[tuple[Commander, int, int]]:
    """Who goes where, and how many months that takes. Whoever is a month away is there as soon as a captain hired on the spot,
    and costs nothing. Where one can be hired, nobody comes from farther away. The nearest go first, then to the biggest crowds."""
    left, out, idle = dict(waiting), [], {c.number: c for c in heads}
    ways = {n: view.paths(n) for n in waiting}
    walks = sorted((ways[n][c.unit.province][0], -waiting[n], n, c.number) for n in waiting for c in heads if c.unit.province in ways[n])
    for months, _, n, who in walks:
        if months and who in idle and left[n] >= FEW and (months == 1 or not hire(n)):
            left[n] -= room(idle[who])
            out.append((idle.pop(who), n, months))
    return out


def affordable(view, n: int) -> tuple[int, int] | None:
    """The captain we could hire there this month: (type, gold)."""
    f = view.orders
    if f.provinces[n].commanders or view.reports[n].fort_holder != f.nation:
        return None
    pick = steward.leader(view, n)
    return pick if pick and pick[1] <= f.gold else None


def fetch(view, moved: set[int], mason: int = 0) -> tuple[list[dict], Counter]:
    """Orders for the captains who go, and room for how many soldiers arrives where next month."""
    orders, coming = [], Counter()
    for c, n, months in pairs(view, free(view, moved, mason), crowds(view), lambda n: bool(affordable(view, n))):
        orders.append({"do": "move", "who": c.number, "to": view.paths(n)[c.unit.province][1]})
        coming[n] += room(c) if months == 1 else 0
    return orders, coming


def hires(view, coming: Counter) -> list[dict]:
    """A captain wherever soldiers wait outside the forts and nobody is about to come. In a fort, `Bot._recruit` sees to it."""
    out, purse = [], view.orders.gold
    for n, many in crowds(view).items():
        if not view.reports[n].fort and many - coming[n] >= FEW and (pick := affordable(view, n)) and pick[1] <= purse:
            purse -= pick[1]
            out.append({"do": "hire", "at": n, "commanders": {str(pick[0]): 1}})
    return out
