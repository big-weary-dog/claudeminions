"""The second plane: caverns and tunnels carved out of solid rock, linked by gates."""
from __future__ import annotations

from dataclasses import replace

import numpy as np

from ..world.graph import INF, bfs, components, dijkstra, walk_back
from ..world.model import Border, Gate, Terrain as T
from ..world.registry import stages
from . import capital_layouts
from .climate import assign_spheres, orbit, pair_mean, plain_adjacency, province_mean
from .context import Context
from .provinces import build_with_rings, relax, ring_sets, ring_sites
from .terrain import assign


@stages.register("underworld", order=70, help="Carve the cave plane and its entrances.")
def underworld(ctx: Context) -> None:
    cfg = ctx.config
    if not cfg.underworld:
        return
    above = ctx
    # The game shows extra planes without wraparound, so build this one with real edges.
    ctx = replace(above, config=cfg.replace(wrap="none"))
    players = ctx.data["slots"]["cave"]
    surface_n = len(ctx.surface.provinces)
    ring_n = max(4, ctx.config.cap_ring - 1) if cfg.provinces_per_player >= 10 else 4
    # With nations living below, most of it is theirs; without, it is all frontier.
    size = cfg.underworld_size * surface_n * (0.6 if players else 1.0)
    open_n = max(int(round(size)), int(0.95 * cfg.provinces_per_player * len(players)), (ring_n + 4) * len(players), 8)
    total = max(int(round(open_n / 0.58)), len(players) * (ring_n + 5) + 8)
    total += total % 2 if ctx.twin else 0
    spacing = float(np.sqrt(ctx.aspect / total))

    caps = cave_capitals(ctx, len(players), spacing)
    gap = capital_layouts.min_gap(ctx, caps) if len(caps) > 1 else 1.0
    ring = ring_sites(ctx, caps, ring_n, spacing, gap, key="cavering")
    fixed = np.concatenate([caps, ring])
    free = relax(ctx, fixed, total - len(fixed), name="cavefill", caps=caps)
    if ctx.twin:
        halves = [np.split(a, 2) for a in (caps, ring, free)]
        pts = np.concatenate([h[0] for h in halves] + [h[1] for h in halves])
        half, n = len(caps) // 2, len(pts)
        cap_index = [i if i < half else n // 2 + i - half for i in range(len(caps))]
    else:
        pts, cap_index = np.concatenate([fixed, free]), list(range(len(caps)))
    weights = np.zeros(len(pts))
    weights[cap_index] = 0.10 * spacing**2
    plane = build_with_rings(ctx, "The Underworld", pts, weights, "cave", cap_index,
                             ring_sets(ctx, len(caps), ring_n, len(pts)), warp=1.0)
    plane.is_cave = True
    for i, player in zip(cap_index, players):
        plane.provinces[i].start = player

    carve(ctx, plane, cap_index, open_n)
    for key, freq in (("elevation", 3), ("temperature", 2), ("moisture", 3)):
        f = ctx.noise("cave-" + key, freq, 3)
        ctx.fields["cave_" + key] = f
        name = "province_elevation" if key == "elevation" else key
        ctx.data["cave_" + name] = pair_mean(ctx, province_mean(plane, f))
    assign_spheres(plane)
    assign(ctx, plane, [p.index for p in plane.provinces if p.passable], ctx.theme.cave_terrain, "cave")
    above.planes.append(plane)
    dig_gates(above, plane)


def cave_capitals(ctx: Context, k: int, spacing: float) -> np.ndarray:
    if not k:
        return np.zeros((0, 2))
    pts = ctx.rng("cavecaps").uniform((0, 0), (ctx.aspect, 1), (k // 2 if ctx.twin else k, 2))
    if ctx.twin:
        pts = np.concatenate([pts, capital_layouts.mirror(ctx, pts)])
    pts = capital_layouts.settle(ctx, pts) if k > 1 else pts
    return capital_layouts.keep_inside(ctx, pts, min(1.6 * spacing, 0.3))


def carve(ctx: Context, plane, cap_index: list[int], open_n: int) -> None:
    """Open provinces along winding noise ridges, then join every cavern."""
    n, adj = len(plane.provinces), plain_adjacency(plane)
    score = pair_mean(ctx, province_mean(plane, ctx.noise("caverns", 3.2, 3, ridged=True)))
    opened = {j for c in cap_index for j in [c, *adj[c]]}
    # A capital needs somewhere to go beyond its own ring.
    for c in cap_index:
        circle = {c, *adj[c]}
        exits = {j for i in circle for j in adj[i]} - circle
        for j in sorted(exits - opened, key=lambda j: (-score[j], j))[: max(0, 3 - len(exits & opened))]:
            opened.update(orbit(ctx, j, n))
    for i in np.argsort(-score, kind="stable"):
        if len(opened) >= open_n:
            break
        opened.update(orbit(ctx, int(i), n))
    for _ in range(n):
        comps = components(adj, opened)
        if len(comps) < 2:
            break
        dist, prev = dijkstra(adj, comps[0], lambda i, j: 0.01 if j in opened else 1.0 - 0.3 * score[j])
        goal = min((i for c in comps[1:] for i in c), key=lambda i: (dist[i], i))
        if dist[goal] == INF:
            break
        for i in walk_back(prev, goal):
            opened.update(orbit(ctx, i, n))
    for p in plane.provinces:
        if p.index not in opened:
            p.terrain = T.CAVE_WALL
    for k in plane.borders:
        if k[0] not in opened or k[1] not in opened:
            plane.borders[k] = Border.WALL


def dig_gates(ctx: Context, plane) -> None:
    """One entrance two steps from every land capital, plus extra ways out for cave nations."""
    surf, here = ctx.surface, len(ctx.planes) - 1
    s_adj = [[j for j, b in row if b is not Border.WALL] for row in surf.adjacency()]
    c_adj = [[j for j, b in row if b is not Border.WALL] for row in plane.adjacency()]
    s_prov, c_prov = surf.provinces, plane.provinces
    ns, nc = len(s_prov), len(c_prov)
    hops = bfs(plain_adjacency(surf), [p.index for p in s_prov if p.start is not None])
    c_ring = {j for p in c_prov if p.start is not None for j in [p.index, *c_adj[p.index]]}
    used_s: set[int] = set()
    used_c: set[int] = set()

    def dig(s: int, c: int) -> None:
        for a, b in dict.fromkeys(zip(orbit(ctx, s, ns), orbit(ctx, c, nc))):
            ctx.gates.append(Gate(0, a, here, b))
            used_s.add(a)
            used_c.add(b)

    def gap(s: int, c: int) -> float:
        p, q = s_prov[s], c_prov[c]
        return float(surf.partition.distance((p.x, p.y), (q.x, q.y)))

    def nearest_cave(s: int) -> int | None:
        opts = [q.index for q in c_prov if q.passable and q.index not in c_ring | used_c]
        return min(opts, key=lambda c: (gap(s, c), c)) if opts else None

    def nearest_surface(c: int) -> int | None:
        opts = [p.index for p in s_prov if not p.is_water and p.index not in used_s and hops[p.index] >= 2]
        return min(opts, key=lambda s: (gap(s, c), s)) if opts else None

    for cap in sorted((p for p in s_prov if p.start is not None and not p.is_water), key=lambda p: p.index):
        if ctx.twin and cap.index >= ns // 2:
            continue
        d = bfs(s_adj, [cap.index])
        # Two steps out if possible; three if everything closer is sea or taken.
        for reach in (2, 3):
            opts = [i for i in range(ns) if d[i] == reach and hops[i] >= 2 and not s_prov[i].is_water and i not in used_s]
            pairs = [(s, c) for s in opts for c in [nearest_cave(s)] if c is not None]
            if pairs:
                dig(*min(pairs, key=lambda sc: (gap(*sc), sc)))
                break
        else:
            ctx.note(f"Player {cap.start + 1} has no cave entrance nearby.")
    for cap in sorted((p for p in c_prov if p.start is not None), key=lambda p: p.index):
        if ctx.twin and cap.index >= nc // 2:
            continue
        d = bfs(c_adj, [cap.index])
        near = sorted((i for i in range(nc) if 2 <= d[i] < INF), key=lambda i: (d[i], i))
        for c in near:
            if sum(d[g] <= 3 for g in used_c) >= 2:
                break
            if c not in used_c and c not in c_ring:
                s = nearest_surface(c)
                if s is not None:
                    dig(s, c)
    while len(used_c) < 2:
        free = [q.index for q in c_prov if q.passable and q.index not in c_ring | used_c]
        s = nearest_surface(free[-1]) if free else None
        if s is None:
            ctx.note("The underworld has fewer than two entrances.")
            break
        dig(s, free[-1])
