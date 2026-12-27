"""How should these soldiers stand against that foe, in which squads and with which orders?

    found = search({40: 20, 17: 15}, leaders=1, theirs={18: 30}, chiefs=[34])
    found.best.squads, found.best.win           # what to do, and how often it wins
    found.usual.win                             # how often the usual way does (unit_roles.py)

It tries many ways out in its head (soldier_battle.py): it starts from the usual one, changes a thing or two at random, keeps what does well,
and goes on from there. Poor ways are dropped after a few battles, good ones have to prove themselves in more. As the best of many tries
has always had some luck too, the last few and the usual way are judged afresh at the end, with other dice.
"""
from __future__ import annotations

import random
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace

from ..dominions import game_tables, order_codes
from . import matchups, soldier_battle, unit_roles
from .staged_battles import Squad

PRIZE = 400                         # gold that a victory is worth, next to the soldiers it costs
ROUNDS = 3                          # how often it starts again from the best so far
TRIED, LOOK = 36, 8                 # new ways in a round, and the battles of a first look at each
KEPT, MORE = 8, 24                  # so many of them get a longer look
FINAL, PROOF = 4, 120               # so many are judged afresh at the end
MOST = 4                            # squads that one commander can lead
HALVES = 6                          # a squad of so many can be split
AHEAD, ASIDE = (-12, -6, -3, 0, 5, 10, 14), (-12, -8, -4, 0, 4, 8, 12)
AIMS = "closest", "rearmost", "commanders", "archers", "cavalry"

Way = tuple[Squad, ...]


@dataclass(frozen=True)
class Judged:
    squads: Way
    win: float
    lost: float                     # gold
    battles: int

    @property
    def worth(self) -> float:
        return self.win * PRIZE - self.lost


@dataclass(frozen=True)
class Found:
    best: Judged
    usual: Judged
    tried: int


def usual(men: Mapping[int, int]) -> Way:
    """As the bots draw them up when they do not think about it."""
    told = ((k, n, unit_roles.ORDERS[unit_roles.role(k)]) for k, n in men.items() if n)
    return tuple(Squad(k, n, o.formation, o.x, o.y, o.order, o.target) for k, n, o in told)


def cost(way: Way) -> int:
    return sum(game_tables.gold(s.kind) * s.count for s in way)


# ways to change one thing; each gives None where it makes no sense

def _reorder(way: Way, i: int, dice: random.Random) -> Way:
    s, orders = way[i], ["attack", "hold and attack"]
    if matchups.shoots(s.kind):
        orders = ["fire", "fire", "fire and keep distance", *orders]
    if game_tables.kind(s.kind).flies:
        orders.append("fly and attack")
    return _with(way, i, replace(s, order=dice.choice(orders), target=dice.choice(AIMS)))


def _reform(way: Way, i: int, dice: random.Random) -> Way:
    return _with(way, i, replace(way[i], formation=dice.choice(list(order_codes.FORMATIONS))))


def _move(way: Way, i: int, dice: random.Random) -> Way:
    return _with(way, i, replace(way[i], x=dice.choice(AHEAD), y=dice.choice(ASIDE)))


def _split(way: Way, i: int, dice: random.Random) -> Way | None:
    s = way[i]
    if s.count < HALVES:
        return None
    n, y = round(s.count * dice.choice((0.3, 0.5))), dice.choice([y for y in ASIDE if y])
    return *_with(way, i, replace(s, count=s.count - n, y=-y)), replace(s, count=n, y=y)


def _merge(way: Way, i: int, dice: random.Random) -> Way | None:
    twins = [j for j, s in enumerate(way) if j != i and s.kind == way[i].kind]
    if not twins:
        return None
    j = dice.choice(twins)
    joined = _with(way, i, replace(way[i], count=way[i].count + way[j].count))
    return joined[:j] + joined[j + 1:]


def _leave(way: Way, i: int, dice: random.Random) -> Way | None:
    return way[:i] + way[i + 1:] if len(way) > 1 else None


def _with(way: Way, i: int, squad: Squad) -> Way:
    return way[:i] + (squad,) + way[i + 1:]


CHANGES: tuple[Callable, ...] = (_reorder, _reorder, _reform, _move, _split, _merge)


def _changed(way: Way, leaders: int, spare: bool, dice: random.Random) -> Way:
    for _ in range(dice.choice((1, 1, 2, 3))):
        new = dice.choice((*CHANGES, _leave) if spare else CHANGES)(way, dice.randrange(len(way)), dice)
        if new and len(new) <= MOST * leaders:
            way = new
    return way


def search(men: Mapping[int, int], leaders: int, theirs: Mapping[int, int], chiefs: Sequence[int], spare: bool = False, seed: int = 1,
           start: Way | None = None) -> Found:
    """The best way that it finds. With *spare* some of the men may be left at home."""
    dice, first = random.Random(seed), start or usual(men)
    seen: dict[Way, Judged] = {}

    def look(way: Way, battles: int) -> Judged:
        """Fight on until it has seen so many battles."""
        old = seen.get(way, Judged(way, 0, 0, 0))
        if (more := battles - old.battles) > 0:
            seen[way] = _pooled(old, _judge(way, leaders, theirs, chiefs, more, dice.randrange(1 << 30)))
        return seen[way]

    look(first, MORE)
    for _ in range(ROUNDS):
        parents = sorted((j for j in seen.values() if j.battles >= MORE), key=lambda j: -j.worth)[:FINAL]
        new = {_changed(dice.choice(parents).squads, leaders, spare, dice) for _ in range(TRIED)}
        for j in sorted((look(way, LOOK) for way in new), key=lambda j: -j.worth)[:KEPT]:
            look(j.squads, MORE)
    last = sorted((j for j in seen.values() if j.battles >= MORE), key=lambda j: -j.worth)[:FINAL]
    fresh = {way: _judge(way, leaders, theirs, chiefs, PROOF, dice.randrange(1 << 30)) for way in {first, *(j.squads for j in last)}}
    return Found(max(fresh.values(), key=lambda j: j.worth), fresh[first], len(seen))


def _judge(way: Way, leaders: int, theirs: Mapping[int, int], chiefs: Sequence[int], battles: int, seed: int) -> Judged:
    o = soldier_battle.judge(way, leaders, theirs, chiefs, battles, seed)
    return Judged(way, o.win, o.lost * cost(way), battles)


def _pooled(a: Judged, b: Judged) -> Judged:
    n = a.battles + b.battles
    return Judged(b.squads, (a.win * a.battles + b.win * b.battles) / n, (a.lost * a.battles + b.lost * b.battles) / n, n)
