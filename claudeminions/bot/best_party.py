"""Which soldiers to buy: the party that does best against the garrisons ahead, within gold, resources and recruitment points.

Numbers and unit types in, unit types out: it knows no view and gives no orders. The word is the fight model's (quick_battle.py), corrected
where fights that the game itself worked out showed it to be wrong; see FEW.

What such fights say of the choices, with two months' means against garrisons not used for tuning: for eight nations, about 35 fights
each, they won 7 points more often than what the bot had bought in recorded games, and as often as what buying.greedy buys with the same
means. Ahead of the levy for nations 52 and 64, behind for 69 and 71, each by about two standard errors. For five nations that had no part in setting FEW, about 14
fights each, there was no difference to be seen either.
"""
from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache

from ..battles import matchups, quick_battle, unit_roles
from ..dominions import game_tables

CHIEF = 34              # the plain commander, where nobody else is offered
FEW = 400               # hit points, by body(), below which a party counts for less than the model says. Parties of 180 to 200 won
                        # 63 to 74% of real fights where the model said 75 to 78%. Fitted to nations 56, 64 and 69; it does not help 69
SHOOTERS = 0.5          # no more than this share shoots, as in buying.greedy
STEP = 1.1              # monthly() rounds means down to steps of a tenth, so that one answer serves for several months
Men = dict[int, int]


@dataclass
class Means:
    """What a province can spend on soldiers in one month. All three run out separately, and gold is shared by the whole realm."""
    arms: float                 # resources
    points: float               # recruitment points
    holy: int                   # holy points, for sacred soldiers


def used(men: Men, prices: dict[int, int], gold: float, have: Means) -> dict[str, float]:
    """The share of each limit that a purchase uses up."""
    kinds = [(game_tables.kind(k), n) for k, n in men.items()]
    return {"gold": sum(prices[k.number] * n for k, n in kinds) / max(1, gold),
            "resources": sum(k.arms * n for k, n in kinds) / max(1, have.arms),
            "points": sum(k.points * n for k, n in kinds) / max(1, have.points),
            "holy": sum(k.holy * n for k, n in kinds) / max(1, have.holy)}


# what to buy

def single_use(kind: int) -> bool:
    """Gladiators go home after one battle, won or lost. In recorded games 34 were hired, 34 were there the month after, and none after that."""
    return "singlebattle" in game_tables.kind(kind).abilities


def body(men: Men) -> int:
    """Hit points of all of them, none counted for more than 40: a giant is still only one man to surround. Mounts count only if
    they trample. Horses did not help a small party in the staged fights, elephants, mammoths and chariots did. So does the crew
    behind the rider: they fight on when he is dead."""
    kinds = [(game_tables.kind(k), n) for k, n in men.items()]
    return sum((min(k.health, 40) + (min(k.rides.health, 40) if k.rides and k.rides.tramples else 0)
                + sum(min(c.health, 40) for c in k.crew)) * n for k, n in kinds)


def worth(men: Men, chief: int, foes: list[quick_battle.Force]) -> float:
    """How a party fares against each of these garrisons: chance to win, less half of the share of it that is lost."""
    men = {k: n for k, n in men.items() if n > 0}
    if not men or not foes:
        return 0.0
    ours = quick_battle.drawn(men, {chief: 1})
    out = [quick_battle.outlook(ours, foe) for foe in foes]
    gold = {k: game_tables.gold(k) * n for k, n in men.items()}
    gone = sum(x for k, x in gold.items() if single_use(k)) / max(1, sum(gold.values()))
    bulk = min(1.0, body(men) / FEW)
    win, lost = sum(o.win for o in out) / len(out) * bulk, sum(o.lost for o in out) / len(out)
    return win - 0.5 * (lost + (1 - lost) * gone)


def fits(men: Men, prices: dict[int, int], gold: float, have: Means) -> bool:
    share, limit = used(men, prices, gold, have), {k: game_tables.kind(k).value(game_tables.LIMIT) for k in men}
    shoot = sum(n for k, n in men.items() if matchups.shoots(k) and unit_roles.role(k) == "shoot")
    return max(share.values()) <= 1 and shoot <= SHOOTERS * sum(men.values()) + 0.5 and all(not 0 < limit[k] < n for k, n in men.items())


