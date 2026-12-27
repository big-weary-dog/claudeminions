"""The world as an army sees it: one graph over all planes with real movement costs.

Costs are in "plains steps": marching from plains to plains is 1.0. Leaving and
entering each pay half, so forest to plains is (5 + 3) / 6 = 1.33.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from functools import cached_property

import numpy as np

from ..world import land_value
from ..world.graph import INF, bfs, dijkstra
from ..world.model import Border, Province, World

PLAINS_STEP = 6.0
ROAD_DISCOUNT = 2.0          # per half step, never below 2
SHORE_FACTOR = 2.6           # land armies need amphibians to enter water, and the reverse
RIVER_WAIT = 2.0             # shut unless both sides are cold
RIVER_WAIT_COLD = 0.8
PASS_WAIT = 0.6              # shut in winter
GATE_EXTRA = 0.2
TIE = 0.35                   # arrivals this close count as contested
GATE = "gate"
HOME_KINDS = ("land", "water", "cave")


@dataclass
class Player:
    number: int
    node: int
    kind: str
    team: int
    province: Province
    plane: int


class EvalContext:
    def __init__(self, world: World):
        # Realms are too well guarded for the opening, so every ordinary metric sees the everyday planes only.
        # They come after all others, so plane numbers still hold. map_maker/judge/realms.py judges them from `full`.
        self.full, self.config = world, world.config
        if any(p.realm for p in world.planes):
            keep = [p for p in world.planes if not p.realm]
            world = replace(world, planes=keep, gates=[g for g in world.gates if max(g.plane_a, g.plane_b) < len(keep)])
        self.world = world
        self.hard: list[str] = []
        self.warnings: list[str] = []
        self.offsets, total = [], 0
        for plane in world.planes:
            self.offsets.append(total)
            total += len(plane.provinces)
        self.provs: list[Province] = [p for plane in world.planes for p in plane.provinces]
        self.plane_of = [pi for pi, plane in enumerate(world.planes) for _ in plane.provinces]
        self.n = total
        self.usable = [i for i, p in enumerate(self.provs) if p.passable]
        self.wet = [p.is_water for p in self.provs]
        self.links: list[list[tuple[int, object]]] = [[] for _ in range(total)]
        for off, plane in zip(self.offsets, world.planes):
            for (a, b), kind in plane.borders.items():
                if kind is not Border.WALL and plane.provinces[a].passable and plane.provinces[b].passable:
                    self.links[a + off].append((b + off, kind))
                    self.links[b + off].append((a + off, kind))
        for g in world.gates:
            a, b = self.offsets[g.plane_a] + g.prov_a, self.offsets[g.plane_b] + g.prov_b
            self.links[a].append((b, GATE))
            self.links[b].append((a, GATE))
        self.adj = [[j for j, _ in row] for row in self.links]
        self.worth = np.array([land_value.worth(p) if p.passable else 0.0 for p in self.provs])
        self.gold = np.array([land_value.gold(p) for p in self.provs])
        self.res = np.array([land_value.resources(p) for p in self.provs])
        half = [land_value.VALUES[p.terrain][2] for p in self.provs]
        self.step: list[dict[int, float]] = [
            {j: self._step(half, i, j, kind) for j, kind in row} for i, row in enumerate(self.links)]
        size = max(1, getattr(self.config, "team_size", 1))
        self.players = []
        for i, p in enumerate(self.provs):
            if p.start is not None:
                kind = "cave" if world.planes[self.plane_of[i]].is_cave else "water" if p.is_water else "land"
                self.players.append(Player(p.start, i, kind, p.start // size, p, self.plane_of[i]))
        self.players.sort(key=lambda q: q.number)
        self.caps = [q.node for q in self.players]
        self.thrones = [i for i, p in enumerate(self.provs) if p.throne]

    # -- movement --------------------------------------------------------------
    def _step(self, half, i, j, kind) -> float:
        a, b = half[i], half[j]
        if kind is Border.ROAD:
            a, b = max(2, a - ROAD_DISCOUNT), max(2, b - ROAD_DISCOUNT)
        c = (a + b) / PLAINS_STEP
        if kind is Border.RIVER:
            c += RIVER_WAIT_COLD if self.provs[i].colder and self.provs[j].colder else RIVER_WAIT
        elif kind is Border.PASS:
            c += PASS_WAIT
        elif kind == GATE:
            c += GATE_EXTRA
        return c

    def cost_for(self, wet_home: bool):
        wet, step = self.wet, self.step

        def cost(i: int, j: int) -> float:
            return step[i][j] * (1.0 if wet[j] == wet_home else SHORE_FACTOR)
        return cost

    def seasonal(self, closed: tuple) -> list[list[int]]:
        return [[j for j, k in row if k not in closed] for row in self.links]

    @cached_property
    def winter(self):
        return self.seasonal((Border.PASS, Border.RIVER))     # nobody should rely on ice either

    @cached_property
    def dist(self) -> np.ndarray:
        """players x provinces travel cost."""
        return np.array([dijkstra(self.adj, [q.node], self.cost_for(q.kind == "water"))[0] for q in self.players]
                        ).reshape(len(self.players), self.n)

    @cached_property
    def hops(self) -> np.ndarray:
        return np.array([bfs(self.adj, [c]) for c in self.caps]).reshape(len(self.players), self.n)

    # -- neighbourhoods ----------------------------------------------------------
    @cached_property
    def rings(self) -> list[set[int]]:
        """Same-plane usable neighbours of each capital."""
        return [{j for j, k in self.links[q.node] if k != GATE} for q in self.players]

    @cached_property
    def share(self) -> np.ndarray:
        """players x provinces: how much of each province belongs to whom. Near-ties split."""
        if not self.players:
            return np.zeros((0, self.n))
        d = self.dist
        lead = d.min(0)
        near = np.isfinite(d) & (d <= np.where(np.isfinite(lead), lead, 0) + TIE)
        s = near / np.maximum(near.sum(0), 1)
        s[:, [not p.passable for p in self.provs]] = 0
        return s

    @cached_property
    def owner(self) -> np.ndarray:
        """Index of the nearest player per province, -1 if unreachable."""
        if not self.players:
            return np.full(self.n, -1)
        o = self.dist.argmin(0)
        o[~np.isfinite(self.dist.min(0))] = -1
        o[[not p.passable for p in self.provs]] = -1
        return o

    def rivals(self, a: int, b: int) -> bool:
        return self.players[a].team != self.players[b].team

    @cached_property
    def frontiers(self) -> dict[tuple[int, int], list[tuple[int, int, object]]]:
        """Passable borders between each pair of neighbouring rival territories."""
        out: dict[tuple[int, int], list] = {}
        o = self.owner
        for i in range(self.n):
            for j, kind in self.links[i]:
                if i < j and o[i] >= 0 and o[j] >= 0 and o[i] != o[j] and self.rivals(o[i], o[j]):
                    out.setdefault((min(o[i], o[j]), max(o[i], o[j])), []).append((i, j, kind))
        return out

    @cached_property
    def expansion(self):
        from .opening_simulation import simulate
        return simulate(self)

    def label(self, k: int) -> str:
        return f"Player {self.players[k].number + 1}"

    def fail(self, text: str) -> None:
        if text not in self.hard:
            self.hard.append(text)

    def warn(self, text: str) -> None:
        if text not in self.warnings:
            self.warnings.append(text)


__all__ = ["EvalContext", "Player", "GATE", "INF", "TIE"]
