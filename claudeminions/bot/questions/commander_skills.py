"""Who leads whom, and who can be hired for which job."""
from __future__ import annotations

import math
from functools import lru_cache
from typing import Callable

from ...battles import quick_battle
from ...battles.battle_forecast import TAUGHT
from ...dominions import game_tables, order_codes
from ...dominions.order_file import Commander
from . import attack_odds, recruitable_units, situation, travel, unit_strength
from .scouting import makeups

FULL_SQUAD = 80
CAPTAIN = 40                # who leads this many is a captain
WON = 500                   # gold that a won attack counts for when captains are compared. The war plan values a land at more than twice that
PLACE = 0.4                 # gold for each man that a captain can lead. It costs 1.2 to hire, but parties have 20 men and most places stay empty


def armies(view, least: int = 5) -> list[list[Commander]]:
    """Commanders with troops, together with the others in the same province. Strongest first."""
    groups: dict[int, list[Commander]] = {}
    for c in view.orders.commanders:
        if view.orders.army(c) and c.unit.province > 0:
            groups.setdefault(c.unit.province, []).append(c)
    out = [g for g in groups.values() if sum(len(situation.led(view, c)) for c in g) >= least]
    return sorted(out, key=lambda g: -unit_strength.army(view, g))


def scouting(kind: game_tables.Kind) -> bool:
    """Whether somebody is there to look around. Many captains can hide as well: whoever leads a company belongs to the soldiers."""
    return kind.stealthy and not kind.mage and not kind.assassin and kind.leads < CAPTAIN


@lru_cache(10_000)
def wins(captain: int, men: tuple[tuple[int, float], ...]) -> float:
    """The chance that soldiers, as ((type, how many), ...), take a land nobody has scouted under this captain. It is the forecast
    that chooses the attacks: he may fall, by his health, armour and courage, and then they run, and who leads more gives them heart."""
    army = quick_battle.drawn(dict(men), {captain: 1})
    return attack_odds.chance(army, makeups(()), sum(n for _, n in men) + 1, TAUGHT).win


def brings_home(kind: game_tables.Kind) -> float:
    """The chance that a party wins with this captain, all else equal. If he dies they run, and armour is what keeps him alive, though more than
    20 did no better. Who can lead 100 gives them heart. From 4,519 staged fights with 26 captains: docs/bot/findings.md.
    Only for hiring, everything else asks `wins`. Hiring by `wins` waits on the branch fix/hire-captain-by-forecast: the forecast has captains
    fall half as often as they do, so it would hire cheap ones that lost far more of the staged fights."""
    return 1 / (1 + math.exp(0.27 - 0.044 * min(kind.arms, 20) - 0.0126 * min(kind.leads, 100)))


def leader(view, province: int, purse: float | None = None) -> tuple[int, int] | None:
    """The captain to hire here, as (type, gold): who wins most for his price, among those who do not hold up the soldiers that wait here.
    Of those who cost no more than the *purse*, all our gold unless told otherwise, if there are any. A mage only if there is nobody else."""
    can = {k: price for k, price in recruitable_units.hiring(view, province)["commanders"].items() if game_tables.kind(k).leads >= CAPTAIN}
    can = {k: price for k, price in can.items() if not game_tables.kind(k).mage} or can
    purse = view.orders.gold if purse is None else purse
    can = {k: price for k, price in can.items() if price <= purse} or can
    men = {u.kind for u in situation.idle_troops(view, province)} | {k for k, _ in view.orders.provinces[province].troops}
    quick = {k: price for k, price in can.items() if travel.keeps_up(k, men)}
    return max((quick or can).items(), key=lambda x: (WON * brings_home(k := game_tables.kind(x[0])) + PLACE * min(k.leads, FULL_SQUAD) - x[1], -x[0]), default=None)


def ours(view, test: Callable[[game_tables.Kind], bool]) -> int:
    """How many of our commanders are like that, with those who wait to be raised. A god counts from the month he is awake."""
    f = view.orders
    return sum(bool(test(game_tables.kind(k))) for k in (*(c.unit.kind for c in situation.present(view)), *(k for p in f.provinces.values() for k, _ in p.commanders)))


def spies(view) -> int:
    """How many of ours look around: scouts, and assassins."""
    return ours(view, lambda k: scouting(k) or k.assassin)


def staying(view, province: int, on_site: set[int]) -> list[Commander]:
    """Captains who will still be in this land when the soldiers we hire there turn up. Those *on_site* are busy building."""
    return [c for c in view.orders.commanders if c.unit.province == province and game_tables.kind(c.unit.kind).leads >= CAPTAIN
            and c.order != order_codes.MOVE and c.number not in on_site]


def cheapest(can: dict[int, int], test: Callable[[game_tables.Kind], bool]) -> tuple[int, int] | None:
    """The cheapest of those for hire, {type: gold}, who passes: (type, gold)."""
    return min(((k, price) for k, price in can.items() if test(game_tables.kind(k))), key=lambda x: x[1], default=None)


def builder(can: dict[int, int]) -> tuple[int, int] | None:
    """The cheapest who can put up a building and is wasted on nothing better."""
    return cheapest(can, lambda k: not k.stealthy and not k.mage)


def scout(view, province: int, plain: bool = False) -> tuple[int, int] | None:
    """The cheapest who can hide. *plain* asks for real scouts, who lead nobody and cast nothing."""
    can = [(k, price) for k, price in recruitable_units.hiring(view, province)["commanders"].items()
           if game_tables.kind(k).stealthy and game_tables.kind(k).leads < CAPTAIN
           and not (plain and (game_tables.kind(k).leads or game_tables.kind(k).mage or game_tables.kind(k).assassin))]
    return min(can, key=lambda x: x[1], default=None)
