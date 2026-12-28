"""What a mage brings, in research and paths."""
from __future__ import annotations

from collections import Counter

from ...dominions import game_tables
from ...dominions.game_tables import PATHS
from . import recruitable_units, situation


def research(kind: game_tables.Kind) -> float:
    """What one of them adds to research a month, roughly: something for being a mage and more for each level."""
    if not kind.mage:
        return 0
    chances = sum(chance / 100 for path, chance in kind.magic if path >= 10)
    return max(0, 5 + 2 * (sum(n for p, n in kind.levels.items() if p != "holy") + chances) + kind.value(game_tables.RESEARCH_BONUS))


def likely(kind: game_tables.Kind) -> dict[str, int]:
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
    for c in situation.present(view):
        for p, n in view.orders.levels(c).items():
            best[p] = max(best[p], n)
    for n in view.mine:
        if view.reports[n].lab:
            for k in recruitable_units.hiring(view, n)["commanders"]:
                for p, level in likely(game_tables.kind(k)).items():
                    best[p] = max(best[p], level)
    return dict(best)
