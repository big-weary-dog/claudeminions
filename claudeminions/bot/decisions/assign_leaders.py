"""Soldiers without a leader and leaders without soldiers: who goes to whom, and where somebody is hired instead.

What the parts have to agree on is in `m.coming`.
"""
from __future__ import annotations

from collections import Counter
from typing import Callable

from ...dominions import game_tables, order_codes
from ...dominions.order_file import Commander
from ..questions import commander_skills, situation, travel
from ..questions.leaderless_soldiers import affordable, crowds, free, idle_captains, room
from . import building
from .budget import allowance
from .march_range import Range
from .month import Month

FEW = 8                         # so many soldiers are worth a captain's walk, or a captain's price
CROWD = 12                      # so many take the builder of our forts along, if nobody else leads them


def leaders(view, n: int, spare: int = 0, apart: set[int] = frozenset()) -> list[Commander]:
    """Who could take soldiers in this land."""
    return [c for c in view.orders.commanders if c.unit.province == n and game_tables.kind(c.unit.kind).leads and not game_tables.kind(c.unit.kind).mage
            and c.number != spare and c.number not in apart and c.name != view.gods.get(view.orders.nation)]


def muster(view, spare: int = 0, apart: set[int] = frozenset()) -> list[dict]:
    """Put idle troops under whoever can lead them, in each province, but not under mages: they have books to read.
    First comes who gets as far as the soldiers he would take, then who is likeliest to win with them, and if two win the same with
    them the biggest army. Those he leads already do not count: a nearly full army gains little from five more, and the others make a second one.
    Who leads 80 is full, but the game gives a captain with room all that he can lead.
    The god stays out of it. *spare* is a commander with other work to do, and those *apart* are not ours to fill."""
    out = []
    for n in sorted(view.mine):
        idle = [u.kind for u in situation.idle_troops(view, n)]                    # the fastest first, as he takes them
        left = {c.number: (c, game_tables.kind(c.unit.kind).leads - len(situation.led(view, c))) for c in leaders(view, n, spare, apart)
                if room(c) > len(situation.led(view, c))}
        while idle and left:
            c, many = max(left.values(), key=lambda x: (travel.keeps_up((k := x[0].unit.kind), idle[:x[1]], view.orders.march(x[0])),
                                                        commander_skills.wins(k, tuple(sorted(Counter(idle[:x[1]]).items()))),
                                                        len(situation.led(view, x[0])))) if len(left) > 1 else next(iter(left.values()))
            out.append({"do": "gather", "who": c.number})
            idle = idle[many:]
            del left[c.number]
    return out


def fill(m: Month) -> None:
    """Before anybody marches: soldiers get the leaders who are there, and the mason helps out for a crowd."""
    send_home(m)
    mason = building.mason(m)
    m.do(*muster(m.view, mason, {*m.apart, *m.on_site}), quiet=True)
    crowd = lambda c: len(situation.idle_troops(m.view, c.unit.province)) >= CROWD                   # noqa: E731
    if any(c.number == mason and crowd(c) for c in m.f.commanders):
        m.do(*[a for a in muster(m.view, 0, {*m.apart, *m.on_site}) if a["who"] == mason], quiet=True)


def walk(m: Month) -> None:
    """After the war plan: leaders without soldiers set out for some. The errands send the others home."""
    trips, m.coming = fetch(m.view, Range(m), m.moved, building.mason(m), room)
    m.moved |= {a["who"] for a in trips if m.do(a, quiet=True)}


def hire(m: Month) -> None:
    """Before any other gold is spent."""
    m.do(*hires(m.view, m.coming))


