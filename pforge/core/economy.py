"""What land is worth. Relative multipliers, plains = 1.

Mostly Dominions 5 wiki figures nudged toward Dominions 6's published labels
(see docs/RESEARCH.md). They are estimates, kept in one place so they can be
corrected once measured in the real game.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from .model import Province, Terrain as T

#               gold  resources  movement  magic-site bonus
VALUES: dict[T, tuple[float, float, float, float]] = {
    T.PLAINS: (1.00, 1.00, 3, 0.00),
    T.FARM: (1.50, 0.50, 3, -0.20),
    T.FOREST: (0.75, 1.75, 5, 0.10),
    T.HIGHLAND: (0.60, 1.50, 6, 0.05),
    T.MOUNTAIN: (0.50, 2.00, 6, 0.10),
    T.SWAMP: (0.30, 1.00, 7, 0.15),
    T.WASTE: (0.25, 1.00, 5, 0.20),
    T.SEA: (0.85, 0.90, 5, 0.00),
    T.DEEP: (0.50, 1.40, 5, 0.10),
    T.KELP: (1.25, 1.00, 5, 0.10),
    T.GORGE: (0.60, 1.50, 5, 0.15),
    T.CAVE: (0.40, 2.00, 4, 0.15),
    T.CAVE_FOREST: (0.80, 2.00, 6, 0.10),
    T.CAVE_HIGHLAND: (0.40, 2.20, 6, 0.15),
    T.CAVE_SWAMP: (0.40, 2.20, 7, 0.15),
    T.CAVE_WASTE: (0.25, 2.40, 6, 0.20),
    T.CAVE_WALL: (0.0, 0.0, 99, 0.0),
}
SIZE = {-1: 0.5, 0: 1.0, 1: 1.5}


def gold(p: Province) -> float:
    return VALUES[p.terrain][0] * SIZE[p.size] * (1.15 if p.fresh_water else 1.0)


def resources(p: Province) -> float:
    return VALUES[p.terrain][1] * SIZE[p.size]


def sites(p: Province) -> float:
    return 1.0 + VALUES[p.terrain][3] + (0.5 if p.many_sites else 0.0)


def worth(p: Province) -> float:
    """Single 'how much do I want this' number used for territory comparisons."""
    return 0.55 * gold(p) + 0.25 * resources(p) + 0.20 * sites(p)


@lru_cache(maxsize=1)
def nations() -> dict[int, dict]:
    """Nation id -> {id, name, era, home, cap, ring, temp}. Empty if the data file is absent."""
    path = Path(__file__).resolve().parent.parent / "data" / "nations.json"
    if not path.exists():
        return {}
    return {int(n["id"]): n for n in json.loads(path.read_text(encoding="utf-8"))}
