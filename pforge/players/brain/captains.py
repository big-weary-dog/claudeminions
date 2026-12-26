"""Who leads whom."""
from __future__ import annotations

from .. import brief, gamedata
from ..orders import Commander
from . import building, strength
from .month import Month
from .parts import Part

FULL_SQUAD = 80
CAPTAIN = 40                # who leads this many is a captain

LEAD = Part("leading", "which commander takes the soldiers without a leader, as actions", scores="Recruiting")


def armies(view, least: int = 5) -> list[list[Commander]]:
    """Commanders with troops, together with the others in the same province. Strongest first."""
    groups: dict[int, list[Commander]] = {}
    for c in view.orders.commanders:
        if view.orders.army(c) and c.unit.province > 0:
            groups.setdefault(c.unit.province, []).append(c)
    out = [g for g in groups.values() if sum(len(view.orders.army(c)) for c in g) >= least]
    return sorted(out, key=lambda g: -strength.army(view, g))


@LEAD.version("muster")
def on_the_spot(m: Month) -> list[dict]:
    return muster(m.view, building.mason(m), {*m.apart, *m.on_site})


def muster(view, spare: int = 0, apart: set[int] = frozenset()) -> list[dict]:
    """Put idle troops under whoever can lead them, in each province, but not under mages: they have books to read.
    The god stays out of it. *spare* is a commander with other work to do, and those *apart* are not ours to fill."""
    out = []
    for n in sorted(view.mine):
        idle = len(brief.idle_troops(view, n))
        heads = [c for c in view.orders.commanders if c.unit.province == n and gamedata.kind(c.unit.kind).leads and not gamedata.kind(c.unit.kind).mage
                 and c.number != spare and c.number not in apart and c.name != view.gods.get(view.orders.nation)]
        for c in sorted(heads, key=lambda c: (-len(view.orders.army(c)), -gamedata.kind(c.unit.kind).leads)):
            room = min(gamedata.kind(c.unit.kind).leads, FULL_SQUAD) - len(view.orders.army(c))
            if idle > 0 and room > 0:
                out.append({"do": "gather", "who": c.number})
                idle -= room
    return out


def scouting(kind: gamedata.Kind) -> bool:
    """Whether somebody is there to look around. Many captains can hide as well: whoever leads a company belongs to the soldiers."""
    return kind.stealthy and not kind.mage and not kind.assassin and kind.leads < CAPTAIN


def leader(view, province: int) -> tuple[int, int] | None:
    can = [(k, price) for k, price in brief.hiring(view, province)["commanders"].items() if gamedata.kind(k).leads >= CAPTAIN]
    return min(can, key=lambda x: (x[1] / min(gamedata.kind(x[0]).leads, FULL_SQUAD), x[1]), default=None)