def captain_at_home(m: Month) -> tuple[int, int, int] | None:
    """Who is hired so that one captain always waits at home for the recruits: (land, type, gold). Hired when they are there, he would come
    too late. He is hired among conquered people a month away, for the places at home belong to mages. Nobody if one is at home or on his way there,
    or if two of ours idle in one land: then one of those can go."""
    f, v = m.f, m.view
    if v.home not in v.mine or m.memory.get("homeward", [0, 0])[1] >= f.turn - 1:
        return None
    busy = {building.mason(m), m.memory.get("prophet")}
    leads = lambda kind: game_tables.kind(kind).leads >= commander_skills.CAPTAIN and not game_tables.kind(kind).mage                # noqa: E731
    if (any(c.number not in busy and c.order != order_codes.MOVE and leads(c.unit.kind) for c in leaders(v, v.home))
            or any(leads(k) for k, _ in f.provinces[v.home].commanders)):
        return None
    if max(Counter(c.unit.province for c in idle_captains(v, m.moved, building.mason(m))).values(), default=0) > 1:
        return None
    go = Range(m)
    near = [(pick[1], n, pick[0]) for n in sorted(v.mine) if n != v.home and not v.reports[n].fort and (pick := affordable(v, n)) and pick[1] <= allowance(m)
            and go.walk(v.home, travel.pace([pick[0]])).get(n, (99,))[0] <= 1]
    return (lambda gold, n, who: (n, who, gold))(*min(near)) if near else None


def send_home(m: Month) -> None:
    """The captain hired last month to wait at home sets out before anybody finds him other work."""
    n, turn = m.memory.get("homeward", [0, 0])
    if turn != m.f.turn - 1:
        return
    c = next((c for c in idle_captains(m.view, m.moved, building.mason(m)) if c.unit.province == n), None)
    if c and (way := Range(m).paths(m.view.home, [c]).get(n)) and m.do({"do": "move", "who": c.number, "to": way[1]}, quiet=True):
        m.moved.add(c.number)


def waiting(m: Month, n: int) -> int:
    """The soldiers in a fort for whom a leader may have to be hired; those about to be recruited count as well."""
    here, queue = len(situation.idle_troops(m.view, n)), len(m.f.provinces[n].troops)
    soon = m.memory.get("queued", {}).get(str(n), [0, 0, 0])[2] if m.view.reports[n].fort else 0
    return max(0, here - m.coming[n]) + queue + soon


def pairs(go: Range, heads: list[Commander], waiting: dict[int, int], hire: Callable[[int], bool]) -> list[tuple[Commander, int, int]]:
    """Who goes where, and how many months that takes. Whoever is a month away is there as soon as a captain hired on the spot,
    and costs nothing. Where one can be hired, nobody comes from farther away. The nearest go first, then to the biggest crowds."""
    left, out, idle = dict(waiting), [], {c.number: c for c in heads}
    walks = sorted((way[c.unit.province][0], -waiting[n], n, c.number)
                   for n in waiting for c in heads if c.unit.province in (way := go.paths(n, [c])))
    for months, _, n, who in walks:
        if months and who in idle and left[n] >= FEW and (months == 1 or not hire(n)):
            left[n] -= room(idle[who])
            out.append((idle.pop(who), n, months))
    return out


def fetch(view, go: Range, moved: set[int], mason: int = 0, size: Callable[[Commander], int] = room) -> tuple[list[dict], Counter]:
    """Orders for the captains who go, and room for how many soldiers arrives where next month."""
    orders, coming = [], Counter()
    for c, n, months in pairs(go, free(view, moved, mason), crowds(view, FEW), lambda n: bool(affordable(view, n))):
        orders.append({"do": "move", "who": c.number, "to": go.paths(n, [c])[c.unit.province][1]})
        coming[n] += size(c) if months == 1 else 0
    return orders, coming


def hires(view, coming: Counter) -> list[dict]:
    """A captain wherever soldiers wait outside the forts and nobody is about to come. In a fort, `hire_commanders.commander` sees to it."""
    out, purse = [], view.orders.gold
    for n, many in crowds(view, FEW).items():
        if not view.reports[n].fort and many - coming[n] >= FEW and (pick := affordable(view, n)) and pick[1] <= purse:
            purse -= pick[1]
            out.append({"do": "hire", "at": n, "commanders": {str(pick[0]): 1}})
    return out
