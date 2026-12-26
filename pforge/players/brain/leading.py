"""Soldiers without a leader and leaders without soldiers: who goes to whom, and where somebody is hired instead.

Other parts ask the version of this month: `LEAD(m).fill()`. What they have to agree on is in `m.coming`.
"""
from __future__ import annotations

from collections import Counter
from typing import Callable

from .. import brief, codes, gamedata
from ..orders import Commander
from ..ask import captains
from . import building
from .month import Month
from .parts import Part

FEW = 8                         # so many soldiers are worth a captain's walk, or a captain's price
CROWD = 12                      # so many take the builder of our forts along, if nobody else leads them

def muster(view, spare: int = 0, apart: set[int] = frozenset()) -> list[dict]:
    """Put idle troops under whoever can lead them, in each province, but not under mages: they have books to read.
    The god stays out of it. *spare* is a commander with other work to do, and those *apart* are not ours to fill."""
    out = []
    for n in sorted(view.mine):
        idle = len(brief.idle_troops(view, n))
        heads = [c for c in view.orders.commanders if c.unit.province == n and gamedata.kind(c.unit.kind).leads and not gamedata.kind(c.unit.kind).mage
                 and c.number != spare and c.number not in apart and c.name != view.gods.get(view.orders.nation)]
        for c in sorted(heads, key=lambda c: (-len(view.orders.army(c)), -gamedata.kind(c.unit.kind).leads)):
            room = min(gamedata.kind(c.unit.kind).leads, captains.FULL_SQUAD) - len(view.orders.army(c))
            if idle > 0 and room > 0:
                out.append({"do": "gather", "who": c.number})
                idle -= room
    return out


LEAD = Part("leading", "how soldiers without a leader and leaders without soldiers find each other", scores="Recruiting",
            usual="fetch")


@LEAD.version("muster")
class Muster:
    """Whoever stands beside soldiers takes them. Leaders are hired for the soldiers who wait already."""

    def __init__(self, m: Month):
        self.m = m

    def fill(self) -> None:
        """Before anybody marches: soldiers get the leaders who are there."""
        self.m.do(*muster(self.m.view, building.mason(self.m), {*self.m.apart, *self.m.on_site}), quiet=True)

    def walk(self) -> None:
        """After the war plan: leaders without soldiers set out for some. The errands send the others home."""

    def hire(self) -> None:
        """Before any other gold is spent."""

    def waiting(self, n: int) -> int:
        """The soldiers in a fort for whom a leader may have to be hired."""
        return len(brief.idle_troops(self.m.view, n)) + len(self.m.f.provinces[n].troops)

    def squad(self, c: Commander) -> int:
        """How many soldiers a captain should have before the next one is hired."""
        return room(c)

    def pause(self, waiting: int) -> int:
        """Months that a fort offers its place to others after it has hired a leader: mages want it too."""
        return 1 if waiting < 16 else 0


@LEAD.version("fetch")
class Fetch(Muster):
    """Leaders walk to soldiers next door, are hired outside the forts and along with the recruits, and the mason helps out."""

    def fill(self) -> None:
        super().fill()                                  # nobody else took them: then the fort waits a month, not the soldiers
        m, mason = self.m, building.mason(self.m)
        crowd = lambda c: len(brief.idle_troops(m.view, c.unit.province)) >= CROWD                   # noqa: E731
        if any(c.number == mason and crowd(c) for c in m.f.commanders):
            m.do(*[a for a in muster(m.view, 0, {*m.apart, *m.on_site}) if a["who"] == mason], quiet=True)

    def walk(self) -> None:
        trips, self.m.coming = fetch(self.m.view, self.m.moved, building.mason(self.m), self.squad)
        self.m.moved |= {a["who"] for a in trips if self.m.do(a, quiet=True)}

    def hire(self) -> None:
        self.m.do(*hires(self.m.view, self.m.coming))

    def waiting(self, n: int) -> int:
        """Those about to be recruited count as well, about as many as last month."""
        here, queue = len(brief.idle_troops(self.m.view, n)), len(self.m.f.provinces[n].troops)
        soon = self.m.memory.get("queued", {}).get(str(n), [0, 0, 0])[2] if self.m.view.reports[n].fort else 0
        return max(0, here - self.m.coming[n]) + queue + soon

    def pause(self, waiting: int) -> int:
        return 0


