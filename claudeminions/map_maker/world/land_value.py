"""What land is worth. Relative multipliers, plains = 1.

Population and resources are measured: they come from 3,286 provinces the real
game generated (Dominions 6.40, see docs/dominions/game-files.md). Movement costs and
magic-site bonuses are still taken from the community wiki.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from .model import Province, Terrain as T

#               gold  resources  movement  magic-site bonus
VALUES: dict[T, tuple[float, float, float, float]] = {
    T.PLAINS: (1.00, 1.00, 3, 0.00),
    T.FARM: (1.40, 0.52, 3, -0.20),
    T.FOREST: (0.81, 1.62, 5, 0.10),
    T.HIGHLAND: (0.78, 1.44, 6, 0.05),
    T.MOUNTAIN: (0.70, 1.86, 6, 0.10),
    T.SWAMP: (0.61, 0.99, 7, 0.15),
    T.WASTE: (0.41, 1.01, 5, 0.20),
    T.SEA: (0.71, 0.97, 5, 0.00),
    T.DEEP: (0.52, 1.22, 5, 0.10),
    T.KELP: (1.07, 0.99, 5, 0.10),
    T.GORGE: (0.70, 1.43, 5, 0.15),
    T.CAVE: (0.60, 0.98, 4, 0.15),
    T.CAVE_FOREST: (1.24, 1.01, 6, 0.10),
    T.CAVE_HIGHLAND: (0.39, 1.96, 6, 0.15),
    T.CAVE_SWAMP: (0.79, 1.56, 7, 0.15),
    T.CAVE_WASTE: (0.60, 0.98, 6, 0.20),
    T.CAVE_WALL: (0.0, 0.0, 99, 0.0),
}
SIZE = {-1: 0.5, 0: 1.0, 1: 1.5}


def _peaks(p: Province) -> tuple[float, float]:
    """Mountains along a border thin the population and enrich the rock."""
    return (0.90, 1.29) if "mountainous" in p.tags and p.terrain is not T.MOUNTAIN else (1.0, 1.0)


def gold(p: Province) -> float:
    return VALUES[p.terrain][0] * SIZE[p.size] * (1.25 if p.fresh_water else 1.0) * _peaks(p)[0] * p.wealth


def resources(p: Province) -> float:
    return VALUES[p.terrain][1] * SIZE[p.size] * _peaks(p)[1]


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
