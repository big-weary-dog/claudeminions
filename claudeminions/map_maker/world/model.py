"""The world model: what a map *is*, independent of Dominions' file format.

Generators write it, evaluators and painters read it, and only
``claudeminions.dominions`` knows how it turns into game files.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Iterator

import numpy as np

from .config import MapConfig
from .geometry import Partition


class Terrain(str, Enum):
    PLAINS = "plains"
    FARM = "farm"
    FOREST = "forest"
    HIGHLAND = "highland"
    MOUNTAIN = "mountain"
    SWAMP = "swamp"
    WASTE = "waste"
    SEA = "sea"
    DEEP = "deep"
    KELP = "kelp"
    GORGE = "gorge"            # underwater highland
    CAVE = "cave"
    CAVE_FOREST = "cave_forest"
    CAVE_HIGHLAND = "cave_highland"
    CAVE_SWAMP = "cave_swamp"  # drip cave
    CAVE_WASTE = "cave_waste"
    CAVE_WALL = "cave_wall"    # solid rock, not enterable

    @property
    def is_water(self) -> bool:
        return self in WATER

    @property
    def is_cave(self) -> bool:
        return self.value.startswith("cave")


WATER = frozenset({Terrain.SEA, Terrain.DEEP, Terrain.KELP, Terrain.GORGE})
LAND = (Terrain.PLAINS, Terrain.FARM, Terrain.FOREST, Terrain.HIGHLAND, Terrain.MOUNTAIN, Terrain.SWAMP, Terrain.WASTE)
CAVES = (Terrain.CAVE, Terrain.CAVE_FOREST, Terrain.CAVE_HIGHLAND, Terrain.CAVE_SWAMP, Terrain.CAVE_WASTE)


class Border(str, Enum):
    OPEN = "open"
    RIVER = "river"            # crossable when frozen, by flyers, or amphibians
    BRIDGE = "bridge"          # river with a crossing
    PASS = "pass"              # mountain pass, closed in winter
    WALL = "wall"              # impassable
    ROAD = "road"


@dataclass
class Squad:
    leader: int                    # game id of the commander
    leader_kind: str
    name: str
    units: list[tuple[int, str, int]]          # (game id, kind, how many)
    power: float = 0.0             # our estimate, in ordinary heavy infantrymen


@dataclass
class Province:
    index: int                     # 0-based within its plane
    x: float                       # world coordinates of the site
    y: float
    terrain: Terrain = Terrain.PLAINS
    size: int = 0                  # -1 small, 0 normal, 1 large
    fresh_water: bool = False      # river or lake shore
    warmer: bool = False
    colder: bool = False
    many_sites: bool = False
    throne: bool = False
    start: int | None = None       # player number if this is a capital
    no_start: bool = False
    name: str = ""
    region: int = -1               # player whose sphere this is in
    tags: set[str] = field(default_factory=set)
    wealth: float = 1.0            # multiplies the people who live here; written to the map only when it is not 1
    garrison: list["Squad"] = field(default_factory=list)          # set guardians, in place of the game's own independents
    sites: list[tuple[int, str, str]] = field(default_factory=list)  # magic sites known from the start: (game id, name, what it gives)

    @property
    def is_water(self) -> bool:
        return self.terrain in WATER

    @property
    def passable(self) -> bool:
        return self.terrain is not Terrain.CAVE_WALL


@dataclass
class Plane:
    name: str
    partition: Partition
    provinces: list[Province]
    borders: dict[tuple[int, int], Border]     # key (low, high) for every touching pair
    fields: dict[str, Any] = field(default_factory=dict)   # core.field.Field by name
    is_cave: bool = False
    realm: dict | None = None                  # what a plane beyond the everyday world was composed of, see map_maker/generate/realms.py

    def neighbours(self, i: int, *, include_walls: bool = False) -> list[int]:
        return [j for j, b in self.adjacency()[i] if include_walls or b is not Border.WALL]

    def adjacency(self) -> list[list[tuple[int, Border]]]:
        adj: list[list[tuple[int, Border]]] = [[] for _ in self.provinces]
        for (a, b), kind in self.borders.items():
            adj[a].append((b, kind))
            adj[b].append((a, kind))
        return adj

    def border(self, a: int, b: int) -> Border | None:
        return self.borders.get((min(a, b), max(a, b)))


@dataclass(frozen=True)
class Gate:
    """A two-way magical or tunnel link, usually between planes."""
    plane_a: int
    prov_a: int
    plane_b: int
    prov_b: int


@dataclass
class World:
    config: MapConfig
    name: str
    planes: list[Plane]
    gates: list[Gate] = field(default_factory=list)
    description: str = ""
    notes: list[str] = field(default_factory=list)   # things the map maker had to fix or give up on
    scores: Any = None                               # evaluate.Report once scored
    theme: Any = None                                # the Theme actually used (blended ones differ per seed)
    seed: int = 0                                    # the exact seed that rebuilds this world with candidates=1

    def provinces(self) -> Iterator[tuple[int, Province]]:
        for pi, plane in enumerate(self.planes):
            for p in plane.provinces:
                yield pi, p

    def starts(self) -> list[tuple[int, int]]:
        """(plane, province) of each capital, ordered by player."""
        found = {p.start: (pi, p.index) for pi, p in self.provinces() if p.start is not None}
        return [found[k] for k in sorted(found)]

    def thrones(self) -> list[tuple[int, int]]:
        return [(pi, p.index) for pi, p in self.provinces() if p.throne]


@dataclass
class Theme:
    """Pure data: terrain mix, climate, palette hints and naming flavour."""
    name: str
    label: str
    help: str
    terrain: dict[str, float]                 # land terrain -> target share
    water_terrain: dict[str, float] = field(default_factory=lambda: {"sea": 0.55, "deep": 0.2, "kelp": 0.15, "gorge": 0.1})
    cave_terrain: dict[str, float] = field(default_factory=lambda: {
        "cave": 0.4, "cave_forest": 0.2, "cave_highland": 0.15, "cave_swamp": 0.15, "cave_waste": 0.1})
    temperature: float = 0.0                  # -1 frozen .. +1 scorching
    moisture: float = 0.0                     # -1 desert .. +1 sodden
    clustering: float = 1.0                   # how strongly like terrain clumps
    many_sites: float = 0.08
    large: float = 0.15
    small: float = 0.15
    palette: dict[str, Any] = field(default_factory=dict)
    names: str = "classic"                    # name bank
    landform_hint: str | None = None

    @classmethod
    def from_dict(cls, d: dict) -> "Theme":
        t = cls(**d)
        for label, mix, allowed in (("terrain", t.terrain, LAND), ("water_terrain", t.water_terrain, WATER),
                                    ("cave_terrain", t.cave_terrain, CAVES)):
            bad = [k for k in mix if Terrain(k) not in allowed]
            if bad:
                raise ValueError(f"theme {t.name}: {label} cannot contain {bad}")
            if sum(mix.values()) <= 0 or min(mix.values()) < 0:
                raise ValueError(f"theme {t.name}: {label} needs positive weights")
        return t
