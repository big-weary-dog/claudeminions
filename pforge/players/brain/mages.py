"""Which priest and which mage a fort or laboratory should get."""
from __future__ import annotations

from .. import brief, gamedata
from ..ask import captains, scholars
from ..ask.means import income
from . import building
from .month import Month


def mage(view, province: int, purse: int, wanted: dict[str, int] | None = None) -> tuple[int, int] | None:
    """The best mage to hire here. A commander's place is scarce, so with a full purse the strong ones are worth their price."""
    can = [(gamedata.kind(k), price) for k, price in brief.hiring(view, province)["commanders"].items() if price <= purse]
    dear = 0.045 if purse < 500 else 0.025 if purse < 1000 else 0.012

    def value(x):
        k, price = x
        paths = sum(1.5 for p, n in (wanted or {}).items() if k.levels.get(p, 0) >= n)
        return (scholars.research(k) + paths) / (1.6 if k.slow else 1) - dear * price
    best = max((x for x in can if x[0].mage), key=value, default=None)
    return (best[0].number, best[1]) if best else None


def specialists(m: Month, n: int, can: dict[int, int]) -> list[tuple[int, int] | None]:
    """The priest and the mage we would like to have from here, whoever is needed more first."""
    f, v, t, wants = m.f, m.view, m.temper, []
    forts = len(building.forts(v))
    if v.reports[n].fort and captains.ours(v, lambda k: k.priest and not k.mage) < t.priests * min(1.0, 0.3 + f.turn / 12) and m.chance(0.4):
        wants.append(captains.cheapest(can, lambda k: k.priest and not k.mage))
    # for the second fort a mage can wait a month, but not for the ones after it: mages are what forts are for
    near = forts < 2 and m.saving and f.gold < m.saving <= f.gold + 0.9 * income(v)
    if not near and f.turn >= m.dials.mage_month and captains.ours(v, lambda k: k.mage) < 3 + t.mages * f.turn / 6 + 2 * forts:
        goal = m.memory.get("goal") or [""]
        needs = next((s.needs for s in gamedata.spells() if s.name == goal[0]), {})
        wants.append(mage(v, n, f.gold, needs))
    return wants
