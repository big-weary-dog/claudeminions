"""One way to do a month's recruiting: what may be bought and what is needed go in, purchases with their purposes come out.

recruit() is the only entry. It reads no view and gives no orders: decisions/buy_for_all_lands.py does both for it.
The soldiers come from best_party.py, or from any other function of that form. What forts cost and when to build one is in fort_types.py.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Callable, NamedTuple

from ..battles import quick_battle
from ..dominions import game_tables
from . import best_party
from .best_party import Means

SLOT = 100              # gold: what the place one commander takes in a fort is worth to a mage. A guess, not measured
LEADS = 40              # who leads fewer than this is no captain
MONTHS = 2              # a party is planned for the means of so many months: those of one seldom make an army
LEVY = 85               # gold: a smaller levy in a land without a fort is not worth sending for
SCOUT, LEADER, FERRY, ARMY, LOCAL = "scout", "leader", "ferry", "army", "local"

Choice = Callable[[dict[int, int], float, Means, int, list[quick_battle.Force]], best_party.Men]


@dataclass(frozen=True)
class Shop:
    """A land that hires this month."""
    land: int
    troops: dict[int, int]          # type -> gold
    leaders: dict[int, int]         # type -> gold, scouts among them. One a month, with a fort or without, beside the troops
    means: Means                    # for one month
    fort: bool = True


@dataclass(frozen=True)
class Need:
    """What the realm wants, and what it may cost."""
    gold: float                     # to be spent this month, not counting what is being saved for
    foes: list[quick_battle.Force]         # the garrisons that the army will meet; a dozen are enough
    waiting: int = 0                # soldiers without a leader
    room: int = 0                   # soldiers whom the leaders at hand could still take
    scouts: int = 0                 # how many more are wanted
    months: int = 1                 # from the fort to the front
    ferries: int = 0                # commanders who already go to and fro


class Buy(NamedTuple):
    land: int
    kind: int
    count: int
    why: str


class Offer(NamedTuple):
    land: int
    kind: int
    price: int
    fort: bool = True


# who leads, who carries, who looks

def _cost(x: Offer) -> int:
    return x.price + SLOT * x.fort


def captain(offers: list[Offer], men: int) -> Offer | None:
    """The cheapest way to lead this many soldiers: gold and the fort's place, for each soldier who gets a leader."""
    can = [x for x in offers if game_tables.kind(x.kind).leads >= LEADS]
    return min(can, key=lambda x: _cost(x) * math.ceil(max(1, men) / game_tables.kind(x.kind).leads), default=None)


def scout(offers: list[Offer]) -> Offer | None:
    """The cheapest who can sneak and is no captain. One from a land without a fort takes no mage's place."""
    return min((x for x in offers if game_tables.kind(x.kind).stealthy and game_tables.kind(x.kind).leads < LEADS), key=_cost, default=None)


def ferries(men: float, months: int, leads: int = 50) -> int:
    """How many commanders keep going between the fort and the front when it raises so many soldiers a month: each is gone for
    the way out and the way back. None where the front is next door."""
    return 0 if months < 2 else math.ceil(men * 2 * months / leads)


# which soldiers

def month_of(plan: best_party.Men, prices: dict[int, int], gold: float, have: Means) -> best_party.Men:
    """What to buy now of a party planned for several months: an even part of each kind, then more of it while the means last."""
    out: best_party.Men = {}
    for part in (MONTHS, 1):
        for k in sorted(plan, key=lambda k: -plan[k] * prices[k]):
            more = best_party.filled(out, k, prices, gold, have).get(k, 0)
            if n := min(more, math.ceil(plan[k] / part)):
                out[k] = max(n, out.get(k, 0))
    return out


def soldiers(shop: Shop, gold: float, chief: int, foes: list[quick_battle.Force], choose: Choice) -> best_party.Men:
    have = Means(shop.means.arms * MONTHS, shop.means.points * MONTHS, shop.means.holy * MONTHS)
    return month_of(choose(shop.troops, gold * MONTHS, have, chief, foes), shop.troops, gold, shop.means)


# the whole month

def recruit(shops: list[Shop], need: Need, choose: Choice = best_party.monthly) -> list[Buy]:
    """A month's purchases, the most urgent first: leaders for those who stand idle, scouts, the forts' soldiers with leaders and ferries
    for them, and with gold that the forts cannot use, soldiers from other lands that offer a leader too."""
    out: list[Buy] = []
    gold, busy, iron = need.gold, set(), {}         # iron: what the leader hired in a land takes of its resources

    def offers() -> list[Offer]:
        return [Offer(s.land, k, p, s.fort) for s in shops if s.land not in busy for k, p in s.leaders.items() if p <= gold]

    def hire(find, why: str) -> Offer | None:
        nonlocal gold
        got = find(offers())
        if got:
            busy.add(got.land)
            iron[got.land] = game_tables.kind(got.kind).arms
            out.append(Buy(got.land, got.kind, 1, why))
            gold -= got.price
        return got

    def enlist(shop: Shop, purse: float, chief: int, why: str) -> int:
        nonlocal gold
        shop = replace(shop, means=replace(shop.means, arms=shop.means.arms - iron.get(shop.land, 0)))
        men = soldiers(shop, purse, chief, need.foes, choose)
        out.extend(Buy(shop.land, k, n, why) for k, n in men.items())
        gold -= sum(shop.troops[k] * n for k, n in men.items())
        return sum(men.values())

    def lead(idle: int, why: str) -> int:
        """Leaders for so many. Those left without one."""
        while idle > 0 and (got := hire(lambda x: captain(x, idle), why)):
            idle -= game_tables.kind(got.kind).leads
        return idle

    idle = lead(need.waiting - need.room, LEADER)
    for _ in range(need.scouts):
        hire(scout, SCOUT)
    raised = 0
    for shop in sorted((s for s in shops if s.fort), key=lambda s: -s.means.arms):
        head = captain(offers(), 1)
        if head and head.land == shop.land:
            iron[shop.land] = game_tables.kind(head.kind).arms
        raised += enlist(shop, max(0, gold - (head.price if head else 0)), best_party.CHIEF, ARMY)     # somebody has to lead them
    lead(idle + raised, LEADER)
    for _ in range(ferries(raised, need.months) - need.ferries):
        hire(lambda x: captain(x, raised), FERRY)
    for shop in (s for s in shops if not s.fort and s.land not in busy):
        own = captain([Offer(shop.land, k, p, False) for k, p in shop.leaders.items()], 1)
        if own:
            iron[shop.land] = game_tables.kind(own.kind).arms
        if own and gold >= own.price + LEVY and enlist(shop, gold - own.price, own.kind, LOCAL):
            gold -= own.price
            out.append(Buy(shop.land, own.kind, 1, LOCAL))
    return out