@LEAD.version("bands")
class Bands(Fetch):
    """Like "fetch", but soldiers who are worth several parties are shared out among the captains at hand, and hired for accordingly.
    The war plan sends them together where it takes all of them."""

    def fill(self) -> None:
        super().fill()
        m, mason = self.m, building.mason(self.m)
        for n in sorted(m.view.mine):
            heads = [c for c in m.f.commanders if c.unit.province == n and gamedata.kind(c.unit.kind).leads >= captains.CAPTAIN
                     and not gamedata.kind(c.unit.kind).mage and c.name != m.view.gods.get(m.f.nation)
                     and c.number not in {mason, *m.apart, *m.moved}]
            m.do(*share([(c, m.f.army(c)) for c in heads], m.dials.band), quiet=True)

    def squad(self, c: Commander) -> int:
        men = self.m.f.army(c) or brief.idle_troops(self.m.view, c.unit.province)
        each = sum(gamedata.gold(u.kind) for u in men) / len(men) if men else 11
        return max(FEW, min(room(c), round(self.m.dials.band / max(each, 1))))


def share(armies: list[tuple[Commander, list]], band: float) -> list[dict]:
    """Orders that deal the soldiers of these captains out evenly, type by type, if they make more parties than there are now."""
    plain = [(c, men) for c, men in armies if not any(gamedata.kind(u.kind).undead or gamedata.kind(u.kind).magical for u in men)]
    leads = {c.number: gamedata.kind(c.unit.kind).leads for c, _ in plain}
    men = Counter(u.kind for _, army in plain for u in army)
    now, want = sum(bool(army) for _, army in plain), int(sum(gamedata.gold(k) * n for k, n in men.items()) / band)
    heads = [c.number for c, _ in sorted(plain, key=lambda x: (not x[1], -leads[x[0].number], x[0].number))][:max(want, 1)]
    if len(heads) <= now or sum(leads[n] for n in heads) < men.total():
        return []
    lots = {n: Counter() for n in heads}
    for kind in sorted(men.elements(), key=lambda k: (-gamedata.gold(k), k)):
        who = min((n for n in heads if lots[n].total() < leads[n]), key=lambda n: (lots[n][kind], lots[n].total()))
        lots[who][kind] += 1
    return [*({"do": "dismiss", "who": c.number} for c, army in plain if army),
            *({"do": "gather", "who": n, "troops": {str(k): many for k, many in lot.items()}} for n, lot in lots.items() if lot)]


def room(c: Commander) -> int:
    return min(gamedata.kind(c.unit.kind).leads, captains.FULL_SQUAD)


def crowds(view) -> dict[int, int]:
    """Soldiers without a leader: {land: how many}."""
    return {n: many for n in sorted(view.mine) if (many := len(brief.idle_troops(view, n))) >= FEW}


def free(view, moved: set[int], mason: int = 0) -> list[Commander]:
    """Captains on our land with neither soldiers nor orders. One of them stays at home for the recruits."""
    f = view.orders
    out = [c for c in f.commanders if c.number not in moved and c.number != mason and c.order == codes.DEFEND and not f.army(c)
           and c.unit.province in view.mine and not gamedata.kind(c.unit.kind).mage and gamedata.kind(c.unit.kind).leads >= captains.CAPTAIN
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
    pick = captains.leader(view, n)
    return pick if pick and pick[1] <= f.gold else None


def fetch(view, moved: set[int], mason: int = 0, size: Callable[[Commander], int] = room) -> tuple[list[dict], Counter]:
    """Orders for the captains who go, and room for how many soldiers arrives where next month."""
    orders, coming = [], Counter()
    for c, n, months in pairs(view, free(view, moved, mason), crowds(view), lambda n: bool(affordable(view, n))):
        orders.append({"do": "move", "who": c.number, "to": view.paths(n)[c.unit.province][1]})
        coming[n] += size(c) if months == 1 else 0
    return orders, coming


def hires(view, coming: Counter) -> list[dict]:
    """A captain wherever soldiers wait outside the forts and nobody is about to come. In a fort, `recruiting.recruit` sees to it."""
    out, purse = [], view.orders.gold
    for n, many in crowds(view).items():
        if not view.reports[n].fort and many - coming[n] >= FEW and (pick := affordable(view, n)) and pick[1] <= purse:
            purse -= pick[1]
            out.append({"do": "hire", "at": n, "commanders": {str(pick[0]): 1}})
    return out
