"""Which mages to hire, and what they can do."""
from __future__ import annotations

from collections import Counter

from .. import brief, gamedata
from ..gamedata import PATHS


def research(kind: gamedata.Kind) -> float:
    """What one of them adds to research a month, roughly: something for being a mage and more for each level."""
    if not kind.mage:
        return 0
    chances = sum(chance / 100 for path, chance in kind.magic if path >= 10)
    return max(0, 5 + 2 * (sum(n for p, n in kind.levels.items() if p != "holy") + chances) + kind.value(gamedata.RESEARCH_BONUS))


def mage(view, province: int, purse: int, wanted: dict[str, int] | None = None) -> tuple[int, int] | None:
    """The best mage to hire here. A commander's place is scarce, so with a full purse the strong ones are worth their price."""
    can = [(gamedata.kind(k), price) for k, price in brief.hiring(view, province)["commanders"].items() if price <= purse]
    dear = 0.045 if purse < 500 else 0.025 if purse < 1000 else 0.012

    def value(x):
        k, price = x
        paths = sum(1.5 for p, n in (wanted or {}).items() if k.levels.get(p, 0) >= n)
        return (research(k) + paths) / (1.6 if k.slow else 1) - dear * price
    best = max((x for x in can if x[0].mage), key=value, default=None)
    return (best[0].number, best[1]) if best else None


def likely(kind: gamedata.Kind) -> dict[str, int]:
    """Its levels, with one more in each path that a certain extra level could fall on."""
    out = Counter(kind.levels)
    for mask, chance in kind.magic:
        if mask >= 10 and chance >= 100:
            for i, p in enumerate(PATHS[:9]):
                if mask >> 7 + i & 1:
                    out[p] = kind.levels.get(p, 0) + 1
    return out


def reach(view) -> dict[str, int]:
    """The highest level in each path among our mages and those we could hire now."""
    best: Counter = Counter()
    for c in view.orders.commanders:
        for p, n in view.orders.levels(c).items():
            best[p] = max(best[p], n)
    for n in view.mine:
        if view.reports[n].lab:
            for k in brief.hiring(view, n)["commanders"]:
                for p, level in likely(gamedata.kind(k)).items():
                    best[p] = max(best[p], level)
    return dict(best)
