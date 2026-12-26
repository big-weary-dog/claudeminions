"""Whom to hire, where and when. Rules from a study of recorded games; **no bot uses them yet**.

Small pure functions: numbers and unit types in, a decision out, no view and no orders. What each rests on is said beside it:

* TABLES: the game's own unit tables and the rules in steward.means.
* RECORDS: 180 games of one nation each, twelve months long, played by the bot (before warm lands could hire).
* MODEL: the fight model in clash.py. Of two armies it picks the better one 65% of the time, and it has been held against
  fights that the game itself worked out for Caelum, Pangaea and a few common troops only. Try such a rule in real games first.
"""
from __future__ import annotations

import math
from functools import lru_cache
from typing import NamedTuple

from . import clash, gamedata, lineup, matchup
from .orders import FORT_GOLD
from .steward import Means

SLOT = 100              # gold: what the one commander a month of a fort is worth to a mage or a captain. A guess, not measured
FEW = 140               # hit points in a party below which it lost nearly every real fight (24 of 24 for two to four sacred soldiers)
GROWTH = 1.16           # RECORDS: lands grow by 16% a month from month 6 to 12, so a soldier a month late is worth that much less
LOCAL = 0.4             # MODEL: what 100 gold of local troops add to a party, next to 100 gold of the capital's best (median of 18 nations)
SHOOTERS = 0.5          # no more than this share shoots, as in steward.levy
STEP = 1.1              # monthly() rounds means down to steps of a tenth, so that one answer serves for several months
Men = dict[int, int]


class Offer(NamedTuple):
    kind: int
    price: int
    land: int = 0
    fort: bool = True       # hired in a fort, where the place is wanted by mages too


# what binds

def used(men: Men, prices: dict[int, int], gold: float, have: Means) -> dict[str, float]:
    """The share of each limit that a purchase uses up. TABLES."""
    kinds = [(gamedata.kind(k), n) for k, n in men.items()]
    return {"gold": sum(prices[k.number] * n for k, n in kinds) / max(1, gold),
            "resources": sum(k.arms * n for k, n in kinds) / max(1, have.arms),
            "points": sum(k.points * n for k, n in kinds) / max(1, have.points),
            "holy": sum(k.sacred * n for k, n in kinds) / max(1, have.holy)}


def binds(men: Men, prices: dict[int, int], gold: float, have: Means, full: float = 0.9) -> list[str]:
    """The limits that stop it from being larger, tightest first. Sacred soldiers never stop the others. TABLES."""
    share = used(men, prices, gold, have)
    return sorted((k for k, x in share.items() if x >= full and k != "holy"), key=lambda k: -share[k])


# what to buy

def single_use(kind: int) -> bool:
    """Gladiators go home after one battle, won or lost. TABLES; RECORDS agree: 34 hired, 34 there the month after, none after that."""
    return "singlebattle" in gamedata.kind(kind).abilities


def worth(men: Men, chief: int, foes: list[clash.Force]) -> float:
    """How a party fares against each of these garrisons: chance to win, less half of the share of it that is lost. MODEL."""
    men = {k: n for k, n in men.items() if n > 0}
    if not men or not foes:
        return 0.0
    ours = clash.drawn(men, {chief: 1})
    out = [clash.outlook(ours, foe) for foe in foes]
    gold = {k: gamedata.gold(k) * n for k, n in men.items()}
    gone = sum(x for k, x in gold.items() if single_use(k)) / max(1, sum(gold.values()))
    bulk = min(1.0, sum(min(gamedata.kind(k).health, 40) * n for k, n in men.items()) / FEW)
    win, lost = sum(o.win for o in out) / len(out) * bulk, sum(o.lost for o in out) / len(out)
    return win - 0.5 * (lost + (1 - lost) * gone)


def _fits(men: Men, prices: dict[int, int], gold: float, have: Means) -> bool:
    share, limit = used(men, prices, gold, have), {k: gamedata.kind(k).value(gamedata.LIMIT) for k in men}
    shoot = sum(n for k, n in men.items() if matchup.shoots(k) and lineup.role(k) == "shoot")
    return max(share.values()) <= 1 and shoot <= SHOOTERS * sum(men.values()) + 0.5 and all(not 0 < limit[k] < n for k, n in men.items())


