"""Who leads whom, and who can be hired for which job."""
from __future__ import annotations

import math
from collections import Counter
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
LIKELY = 0.8                # the chance to win that captains are compared at: the bot calls it likely, see `sure` in bot_settings.py
STEEP = 2.5                 # how the odds rise with the men, as a power. Only a step on the way to the right number, which does not depend on it
STEPS = 5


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
def wins(captain: int, men: tuple[tuple[int, float], ...], heads: int = 1) -> float:
    """The chance that soldiers, as ((type, how many), ...), take a land nobody has scouted, under so many captains of a type. It is the forecast
    that chooses the attacks: he may fall, by his health, armour and courage, and then they run, and who leads more gives them heart."""
    army = quick_battle.drawn(dict(men), {captain: heads})
    return attack_odds.chance(army, makeups(()), sum(n for _, n in men) + 1, TAUGHT).win


@lru_cache(10_000)
def enough(captain: int, mix: tuple[tuple[int, float], ...]) -> float:
    """How many soldiers, in shares as *mix* says, take a usual land four times in five under captains of this type, as many as they need."""
    leads, many = game_tables.kind(captain).leads, 30.0
    for _ in range(STEPS):
        won = min(0.999, max(0.001, wins(captain, tuple((k, many * share) for k, share in mix), math.ceil(many / leads))))
        before, many = many, min(400.0, max(2.0, many * (LIKELY / (1 - LIKELY) * (1 - won) / won) ** (1 / STEEP)))
        if abs(many - before) < 0.01 * before:
            break
    return many


def leader(view, province: int, purse: float | None = None, crowd: int = 0) -> tuple[int, int] | None:
    """The captain to hire here, as (type, gold): under whom an army of the soldiers we have most of comes cheapest, among those who do not
    hold up the soldiers that wait here. Of those who cost no more than the *purse*, all our gold unless told otherwise, if there are any.
    A mage only if there is nobody else. The *crowd* is how many soldiers there will be here to lead, if that is more than are here now."""
    can = {k: price for k, price in recruitable_units.hiring(view, province)["commanders"].items() if game_tables.kind(k).leads >= CAPTAIN}
    can = {k: price for k, price in can.items() if not game_tables.kind(k).mage} or can
    purse = view.orders.gold if purse is None else purse
    can = {k: price for k, price in can.items() if price <= purse} or can
    queue, heads = [k for k, _ in view.orders.provinces[province].troops], {c.unit.number for c in view.orders.commanders}
    waiting = [u.kind for u in situation.idle_troops(view, province)] + queue
    can = {k: price for k, price in can.items() if travel.keeps_up(k, waiting)} or can
    if len(can) < 2:
        return next(iter(can.items()), None)
    soldiers = [u.kind for u in situation.counted(view.orders.units.values()) if u.owner == view.orders.nation and u.number not in heads]
    men = Counter(k for k in soldiers + queue if not (game_tables.kind(k).undead or game_tables.kind(k).magical))      # he gets more like these in time
    men = men or Counter(recruitable_units.hiring(view, province)["troops"].keys() or game_tables.nation(view.orders.nation).troops)
    many = {k: quarters for k, n in sorted(men.items()) if (quarters := round(4 * n / men.total()))} or dict.fromkeys(sorted(men), 1)
    mix = tuple((k, n / sum(many.values())) for k, n in many.items())
    each = sum(game_tables.gold(k) * share for k, share in mix)

    def army(kind: int) -> float:                                       # what it costs with its captains, who also have to lead all who wait
        need = enough(kind, mix)
        return need * each + can[kind] * math.ceil(max(need, len(waiting), crowd) / game_tables.kind(kind).leads)
    return min(can.items(), key=lambda x: (army(x[0]), x[0]))


def ours(view, test: Callable[[game_tables.Kind], bool]) -> int:
    """How many of our commanders are like that, with those who wait to be raised."""
    f = view.orders
    return sum(bool(test(game_tables.kind(k))) for k in (*(c.unit.kind for c in f.commanders), *(k for p in f.provinces.values() for k, _ in p.commanders)))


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
