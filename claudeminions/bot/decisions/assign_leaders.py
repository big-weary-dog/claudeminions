"""Soldiers without a leader and leaders without soldiers: who goes to whom, and where somebody is hired instead.

What the parts have to agree on is in `m.coming`.
"""
from __future__ import annotations

from collections import Counter
from typing import Callable

from ...battles import fort_sieges
from ...dominions import game_tables, order_codes
from ...dominions.order_file import Commander, Unit
from ..questions import commander_skills, situation, travel, unit_strength
from ..questions.leaderless_soldiers import affordable, crowds, free, room, worth
from . import building, sieges, water_breathing
from .many_mages import MAGES
from .march_range import Range
from .month import Month
from .swappable_parts import Part

NEAR = 3                        # months for which soldiers wait for a captain without work, when the gold is for mages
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


def to_come(m: Month) -> list[tuple[Commander, Counter]]:
    """Soldiers without a leader, each crowd with the captain who could be hired for it now and leads it from next month on. So the war plan knows
    what they are still good for, and what it means to leave them behind."""
    out, purse, many = [], m.f.gold, crowds(m.view, FEW)
    for n in sorted(many, key=lambda n: (-many[n], n)):
        waiting = [k for k in (game_tables.kind(x) for x, _ in m.f.provinces[n].commanders) if k.leads >= commander_skills.CAPTAIN and not k.mage]
        kind, gold = (max(waiting, key=lambda k: k.leads).number, 0) if waiting else affordable(m.view, n) or (0, 0)
        if kind and gold <= purse:
            purse -= gold
            men = [u.kind for u in situation.idle_troops(m.view, n)][:game_tables.kind(kind).leads]
            out.append((Commander(-n, "", Unit(-n, kind, 0, n, -1, m.f.nation, 0), order_codes.DEFEND, 0, 0), Counter(men)))
    return out


def fill(m: Month) -> None:
    """Before anybody marches: soldiers get the leaders who are there, and the mason helps out for a crowd, unless the
    first new fort waits for him: it has a date, and for the crowd somebody else can be hired."""
    mason = building.mason(m)
    water_breathing.RINGS(m)
    SUMMONED(m)
    m.do(*muster(m.view, mason, {*m.apart, *m.on_site}), quiet=True)
    crowd = lambda c: worth(m.view, c.unit.province) >= CROWD                   # noqa: E731
    if building.time_left(m) is None and any(c.number == mason and crowd(c) for c in m.f.commanders):
        m.do(*[a for a in muster(m.view, 0, {*m.apart, *m.on_site}) if a["who"] == mason], quiet=True)


SUMMONED = Part("summoned", "who leads undead, demons and magic beings, whom ordinary captains cannot lead", usual="gifted")


@SUMMONED.version("nobody")
def unled(m: Month) -> None:
    """They stay where they were summoned."""


@SUMMONED.version("gifted")
def gifted(m: Month) -> None:
    """Whoever in the land can lead them. Captains first; a mage leaves the books only for soldiers worth at least what he costs himself, in a fight and at a rival's walls, those who
    lead the most for their price first. One who can go under water takes only soldiers who can as well, if there are a few: together they reach the sea."""
    f, v = m.f, m.view
    busy = m.moved | m.on_site | set(m.apart) | {building.mason(m)}
    for n in sorted(v.mine):
        for sort in ("undead", "magic"):
            men = [u.kind for u in situation.idle_troops(v, n, True) if game_tables.kind(u.kind).needs_leader_for == sort]
            heads = [(room, c) for c in f.commanders if men and c.unit.province == n and c.number not in busy and c.name != v.gods.get(f.nation)
                     and (room := situation.leads_summoned(v, c, sort))]
            price = lambda c: game_tables.gold(c.unit.kind, True) if game_tables.kind(c.unit.kind).mage and not f.army(c) else 0      # noqa: E731
            for room, c in sorted(heads, key=lambda x: (price(x[1]) / x[0], -x[0], x[1].number)):
                his, wet = situation.led(v, c), [k for k in men if travel.dives(k)]
                diver = travel.breathes(f, c) and all(travel.dives(u.kind) for u in his) and (his or len(wet) >= FEW)
                some = Counter((wet if diver else sorted(men, key=travel.dives))[:room])
                walls = sieges.worth_at_walls(m, n, fort_sieges.pull(some)) / m.soldier_worth
                if some and sum(unit_strength.stake(k) * many for k, many in some.items()) + walls >= price(c):
                    m.do({"do": "gather", "who": c.number, "troops": {str(k): many for k, many in some.items()}}, quiet=True)
                    men = list((Counter(men) - some).elements())