def _filled(men: Men, kind: int, prices: dict[int, int], gold: float, have: Means) -> Men:
    """As many more of this kind as the limits allow."""
    k, men = gamedata.kind(kind), dict(men)
    kinds = [(gamedata.kind(x), n) for x, n in men.items()]
    room = [(gold - sum(prices[x.number] * n for x, n in kinds), prices[kind]), (have.arms - sum(x.arms * n for x, n in kinds), k.arms),
            (have.points - sum(x.points * n for x, n in kinds), k.points), (have.holy - sum(x.sacred * n for x, n in kinds), int(k.sacred))]
    more = min([int(left // each) for left, each in room if each] or [0])
    if limit := k.value(gamedata.LIMIT):
        more = min(more, limit - men.get(kind, 0)) if limit > 0 else more
    if more > 0:
        men[kind] = men.get(kind, 0) + more
    return men


def party(prices: dict[int, int], gold: float, have: Means, chief: int, foes: list[clash.Force], start: Men | None = None, tries: int = 40) -> Men:
    """The purchase that does best against these garrisons, all limits kept. MODEL.

    steward.levy adds soldiers one by one by what each is worth alone. This one fights with whole parties: every kind alone,
    the best few in pairs, and then swaps, for at most *tries* parties. *start* is a first guess, such as what levy says; the result is never worse than it by
    the model. *gold* and *have* may be those of two months: one month's levy seldom makes a party.
    A dozen garrisons and 40 parties take 0.15 seconds and are nearly as good as 16 and 150 (0.669 against 0.680 on others).
    """
    seen: dict[tuple, float] = {}

    def look(men: Men) -> float:
        key = tuple(sorted((k, n) for k, n in men.items() if n))
        if key not in seen:
            if len(seen) >= tries or not key or not _fits(dict(key), prices, gold, have):
                return -1.0
            seen[key] = worth(dict(key), chief, foes)
        return seen[key]

    if start:
        look(start)
    kinds = [k for k in prices if gamedata.kind(k).map_move and "poisoncloud" not in gamedata.kind(k).abilities]
    alone = {k: worth(m, chief, foes) if (m := _filled({}, k, prices, gold, have)) else -1.0 for k in kinds}
    for k in kinds:
        look(_filled({}, k, prices, gold, have))
    top = sorted((k for k in kinds if alone[k] > 0), key=lambda k: -alone[k])[:7]
    for a in top:
        for b in top:
            for share in (0.3, 0.65) if a != b else ():
                whole = _filled({}, a, prices, gold, have).get(a, 0)
                look(_filled(_filled({a: int(whole * share)}, b, prices, gold, have), a, prices, gold, have))
    while seen:
        best = max(seen, key=lambda x: seen[x])
        for a, n in best:                                       # a quarter of one kind, or all of it, for another
            for b in top:
                for part in (max(1, n // 4), n) if a != b else ():
                    look(_filled(_filled(dict(best) | {a: n - part}, b, prices, gold, have), a, prices, gold, have))
        if len(seen) >= tries or max(seen, key=lambda x: seen[x]) == best:
            break
    return dict(max(seen, key=lambda x: seen[x])) if seen else {}


def _rounded(x: float) -> float:
    return STEP ** math.floor(math.log(x) / math.log(STEP) + 1e-9) if x >= 1 else 0.0


@lru_cache(512)
def _kept(prices: tuple[tuple[int, int], ...], gold: float, have: tuple[float, float, int], chief: int, foes: tuple[tuple[clash.Group, ...], ...]) -> tuple[tuple[int, int], ...]:
    return tuple(party(dict(prices), gold, Means(*have), chief, list(foes)).items())


def monthly(prices: dict[int, int], gold: float, have: Means, chief: int, foes: list[clash.Force]) -> Men:
    """party() for use every month: the answer is kept for the same offers, garrisons and nearly the same means. What rounding
    the means down left over goes to the kinds already chosen, the most expensive share first."""
    low = _rounded(have.arms), _rounded(have.points), int(_rounded(have.holy))
    men = dict(_kept(tuple(sorted(prices.items())), _rounded(gold), low, chief, tuple(tuple(f) for f in foes)))
    for k in sorted(men, key=lambda k: -men[k] * prices[k]):
        more = _filled(men, k, prices, gold, have)
        men = more if _fits(more, prices, gold, have) else men
    return men


# who leads, who carries, who looks

def captain(offers: list[Offer], men: int) -> Offer | None:
    """The cheapest way to lead this many soldiers: gold and the fort's place, for each soldier who gets a leader. TABLES, but for SLOT."""
    can = [x for x in offers if gamedata.kind(x.kind).leads >= 40]
    cost = lambda x: x.price + SLOT * x.fort                                                        # noqa: E731
    return min(can, key=lambda x: (cost(x) * math.ceil(max(1, men) / gamedata.kind(x.kind).leads), -gamedata.kind(x.kind).map_move), default=None)


def eyes(offers: list[Offer]) -> Offer | None:
    """The cheapest scout. One from a land without a fort takes nobody's place. TABLES, but for SLOT."""
    can = [x for x in offers if gamedata.kind(x.kind).stealthy]
    return min(can, key=lambda x: x.price + SLOT * x.fort, default=None)


def ferries(men: float, months: int, leads: int = 50) -> int:
    """How many commanders keep going between the fort and the front, which is this many months away, when it raises so many
    soldiers a month: each is gone for the way out and the way back. None where the front is next door. Plain arithmetic."""
    return 0 if months < 2 else math.ceil(men * 2 * months / leads)


# where the gold goes

def local(months: float, idle: float, price: float, lead: float = 0, worth: float = LOCAL) -> bool:
    """Is a levy in a land without a fort better than the fort's own troops, who need so many months to get there?

    *idle* is the gold that the forts cannot use this month: for that much there is nothing better, if it pays for the leader too.
    Otherwise local troops, worth less for their gold (MODEL), have to make up for it by being there earlier (RECORDS).
    """
    if idle >= price + lead:
        return True
    return worth * GROWTH ** months * price / max(1.0, price + lead) > 1


def fort_price(nation: int) -> int:
    """A new fort. TABLES: 1,000 gold, and half as much again for early Pangaea and middle Asphodel, the only two with value 352.
    RECORDS: 53 forts of ten other nations at 1,000 never upset the game's cheat check, and both of Asphodel's did, by exactly 500."""
    return FORT_GOLD * (100 + sum(v for k, v in gamedata.nation(nation).values if k == 352)) // 100


def fort_month(month: int, gold: float, income: float, army: float, cost: float = 1000, soonest: int = 3) -> int:
    """The month in which the gold for a second fort is there if the capital first buys all the soldiers its resources allow, for *army* gold a month.

    A nation that runs out of resources before gold loses nothing by it, so it should build as soon as this says. 99: never,
    because the army takes all of it, and the fort has to be weighed against soldiers.
    """
    spare = income - army
    if gold >= cost:
        return max(month, soonest)
    return max(soonest, month + math.ceil((cost - gold) / spare)) if spare > 0 else 99


def next_use(waiting: int, room: int, bound: list[str], gold: float, saving: float, fort: float = 1000, levy: float = 85, lead: float = 55) -> str:
    """What to do with gold that the forts' queues did not take. RECORDS for the order, not tried in games.

    First a leader for those who stand idle: he turns gold already spent into an army. Then the fort, if resources are what is
    short: it is the only thing that lifts that limit for good. Then local levies with a leader of their own. Then keep it."""
    if waiting >= 10 and room < waiting and gold >= lead:
        return "leader"
    if "resources" in bound and "gold" not in bound and gold >= fort:
        return "fort"
    if gold - saving >= levy + lead:
        return "local levy"
    return "keep"
