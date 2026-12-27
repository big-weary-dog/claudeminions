"""Shared state handed from stage to stage while a world is being forged."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np

from ..world import registry
from ..world.config import MapConfig
from ..world.model import Border, Gate, Plane, Province, Theme, World
from ..world.noise import Field, fbm, grid_shape, pixel_coords, rng_for

# Borders an ordinary army can cross in at least some seasons.
CROSSABLE = frozenset({Border.OPEN, Border.ROAD, Border.BRIDGE, Border.PASS})


@dataclass
class Context:
    config: MapConfig
    seed: int
    theme: Theme
    aspect: float
    capitals: np.ndarray | None = None        # (surface players, 2)
    cap_players: list[int] = field(default_factory=list)   # player number of each row of capitals
    water_caps: set[int] = field(default_factory=set)      # rows of capitals that start underwater
    fields: dict[str, Field] = field(default_factory=dict)
    planes: list[Plane] = field(default_factory=list)
    gates: list[Gate] = field(default_factory=list)
    data: dict[str, Any] = field(default_factory=dict)     # scratch space for stages and plugins
    notes: list[str] = field(default_factory=list)
    name: str = ""
    description: str = ""

    @classmethod
    def create(cls, config: MapConfig, seed: int) -> "Context":
        theme = registry.themes.get(config.theme)
        if theme.palette.get("blend"):
            from .invented_worlds import blended
            theme = blended(seed)
        return cls(config, seed, theme, config.aspect)

    # -- helpers -------------------------------------------------------------
    @property
    def wrap_x(self) -> bool:
        return self.config.wrap in ("both", "horizontal")

    @property
    def wrap_y(self) -> bool:
        return self.config.wrap == "both"

    @property
    def twin(self) -> bool:
        return self.config.symmetry == "twin"

    @property
    def surface(self) -> Plane:
        return self.planes[0]

    @property
    def surface_players(self) -> int:
        return self.config.players - self.config.cave_players

    def rng(self, *names: object) -> np.random.Generator:
        return rng_for(self.seed, *names)

    def noise(self, name: str, freq: float, octaves: int = 5, **kw) -> Field:
        return self.symmetrise(fbm(self.rng("noise", name), self.aspect, freq, octaves, **kw))

    def symmetrise(self, f: Field) -> Field:
        if not self.twin:
            return f
        return Field((f.data + f.data[::-1, ::-1]) * 0.7071, f.aspect)

    def xy(self) -> tuple[np.ndarray, np.ndarray]:
        """Coordinate arrays matching the grid used by landform fields."""
        return pixel_coords(*grid_shape(self.aspect), self.aspect)

    def offset(self, x, y, cx: float, cy: float) -> tuple[np.ndarray, np.ndarray]:
        """Displacement from (cx, cy), the short way round on wrapped axes."""
        dx, dy = x - cx, y - cy
        if self.wrap_x:
            dx = dx - self.aspect * np.round(dx / self.aspect)
        if self.wrap_y:
            dy = dy - np.round(dy)
        return dx, dy

    def dist(self, x, y, cx: float, cy: float) -> np.ndarray:
        return np.hypot(*self.offset(x, y, cx, cy))

    def note(self, text: str) -> None:
        if text not in self.notes:
            self.notes.append(text)

    def world(self) -> World:
        # Painters want the climate the terrain grew from.
        for plane in self.planes:
            prefix = "cave_" if plane.is_cave else ""
            for key in ("elevation", "temperature", "moisture"):
                if prefix + key in self.fields:
                    plane.fields[key] = self.fields[prefix + key]
        return World(self.config, self.name, self.planes, self.gates, self.description, self.notes, seed=self.seed, theme=self.theme)


__all__ = ["Context", "CROSSABLE", "Province"]