def walk(m: Month) -> None:
    """After the war plan: leaders without soldiers set out for some. The errands send the others home."""
    trips, m.coming = fetch(m.view, Range(m), m.moved, building.mason(m), room, NEAR if MAGES(m) else 1)
    m.moved |= {a["who"] for a in trips if m.do(a, quiet=True)}


def hire(m: Month) -> None:
    """Before any other gold is spent."""
    m.do(*hires(m.view, m.coming, m.awaited))


def waiting(m: Month, n: int) -> int:
    """The soldiers in a fort for whom a leader may have to be hired; those about to be recruited count as well."""
    here, queue = len(situation.idle_troops(m.view, n)), len(m.f.provinces[n].troops)
    soon = m.memory.get("queued", {}).get(str(n), [0, 0, 0])[2] if m.view.reports[n].fort else 0
    return max(0, here - m.coming[n]) + queue + soon


def pairs(go: Range, heads: list[Commander], waiting: dict[int, int], hire: Callable[[int], bool],
          left: Callable[[int, int], int]) -> list[tuple[Commander, int, int]]:
    """Who goes where, and how many months that takes. Whoever is a month away is there as soon as a captain hired on the spot,
    and costs nothing. Where one can be hired, nobody comes from farther away. The nearest go first, then to the biggest crowds. *left* says
    how big the crowd in a land still is once so many of its soldiers have a leader."""
    led, out, idle = Counter(), [], {c.number: c for c in heads}
    walks = sorted((way[c.unit.province][0], -waiting[n], n, c.number)
                   for n in waiting for c in heads if c.unit.province in (way := go.paths(n, [c])))
    for months, _, n, who in walks:
        if months and who in idle and left(n, led[n]) >= FEW and (months == 1 or not hire(n)):
            led[n] += room(idle[who])
            out.append((idle.pop(who), n, months))
    return out


def fetch(view, go: Range, moved: set[int], mason: int = 0, size: Callable[[Commander], int] = room, near: int = 1) -> tuple[list[dict], Counter]:
    """Orders for the captains who go, and room for how many soldiers arrives where next month, or within *near* months: for them nobody is hired."""
    orders, coming = [], Counter()
    for c, n, months in pairs(go, free(view, moved, mason), crowds(view, FEW), lambda n: near == 1 and bool(affordable(view, n)), lambda n, led: worth(view, n, led)):
        orders.append({"do": "move", "who": c.number, "to": go.paths(n, [c])[c.unit.province][1]})
        coming[n] += size(c) if months <= near else 0
    return orders, coming


def hires(view, coming: Counter, awaited: set[int] = frozenset()) -> list[dict]:
    """A captain wherever soldiers wait outside the forts and nobody is about to come. If the gold is short, those whom the war plan counts on come
    first, then the biggest crowds. In a fort, `hire_commanders.commander` sees to it; the gold for one who is counted on there is left."""
    out, purse, many = [], view.orders.gold, crowds(view, FEW)
    for n in sorted(many, key=lambda n: (n not in awaited, -many[n], n)):
        fort = bool(view.reports[n].fort)
        if (n in awaited or not fort) and worth(view, n, coming[n]) >= FEW and (pick := affordable(view, n)) and pick[1] <= purse:
            purse -= pick[1]
            if not fort:
                out.append({"do": "hire", "at": n, "commanders": {str(pick[0]): 1}})
    return out
