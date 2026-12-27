"""Sea level, climate and spheres of influence: the physical world under the provinces."""
from __future__ import annotations

import numpy as np
from scipy import ndimage

from ..world import registry
from ..world.graph import INF, bfs, components, dijkstra, walk_back
from ..world.model import Terrain
from ..world.noise import Field, pixel_coords
from ..world.registry import stages
from .context import Context
from .player_slots import seat_players


def plain_adjacency(plane) -> list[list[int]]:
    return [[j for j, _ in row] for row in plane.adjacency()]


def province_mean(plane, f: Field) -> np.ndarray:
    labels = plane.fields["labels"]
    return ndimage.mean(f.grid(*labels.shape), labels, np.arange(len(plane.provinces)))


def pair_mean(ctx: Context, v: np.ndarray) -> np.ndarray:
    """Under twin symmetry force both halves to the same value."""
    if not ctx.twin:
        return v
    a, b = np.split(v, 2)
    return np.tile((a + b) / 2, 2)


def twin_of(ctx: Context, i: int, n: int) -> int:
    return (i + n // 2) % n


def orbit(ctx: Context, i: int, n: int) -> tuple[int, ...]:
    return (i, twin_of(ctx, i, n)) if ctx.twin else (i,)


@stages.register("elevation", order=10, help="Raise the landform.")
def elevation(ctx: Context) -> None:
    ctx.fields["elevation"] = registry.landforms.get(ctx.config.landform)(ctx)


@stages.register("sea", order=30, help="Flood the lowlands, keep every capital viable.")
def sea(ctx: Context) -> None:
    # A water nation can sit squarely between two land nations. If the only land
    # bridge would cut through its home ring, seat it at another capital instead.
    raw, notes = ctx.fields["elevation"], list(ctx.notes)
    # The later tries gather the land nations round one capital after another.
    tries = 3 + len(ctx.capitals) if ctx.config.water_players else 1
    for k in range(tries):
        ctx.fields["elevation"], ctx.notes = raw, list(notes)
        if flood(ctx, skip=k):
            return
    ctx.note("A water nation's home ring had to be crossed by a land bridge.")


def flood(ctx: Context, skip: int) -> bool:
    """One attempt at the coastline. False if a home sea had to be breached."""
    cfg, plane = ctx.config, ctx.surface
    n, adj = len(plane.provinces), plain_adjacency(plane)
    caps = ctx.data["cap_index"]
    pick_water_capitals(ctx, skip)
    seat_players(ctx)
    x, y = ctx.xy()
    elev = ctx.fields["elevation"].data.copy()
    spacing = plane.partition.spacing
    for row, (cx, cy) in enumerate(ctx.capitals):
        bump = np.exp(-(ctx.dist(x, y, cx, cy) / (1.9 * spacing)) ** 2)
        elev += (-1.1 if row in ctx.water_caps else 0.8) * bump
    ctx.fields["elevation"] = Field(elev, ctx.aspect)
    e = pair_mean(ctx, province_mean(plane, ctx.fields["elevation"]))

    dry, wet = set(), set()
    for row, c in enumerate(caps):
        (wet if row in ctx.water_caps else dry).update([c, *adj[c]])
    wet -= dry
    share = cfg.water if cfg.water >= 0 else ctx.data.get(
        "water_share", registry.landforms.info(cfg.landform).get("water", 0.25))
    want = int(round(share * n))
    if ctx.water_caps:
        need = int(len(ctx.water_caps) * cfg.provinces_per_player * 0.7)
        if want < need:
            ctx.note(f"Raised the sea level so {len(ctx.water_caps)} water nation(s) have room.")
            want = need
    # Leave dry ground beyond the capital rings for the thrones and for expansion.
    room = n - len(dry) - int(np.ceil(1.5 * (cfg.thrones or cfg.players)))
    if want > max(room, len(wet)):
        want = max(room, len(wet))
        ctx.note("Lowered the sea level to leave room for thrones.")
    water = set(wet)
    flood_evenly(ctx, plane, e, water, dry, want)

    grow_home_seas(ctx, adj, e, water, dry, caps)
    join_land(ctx, adj, e, water, wet, caps)
    for p in plane.provinces:
        p.terrain = Terrain.SEA if p.index in water else Terrain.PLAINS
    ctx.data["province_elevation"] = e
    ctx.data["protected"] = dry | wet
    return wet <= water


def flood_evenly(ctx: Context, plane, e, water: set[int], dry: set[int], want: int) -> None:
    """Fill the lowest ground first, but make rising water cost more where a nation has
    already lost its share. The landform still decides where seas are; fairness decides ties."""
    n = len(e)
    if not len(ctx.capitals):
        zone = np.zeros(n, int)
    else:
        pos = np.array([(p.x, p.y) for p in plane.provinces])
        zone = np.argmin(np.stack([plane.partition.distance(c[None], pos) for c in ctx.capitals]), axis=0)
    size = np.bincount(zone, minlength=max(1, len(ctx.capitals))).astype(float)
    lost = np.zeros(len(size))
    for i in water:
        lost[zone[i]] += 1
    home = np.array([row in ctx.water_caps for row in range(len(size))])
    goal = np.where(home, 0.8, want / n)         # sea nations want water, and still need shores
    push = 1.4 * min(ctx.config.fairness, 1.0) * float(np.std(e) + 1e-9)
    left = np.ones(n, bool)
    left[list(water | dry)] = False
    while len(water) < want and left.any():
        cost = e + push * 2.2 * (lost / np.maximum(size, 1) - goal)[zone]
        cost[~left] = INF
        for j in orbit(ctx, int(np.argmin(cost)), n):
            left[j] = False
            if j not in dry and j not in water:
                water.add(j)
                lost[zone[j]] += 1


def pick_water_capitals(ctx: Context, skip: int = 0) -> None:
    """Water nations take the capitals that already sit lowest."""
    k = ctx.config.water_players
    if not k:
        return
    e = ctx.fields["elevation"].at(ctx.capitals[:, 0], ctx.capitals[:, 1])
    k = min(k, len(e))
    if skip >= 3 and not ctx.twin:
        hub = ctx.capitals[skip - 3]
        near = np.argsort(ctx.dist(ctx.capitals[:, 0], ctx.capitals[:, 1], *hub), kind="stable")
        ctx.water_caps = {int(r) for r in near[len(e) - k:]}
        return
    if ctx.twin:
        half = len(e) // 2
        rows = np.roll(np.argsort(e[:half] + e[half:]), -skip)[:k // 2]
        ctx.water_caps = {int(r) for r in rows} | {int(r) + half for r in rows}
    elif k > 1:
        # keep water nations apart from each other as well as low
        rows = [int(np.argsort(e)[skip % len(e)])]
        while len(rows) < min(k, len(e)):
            d = np.min([ctx.dist(ctx.capitals[:, 0], ctx.capitals[:, 1], *ctx.capitals[r]) for r in rows], axis=0)
            score = d - 0.15 * e
            score[rows] = -INF
            rows.append(int(np.argmax(score)))
        ctx.water_caps = set(rows)
    else:
        ctx.water_caps = {int(np.argsort(e)[skip % len(e)])}


def grow_home_seas(ctx, adj, e, water, dry, caps) -> None:
    """A water nation in a pond is a dead nation: widen its sea until it can expand."""
    n = len(adj)
    goal = int(ctx.config.provinces_per_player * 0.75)
    for row in sorted(ctx.water_caps):
        for _ in range(n):
            home = next(c for c in components(adj, water) if caps[row] in c)
            if len(home) >= goal:
                break
            shore = {j for i in home for j in adj[i]} - water - dry
            if not shore:
                ctx.note(f"Player {row + 1}'s home sea is small; surrounding land could not be flooded.")
                break
            water.update(orbit(ctx, min(shore, key=lambda j: (e[j], j)), n))


def join_land(ctx, adj, e, water, wet, caps) -> None:
    """Every land capital must be able to march to every other: raise land bridges."""
    n = len(adj)
    homes = [c for row, c in enumerate(caps) if row not in ctx.water_caps]
    low = float(np.min(e))
    for _ in range(n):
        comps = [c for c in components(adj, set(range(n)) - water) if any(h in c for h in homes)]
        if len(comps) < 2:
            return

        def cost(i, j):
            if j not in water:
                return 0.01
            return 40.0 if j in wet else 1.0 + 0.8 * (float(np.max(e)) - e[j]) / (float(np.max(e)) - low + 1e-9)

        dist, prev = dijkstra(adj, comps[0], cost)
        goal = min((i for c in comps[1:] for i in c), key=lambda i: (dist[i], i))
        if dist[goal] == INF:
            break
        for i in walk_back(prev, goal):
            water.difference_update(orbit(ctx, i, n))
    ctx.note("Some capitals could not be joined by land.")


@stages.register("spheres", order=37, help="Work out whose neighbourhood each province is in.")
def spheres(ctx: Context) -> None:
    for plane in ctx.planes:
        assign_spheres(plane)


def assign_spheres(plane) -> None:
    """Nearest capital by marching distance; crossing a shoreline costs extra."""
    adj, prov = plain_adjacency(plane), plane.provinces
    caps = [p.index for p in prov if p.start is not None]
    if not caps:
        return
    best = [INF] * len(prov)
    for c in caps:
        home_water = prov[c].is_water

        def cost(i, j):
            if not prov[j].passable:
                return INF
            return 1.0 if prov[j].is_water == home_water else 2.6

        dist, _ = dijkstra(adj, [c], cost)
        for i, d in enumerate(dist):
            if d < best[i] - 1e-9:
                best[i], prov[i].region = d, prov[c].start


@stages.register("climate", order=38, help="Temperature and rainfall.")
def climate(ctx: Context) -> None:
    plane, theme = ctx.surface, ctx.theme
    h, w = ctx.fields["elevation"].shape
    _, y = pixel_coords(h, w, ctx.aspect)
    labels = plane.fields["labels"]
    is_water = np.array([p.is_water for p in plane.provinces])
    lh, lw = labels.shape
    pad = [(lh, lh) if ctx.wrap_y else (0, 0), (lw, lw) if ctx.wrap_x else (0, 0)]
    away = ndimage.distance_transform_edt(np.pad(~is_water[labels], pad, mode="wrap")) if is_water.any() \
        else np.full([lh + sum(pad[0]), lw + sum(pad[1])], lh * 1.0)
    away = away[pad[0][0]:pad[0][0] + lh, pad[1][0]:pad[1][0] + lw] / lh
    coastal = Field(np.exp(-away / 0.12), ctx.aspect)
    elev = ctx.fields["elevation"].data
    lat = np.cos(2 * np.pi * (y - 0.5))
    temp = theme.temperature + 0.45 * lat + 0.6 * ctx.noise("temperature", 2, 3).data - 0.25 * elev
    wet = theme.moisture + 0.9 * ctx.noise("moisture", 3, 4).data + 0.5 * (coastal.grid(h, w) - 0.4)
    ctx.fields["temperature"] = Field(temp, ctx.aspect)
    ctx.fields["moisture"] = Field(wet, ctx.aspect)
    for key in ("temperature", "moisture"):
        ctx.data[key] = pair_mean(ctx, province_mean(plane, ctx.fields[key]))
    adj = plain_adjacency(plane)
    ctx.data["shore_distance"] = np.array(bfs(adj, [p.index for p in plane.provinces if p.is_water]))
