"""Who leads whom, and who can be hired for which job."""
from __future__ import annotations

from typing import Callable

from .. import codes, gamedata
from ..orders import Commander
from . import hiring, situation, strength

FULL_SQUAD = 80
CAPTAIN = 40                # who leads this many is a captain


def armies(view, least: int = 5) -> list[list[Commander]]:
    """Commanders with troops, together with the others in the same province. Strongest first."""
    groups: dict[int, list[Commander]] = {}
    for c in view.orders.commanders:
        if view.orders.army(c) and c.unit.province > 0:
            groups.setdefault(c.unit.province, []).append(c)
    out = [g for g in groups.values() if sum(len(situation.led(view, c)) for c in g) >= least]
    return sorted(out, key=lambda g: -strength.army(view, g))


def scouting(kind: gamedata.Kind) -> bool:
    """Whether somebody is there to look around. Many captains can hide as well: whoever leads a company belongs to the soldiers."""
    return kind.stealthy and not kind.mage and not kind.assassin and kind.leads < CAPTAIN


def leader(view, province: int) -> tuple[int, int] | None:
    can = [(k, price) for k, price in hiring.hiring(view, province)["commanders"].items() if gamedata.kind(k).leads >= CAPTAIN]
    return min(can, key=lambda x: (x[1] / min(gamedata.kind(x[0]).leads, FULL_SQUAD), x[1]), default=None)


def ours(view, test: Callable[[gamedata.Kind], bool]) -> int:
    """How many of our commanders are like that."""
    return sum(bool(test(gamedata.kind(c.unit.kind))) for c in view.orders.commanders)


def spies(view) -> int:
    """How many of ours look around: scouts, and assassins."""
    return sum(scouting(k) or k.assassin for c in view.orders.commanders for k in [gamedata.kind(c.unit.kind)])


def staying(view, province: int, on_site: set[int]) -> list[Commander]:
    """Captains who will still be in this land when the soldiers we hire there turn up. Those *on_site* are busy building."""
    return [c for c in view.orders.commanders if c.unit.province == province and gamedata.kind(c.unit.kind).leads >= CAPTAIN
            and c.order != codes.MOVE and c.number not in on_site]


def cheapest(can: dict[int, int], test: Callable[[gamedata.Kind], bool]) -> tuple[int, int] | None:
    """The cheapest of those for hire, {type: gold}, who passes: (type, gold)."""
    return min(((k, price) for k, price in can.items() if test(gamedata.kind(k))), key=lambda x: x[1], default=None)


def builder(can: dict[int, int]) -> tuple[int, int] | None:
    """The cheapest who can put up a building and is wasted on nothing better."""
    return cheapest(can, lambda k: not k.stealthy and not k.mage)


def scout(view, province: int, plain: bool = False) -> tuple[int, int] | None:
    """The cheapest who can hide. *plain* asks for real scouts, who lead nobody and cast nothing."""
    can = [(k, price) for k, price in hiring.hiring(view, province)["commanders"].items()
           if gamedata.kind(k).stealthy and gamedata.kind(k).leads < CAPTAIN
           and not (plain and (gamedata.kind(k).leads or gamedata.kind(k).mage or gamedata.kind(k).assassin))]
    return min(can, key=lambda x: x[1], default=None)
