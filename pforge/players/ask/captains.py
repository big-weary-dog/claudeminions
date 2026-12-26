"""Who leads whom."""
from __future__ import annotations

from .. import brief, gamedata
from ..orders import Commander
from . import strength

FULL_SQUAD = 80
CAPTAIN = 40                # who leads this many is a captain


def armies(view, least: int = 5) -> list[list[Commander]]:
    """Commanders with troops, together with the others in the same province. Strongest first."""
    groups: dict[int, list[Commander]] = {}
    for c in view.orders.commanders:
        if view.orders.army(c) and c.unit.province > 0:
            groups.setdefault(c.unit.province, []).append(c)
    out = [g for g in groups.values() if sum(len(view.orders.army(c)) for c in g) >= least]
    return sorted(out, key=lambda g: -strength.army(view, g))


def scouting(kind: gamedata.Kind) -> bool:
    """Whether somebody is there to look around. Many captains can hide as well: whoever leads a company belongs to the soldiers."""
    return kind.stealthy and not kind.mage and not kind.assassin and kind.leads < CAPTAIN


def leader(view, province: int) -> tuple[int, int] | None:
    can = [(k, price) for k, price in brief.hiring(view, province)["commanders"].items() if gamedata.kind(k).leads >= CAPTAIN]
    return min(can, key=lambda x: (x[1] / min(gamedata.kind(x[0]).leads, FULL_SQUAD), x[1]), default=None)