def filled(men: Men, kind: int, prices: dict[int, int], gold: float, have: Means) -> Men:
    """As many more of this kind as the limits allow."""
    k, men = game_tables.kind(kind), dict(men)
    kinds = [(game_tables.kind(x), n) for x, n in men.items()]
    room = [(gold - sum(prices[x.number] * n for x, n in kinds), prices[kind]), (have.arms - sum(x.arms * n for x, n in kinds), k.arms),
            (have.points - sum(x.points * n for x, n in kinds), k.points), (have.holy - sum(x.holy * n for x, n in kinds), k.holy)]
    more = min([int(left // each) for left, each in room if each] or [0])
    if limit := k.value(game_tables.LIMIT):
        more = min(more, limit - men.get(kind, 0)) if limit > 0 else more
    if more > 0:
        men[kind] = men.get(kind, 0) + more
    return men


def party(prices: dict[int, int], gold: float, have: Means, chief: int, foes: list[quick_battle.Force], tries: int = 40,
          judge: Callable[[Men], float] | None = None) -> Men:
    """The purchase that does best against these garrisons, all limits kept.

    buying.greedy adds soldiers one by one by what each is worth alone. This one fights with whole parties: every kind alone,
    the best few in pairs, and then swaps, for at most *tries* parties. *gold* and *have* may be those of several months.
    *judge* says what a party is worth, always more than 0, where `worth` against *foes* is not the question.
    A dozen garrisons and 40 parties take 0.15 seconds and are nearly as good as 16 and 150 (0.669 against 0.680 on others).
    """
    seen: dict[tuple, float] = {}
    judge = judge or (lambda men: worth(men, chief, foes))

    def look(men: Men) -> float:
        key = tuple(sorted((k, n) for k, n in men.items() if n))
        if key not in seen:
            if len(seen) >= tries or not key or not fits(dict(key), prices, gold, have):
                return -1.0
            seen[key] = judge(dict(key))
        return seen[key]

    kinds = [k for k in prices if game_tables.kind(k).map_move and "poisoncloud" not in game_tables.kind(k).abilities]
    alone = {k: judge(m) if (m := filled({}, k, prices, gold, have)) else -1.0 for k in kinds}
    for k in kinds:
        look(filled({}, k, prices, gold, have))
    top = sorted((k for k in kinds if alone[k] > 0), key=lambda k: -alone[k])[:7]
    for a in top:
        for b in top:
            for share in (0.3, 0.65) if a != b else ():
                whole = filled({}, a, prices, gold, have).get(a, 0)
                look(filled(filled({a: int(whole * share)}, b, prices, gold, have), a, prices, gold, have))
    while seen:
        best = max(seen, key=lambda x: seen[x])
        for a, n in best:                                       # a quarter of one kind, or all of it, for another
            for b in top:
                for part in (max(1, n // 4), n) if a != b else ():
                    look(filled(filled(dict(best) | {a: n - part}, b, prices, gold, have), a, prices, gold, have))
        if len(seen) >= tries or max(seen, key=lambda x: seen[x]) == best:
            break
    return dict(max(seen, key=lambda x: seen[x])) if seen else {}


def _rounded(x: float) -> float:
    return STEP ** math.floor(math.log(x) / math.log(STEP) + 1e-9) if x >= 1 else 0.0


@lru_cache(512)
def _kept(prices: tuple[tuple[int, int], ...], gold: float, have: tuple[float, float, int], chief: int, foes: tuple[tuple[quick_battle.Group, ...], ...]) -> tuple[tuple[int, int], ...]:
    return tuple(party(dict(prices), gold, Means(*have), chief, list(foes)).items())


def monthly(prices: dict[int, int], gold: float, have: Means, chief: int, foes: list[quick_battle.Force]) -> Men:
    """party() for use every month: the answer is kept for the same offers, garrisons and nearly the same means. What rounding
    the means down left over goes to the kinds already chosen, the most expensive share first."""
    low = _rounded(have.arms), _rounded(have.points), int(_rounded(have.holy))
    men = dict(_kept(tuple(sorted(prices.items())), _rounded(gold), low, chief, tuple(tuple(f) for f in foes)))
    for k in sorted(men, key=lambda k: -men[k] * prices[k]):
        more = filled(men, k, prices, gold, have)
        men = more if fits(more, prices, gold, have) else men
    return men
