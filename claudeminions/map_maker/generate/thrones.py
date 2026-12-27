"""Throne placement: contested, evenly reachable, never handed to anyone."""
from __future__ import annotations

import math

import numpy as np

from ..world.graph import bfs
from ..world.model import Gate, Plane, Terrain as T
from ..world.registry import stages
from .context import CROSSABLE, Context
from .even_starts import Reach

FAR = 30.0


class Atlas:
    """All planes as one graph, provinces numbered straight through."""

    def __init__(self, planes: list[Plane], gates: list[Gate]):
        self.planes = planes
        self.base = np.concatenate([[0], np.cumsum([len(p.provinces) for p in planes])]).tolist()
        self.prov = [p for plane in planes for p in plane.provinces]
        self.plane_of = [pi for pi, plane in enumerate(planes) for _ in plane.provinces]
        self.touch: list[list[int]] = [[] for _ in self.prov]
        self.march: list[list[int]] = [[] for _ in self.prov]
        self.gates: set[int] = set()
        for pi, plane in enumerate(planes):
            for (a, b), kind in plane.borders.items():
                self._join(self.touch, self.base[pi] + a, self.base[pi] + b)
                if kind in CROSSABLE:
                    self._join(self.march, self.base[pi] + a, self.base[pi] + b)
        for g in gates:
            ends = self.base[g.plane_a] + g.prov_a, self.base[g.plane_b] + g.prov_b
            self._join(self.march, *ends)
            self._join(self.touch, *ends)
            self.gates.update(ends)

    @staticmethod
    def _join(adj, a, b) -> None:
        adj[a].append(b)
        adj[b].append(a)

    def orbit(self, i: int, twin: bool) -> tuple[int, ...]:
        if not twin:
            return (i,)
        b, n = self.base[self.plane_of[i]], len(self.planes[self.plane_of[i]].provinces)
        return (i, b + (i - b + n // 2) % n)


@stages.register("thrones", order=75, help="Place thrones where rivals can reach them equally.")
def thrones(ctx: Context) -> None:
    cfg = ctx.config
    at = Atlas(ctx.planes, ctx.gates)
    n = len(at.prov)
    caps = [i for _, i in sorted((p.start, i) for i, p in enumerate(at.prov) if p.start is not None)]
    if not caps:
        return
    unit = 2 if ctx.twin else 1
    count = cfg.thrones or cfg.players
    if count % unit:
        ctx.note("Twin symmetry uses an even number of thrones.")
        count += 1
    hops = bfs([[j for j in at.touch[i] if j not in at.gates or i not in at.gates] for i in range(n)], caps)
    D = np.minimum(Reach(ctx.planes, ctx.gates).distances(), FAR)       # rows in player order, like caps
    # Thrones never sit on a gate, a capital or its ring.
    ok = [i for i, p in enumerate(at.prov) if hops[i] >= 2 and p.passable and i not in at.gates
          and (not ctx.twin or i < at.orbit(i, True)[1])]
    kinds = {"sea": [i for i in ok if at.prov[i].is_water],
             "cave": [i for i in ok if at.planes[at.plane_of[i]].is_cave]}
    kinds["land"] = [i for i in ok if i not in set(kinds["sea"]) | set(kinds["cave"])]
    # Sea and cave realms get thrones in proportion to the nations that live there.
    share = {"sea": len(ctx.data["slots"]["water"]), "cave": len(ctx.data["slots"]["cave"])}
    if len(caps) == 2:
        share = {k: 0 if v < 2 else v for k, v in share.items()}      # a duel's lone sea throne is a gift
    take = {k: min(round(v * count / cfg.players), count) for k, v in share.items()}
    take = {k: min(v // unit, len(kinds[k])) for k, v in take.items()}
    take["land"] = max(0, count // unit - sum(take.values()))
    if take["land"] > len(kinds["land"]):        # hardly any dry ground: use the sea bed
        spill = take["land"] - len(kinds["land"])
        take["land"] = len(kinds["land"])
        take["sea"] = min(len(kinds["sea"]), take["sea"] + spill)
    short = count - unit * sum(take.values())
    if short > 0:
        ctx.note(f"Room for only {count - short} of {count} thrones away from capitals.")
    rng = ctx.rng("thrones")
    picks = [(k, int(i)) for k in ("land", "sea", "cave") for i in rng.permutation(kinds[k])[: take[k]]]
    if not picks:
        return
    flat = np.array([bfs(at.touch, [i]) for i in range(n)])
    flat = np.where(np.isfinite(flat), flat, FAR)
    np.fill_diagonal(flat, 99.0)
    crowd = np.clip(3 - flat, 0, None)
    unary = np.array([0.3 * (p.terrain in (T.SWAMP, T.WASTE)) + 0.8 * (len(at.march[i]) < 3) for i, p in enumerate(at.prov)])
    if len(caps) > 1:
        srt = np.sort(D, axis=0)
        unary += 0.7 * np.clip(srt[1] - srt[0], 0, 3)
    pull = np.exp(-D / 3.0)
    setting = [p.terrain for p in at.prov]

    def energy(idx: list[int]) -> float:
        full = [j for i in idx for j in at.orbit(i, ctx.twin)]
        near = D[:, full].min(1)
        access = pull[:, full].sum(1)
        m = max(float(access.mean()), 1e-6)
        return float(3.0 * near.std() + 0.5 * np.abs(near - 3.0).mean() + 5.0 * access.std() / m + 1.5 * (1 - access.min() / m)
                     + 1.8 * crowd[np.ix_(full, full)].sum() / len(full) + unary[full].mean()
                     + 0.6 * (1 - len({setting[j] for j in idx}) / min(len(idx), 7)))     # seats worth telling apart

    cur = [i for _, i in picks]
    e = energy(cur)
    best, best_e = list(cur), e
    steps = min(260 * len(cur), 3600)
    r_slot, r_new, r_luck = rng.integers(0, len(cur), steps), rng.random(steps), rng.random(steps)
    for s in range(steps):
        k = int(r_slot[s])
        pool = kinds[picks[k][0]]
        new = pool[int(r_new[s] * len(pool))]
        if new in cur:
            continue
        old, cur[k] = cur[k], new
        e2 = energy(cur)
        if e2 <= e or r_luck[s] < math.exp((e - e2) / (0.8 * (0.01 / 0.8) ** (s / steps))):
            e = e2
            if e < best_e:
                best, best_e = list(cur), e
        else:
            cur[k] = old
    for i in best:
        for j in at.orbit(i, ctx.twin):
            at.prov[j].throne = True
