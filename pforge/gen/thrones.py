"""Throne placement: contested, evenly reachable, never handed to anyone."""
from __future__ import annotations

import math

import numpy as np

from ..core.graph import INF, bfs, dijkstra
from ..core.model import Gate, Plane, Terrain as T
from ..core.registry import stages
from .context import CROSSABLE, Context
from .nature import orbit, plain_adjacency

SHORE_COST = 2.6
FAR = 30.0


def march_distances(planes: list[Plane], gates: list[Gate], sources: list[tuple[int, int]]) -> list[list[list[float]]]:
    """result[source][plane][province]: steps from a capital, through gates and round
    barriers, with a crossing of the shoreline counted as 2.6 steps."""
    base = np.concatenate([[0], np.cumsum([len(p.provinces) for p in planes])]).tolist()
    prov = [p for plane in planes for p in plane.provinces]
    adj: list[list[int]] = [[] for _ in prov]
    for pi, plane in enumerate(planes):
        for (a, b), kind in plane.borders.items():
            if kind in CROSSABLE:
                adj[base[pi] + a].append(base[pi] + b)
                adj[base[pi] + b].append(base[pi] + a)
    for g in gates:
        a, b = base[g.plane_a] + g.prov_a, base[g.plane_b] + g.prov_b
        adj[a].append(b)
        adj[b].append(a)
    out = []
    for pi, i in sources:
        wet = planes[pi].provinces[i].is_water

        def cost(_, j):
            if not prov[j].passable:
                return INF
            return 1.0 if prov[j].is_water == wet else SHORE_COST

        d = dijkstra(adj, [base[pi] + i], cost)[0]
        out.append([d[base[k]:base[k + 1]] for k in range(len(planes))])
    return out


@stages.register("thrones", order=75, help="Place thrones where rivals can reach them equally.")
def thrones(ctx: Context) -> None:
    plane, cfg = ctx.surface, ctx.config
    prov, n = plane.provinces, len(plane.provinces)
    caps = sorted((p.start, pi, p.index) for pi, pl in enumerate(ctx.planes) for p in pl.provinces if p.start is not None)
    if not caps:
        return
    count = cfg.thrones or cfg.players
    adj = plain_adjacency(plane)
    hops = bfs(adj, [p.index for p in prov if p.start is not None])
    D = np.array([d[0] for d in march_distances(ctx.planes, ctx.gates, [(pi, i) for _, pi, i in caps])])
    D = np.where(np.isfinite(D), D, FAR)
    land = [p.index for p in prov if hops[p.index] >= 2 and not p.is_water]
    sea = [p.index for p in prov if hops[p.index] >= 2 and p.is_water]
    # Underwater thrones only when at least two nations live there to fight over them.
    n_sea = min(len(ctx.water_caps) // 2, len(sea), count)
    unit = 2 if ctx.twin else 1
    if ctx.twin and count % 2:
        ctx.note("Twin symmetry uses an even number of thrones.")
        count += 1
    n_sea -= n_sea % unit
    reps = n // unit
    pools = [([i for i in land if i < reps], (count - n_sea) // unit), ([i for i in sea if i < reps], n_sea // unit)]
    short = sum(max(0, k - len(pool)) for pool, k in pools)
    if short:
        ctx.note(f"Room for only {count - short * unit} of {count} thrones away from capitals.")
    rng = ctx.rng("thrones")
    picks: list[tuple[int, int]] = []      # (pool, province)
    for pi, (pool, k) in enumerate(pools):
        if pool:
            picks += [(pi, int(i)) for i in rng.permutation(pool)[: min(k, len(pool))]]
    if not picks:
        return
    flat = np.array([bfs(adj, [i]) for i in range(n)])
    flat = np.where(np.isfinite(flat), flat, FAR)
    np.fill_diagonal(flat, 99.0)
    crowd = np.clip(3 - flat, 0, None)
    unary = np.array([0.3 * (p.terrain in (T.SWAMP, T.WASTE)) + 0.8 * (len(plane.neighbours(p.index)) < 3) for p in prov])
    if len(caps) > 1:
        srt = np.sort(D, axis=0)
        unary += 0.7 * np.clip(srt[1] - srt[0], 0, 3)
    pull = np.exp(-D / 2.2)

    def energy(idx: list[int]) -> float:
        full = [j for i in idx for j in orbit(ctx, i, n)]
        near = D[:, full].min(1)
        access = pull[:, full].sum(1)
        m = access.mean()
        return float(4.0 * near.std() + 0.5 * np.abs(near - 2.6).mean() + 5.0 * access.std() / max(m, 1e-6)
                     + 1.8 * crowd[np.ix_(full, full)].sum() / len(full) + unary[full].mean())

    cur = [i for _, i in picks]
    e = energy(cur)
    best, best_e = list(cur), e
    steps = min(260 * len(cur), 3600)
    r_slot, r_new, r_luck = rng.integers(0, len(cur), steps), rng.random(steps), rng.random(steps)
    for s in range(steps):
        k = int(r_slot[s])
        pool = pools[picks[k][0]][0]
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
        for j in orbit(ctx, i, n):
            prov[j].throne = True
