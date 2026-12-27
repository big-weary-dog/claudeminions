"""Placing province sites and cutting the surface into provinces."""
from __future__ import annotations

import numpy as np
from scipy.spatial import cKDTree

from ..world import registry
from ..world.geometry import Partition, contacts
from ..world.model import Border, Plane, Province
from ..world.noise import Field, grid_shape, perlin, pixel_coords
from ..world.registry import stages
from . import capital_layouts
from .context import Context

MIN_CONTACT = 0.16      # shared border, in province widths, needed to count as neighbours


def place_capitals(ctx: Context) -> None:
    n = ctx.surface_players
    if n == 0:
        ctx.capitals, ctx.cap_players = np.zeros((0, 2)), []
        return
    fn, info = registry.layouts.get(ctx.config.layout), registry.layouts.info(ctx.config.layout)
    pts = capital_layouts.settle(ctx, np.asarray(fn(ctx, n), float), strength=info.get("settle", 0.4))
    order = np.arange(n)
    if not ctx.twin:
        # Walk round the map so that consecutive numbers are neighbours: this is
        # what makes teams adjacent and keeps player numbering readable.
        centre = np.array([ctx.aspect / 2, 0.5])
        order = np.argsort(np.arctan2(pts[:, 1] - centre[1], (pts[:, 0] - centre[0]) / ctx.aspect))
    ctx.capitals = pts[order]
    ctx.cap_players = list(range(n))


def ring_sites(ctx: Context, caps: np.ndarray, count: int, spacing: float, min_gap: float,
               key: str = "ring") -> np.ndarray:
    """*count* sites evenly round each capital, so its cell gets exactly that many sides."""
    out = []
    half = len(caps) // 2 if ctx.twin else len(caps)
    for i, c in enumerate(caps[:half]):
        rng = ctx.rng(key, i)
        r = min(spacing * (0.92 + 0.045 * (count - 5)), 0.42 * min_gap)
        a = rng.uniform(0, 2 * np.pi) + 2 * np.pi * (np.arange(count) + rng.uniform(-0.10, 0.10, count)) / count
        out.append(c + r * np.stack([np.cos(a), np.sin(a)], 1))
    pts = np.concatenate(out) if out else np.zeros((0, 2))
    if ctx.twin and len(pts):
        pts = np.concatenate([pts, capital_layouts.mirror(ctx, pts)])
    return pts


def relax(ctx: Context, fixed: np.ndarray, free_n: int, rounds: int = 14, name: str = "fill",
          caps: np.ndarray | None = None) -> np.ndarray:
    """Lloyd relaxation of the free sites around the fixed ones.

    Given *caps*, every capital's natural territory receives the same number of
    provinces: where rivals crowd in, provinces are cut smaller. Territory is
    then fair by construction instead of by luck.
    """
    if free_n <= 0:
        return np.zeros((0, 2))
    rng = ctx.rng(name)
    samples = rng.uniform((0, 0), (ctx.aspect, 1), (60 * (len(fixed) + free_n), 2))
    even = min(1.0, ctx.config.fairness)
    if caps is not None and len(caps) > 1 and even > 0:
        zone = np.argmin(np.stack([np.hypot(*capital_layouts.delta(ctx, c[None], samples).T) for c in caps]), axis=0)
        area = np.bincount(zone, minlength=len(caps)) / len(samples) * len(caps)
        dense = np.clip(area ** -even, 0.55, 1.8)
        if ctx.twin:
            dense = np.tile((dense[:len(caps) // 2] + dense[len(caps) // 2:]) / 2, 2)
        worth = dense[zone]
    else:
        worth = np.ones(len(samples))
    # start free sites in the emptiest spots
    pick = samples[np.argsort(rng.random(len(samples)) ** (1 / worth))[::-1]]
    if len(fixed):
        d = np.min(np.hypot(*np.moveaxis(capital_layouts.delta(ctx, pick[:, None], fixed[None]), -1, 0)), axis=1)
        far = 0.75 * np.sqrt(ctx.aspect / (len(fixed) + free_n))
        pick = np.concatenate([pick[d > far], pick[d <= far]])
    if ctx.twin:
        pick = pick[:free_n // 2]
        free = np.concatenate([pick, capital_layouts.mirror(ctx, pick)])
    else:
        free = pick[:free_n]
    box = [ctx.aspect if ctx.wrap_x else 0.0, 1.0 if ctx.wrap_y else 0.0]
    for _ in range(rounds):
        pts = capital_layouts.keep_inside(ctx, np.concatenate([fixed, free]), 1e-4)
        _, own = cKDTree(pts, boxsize=box).query(samples, workers=1)
        d = capital_layouts.delta(ctx, pts[own], samples)
        cnt = np.maximum(np.bincount(own, worth, len(pts)), 1e-9)
        shift = np.stack([np.bincount(own, d[:, k] * worth, len(pts)) / cnt for k in (0, 1)], 1)
        free = pts[len(fixed):] + 1.15 * shift[len(fixed):]
        if ctx.twin:
            h = len(free) // 2
            avg = free[:h] + 0.5 * capital_layouts.delta(ctx, free[:h], capital_layouts.mirror(ctx, free[h:]))
            free = np.concatenate([avg, capital_layouts.mirror(ctx, avg)])
    return capital_layouts.keep_inside(ctx, free, 1e-4)


# (features per province width, strength in province widths): the first bends whole
# provinces, the middle ones cut bays and headlands, the last frays the edge.
WARP_OCTAVES = ((0.8, 0.20), (1.6, 0.33), (3.1, 0.25), (6.3, 0.115), (12.0, 0.055))


def warp_fields(ctx: Context, sites: np.ndarray, calm, key: str, strength: float = 1.0) -> tuple[Field, Field]:
    """Displacement that turns straight Voronoi edges into coastlines."""
    spacing = float(np.sqrt(ctx.aspect / len(sites)))
    h = int(np.clip(44 / spacing, 256, 1100))
    h, w = grid_shape(ctx.aspect, h + h % 2)
    # Wander less round capitals, so their rings keep their shape.
    x, y = pixel_coords(h, w, ctx.aspect)
    ease = np.full((h, w), strength, np.float32)
    for i in calm:
        ease = np.minimum(ease, strength * (1 - 0.45 * np.exp(-(ctx.dist(x, y, *sites[i]) / (1.35 * spacing)) ** 4)))
    out = []
    for axis in "xy":
        rng = ctx.rng("warp", key, axis)
        a = np.zeros((h, w), np.float32)
        for freq, amp in WARP_OCTAVES:
            fy = max(1, round(freq / spacing))
            if 2.2 * fy < h:
                a += amp * perlin(rng, h, w, fy, max(1, round(freq / spacing * ctx.aspect)))
        a *= ease * spacing
        if ctx.twin:       # displacement is a vector, so it must flip under the half turn
            a = (a - a[::-1, ::-1]) * 0.7071
        out.append(Field(a, ctx.aspect))
    return out[0], out[1]


def build_plane(ctx: Context, name: str, sites: np.ndarray, weights: np.ndarray, warps: tuple[Field, Field],
                pull: np.ndarray | None = None) -> Plane:
    spacing = float(np.sqrt(ctx.aspect / len(sites)))
    part = Partition(np.asarray(sites, float), np.asarray(weights, float), *warps, ctx.aspect, ctx.wrap_x, ctx.wrap_y,
                     ctx.twin, pull)
    h, w = part.logic_shape()
    labels = part.rasterise(h, w)
    plane = Plane(name, part, [Province(i, float(x), float(y)) for i, (x, y) in enumerate(part.sites)], {})
    plane.fields["labels"] = labels
    need = MIN_CONTACT * spacing * h
    touching = contacts(labels, ctx.wrap_x, ctx.wrap_y)
    plane.borders = {k: Border.OPEN for k, n in touching.items() if n >= need}
    best: dict[int, tuple[int, tuple[int, int]]] = {}
    for k, n in touching.items():
        for i in k:
            if n > best.get(i, (0, k))[0]:
                best[i] = (n, k)
    for n, k in best.values():        # never strand a sliver
        plane.borders.setdefault(k, Border.OPEN)
    if ctx.twin:
        h2 = len(sites) // 2
        for a, b in list(plane.borders):
            m = tuple(sorted(((a + h2) % len(sites), (b + h2) % len(sites))))
            plane.borders.setdefault(m, Border.OPEN)
    return plane


def build_with_rings(ctx: Context, name: str, sites, weights, key: str, cap_index: list[int], rings: dict[int, set[int]],
                     warp: float = 1.0) -> Plane:
    """Build the plane, then shift sites until each capital touches exactly its own ring."""
    pts = np.asarray(sites, float).copy()
    w = np.asarray(weights, float).copy()
    n = len(pts)
    spacing = float(np.sqrt(ctx.aspect / n))
    warps = warp_fields(ctx, pts, cap_index, key, warp)
    pull = ctx.rng("pull", key).uniform(0.80, 1.25, n)
    if ctx.twin:
        pull[n // 2:] = pull[:n // 2]
    for c in cap_index:
        pull[[c, *rings[c]]] = 1.0
    best, best_miss = None, None
    for _ in range(14):
        plane = build_plane(ctx, name, pts, w, warps, pull)
        adj = plane.adjacency()
        moves: dict[int, np.ndarray] = {}
        miss = 0
        area = np.bincount(plane.fields["labels"].ravel(), minlength=n)
        for j in np.flatnonzero(area < 0.14 * area.mean()):        # nobody gets squeezed out
            miss += 50 if area[j] == 0 else 2
            w[j] += 0.10 * spacing**2
            gaps = capital_layouts.delta(ctx, pts, pts[j][None])
            gaps[j] = 9.0
            k = int(np.argmin(np.hypot(gaps[:, 0], gaps[:, 1])))
            push = gaps[k] / max(float(np.hypot(*gaps[k])), 1e-9) * 0.12 * spacing
            moves[int(j)] = moves.get(int(j), 0) + push
            moves[k] = moves.get(k, 0) - push
        for c in cap_index:
            have = {j for j, _ in adj[c]}
            for j in sorted(have ^ rings[c]):
                miss += 1
                gap = capital_layouts.delta(ctx, pts[c][None], pts[j][None])[0]
                away = gap / max(float(np.hypot(*gap)), 1e-9)
                moves[j] = moves.get(j, 0) + away * spacing * (0.13 if j in have else -0.13)
                if j in have:      # an outsider peeks in: shrink the capital a little too
                    w[c] -= 0.04 * spacing**2
        if best is None or miss < best_miss:
            best, best_miss = plane, miss
        if not miss:
            break
        fixed = set(cap_index)
        for j, m in moves.items():
            if j not in fixed:
                pts[j] = pts[j] + m
        if ctx.twin:
            pts[n // 2:] = capital_layouts.mirror(ctx, pts[:n // 2])
            w[n // 2:] = w[:n // 2]
        pts = capital_layouts.keep_inside(ctx, pts, 1e-4)
    if best_miss:
        ctx.note(f"{name}: some capitals have a neighbour more or fewer than asked.")
    return best


def ring_sets(ctx: Context, caps_n: int, ring_n: int, n: int) -> dict[int, set[int]]:
    """Site index of each capital -> indices of its ring, matching the ordering used below."""
    if not ctx.twin:
        return {c: set(range(caps_n + c * ring_n, caps_n + (c + 1) * ring_n)) for c in range(caps_n)}
    h = caps_n // 2
    first = {c: set(range(h + c * ring_n, h + (c + 1) * ring_n)) for c in range(h)}
    return first | {c + n // 2: {j + n // 2 for j in r} for c, r in first.items()}


def ring_size(ctx: Context) -> int:
    """The requested ring, unless it would swallow a small map whole."""
    room = max(4, ctx.config.provinces_per_player - 5)
    if ctx.config.cap_ring > room:
        ctx.note(f"Capital neighbours reduced from {ctx.config.cap_ring} to {room} to leave room to expand.")
    return min(ctx.config.cap_ring, room)


@stages.register("sites", order=20, help="Place capitals, their rings and every other province.")
def sites(ctx: Context) -> None:
    cfg = ctx.config
    # Cave nations live mostly below ground, so they claim less of the surface.
    total = int(round((cfg.players - 0.65 * cfg.cave_players) * cfg.provinces_per_player))
    if ctx.twin:
        total += total % 2
    spacing = np.sqrt(ctx.aspect / total)
    if ctx.capitals is None:
        place_capitals(ctx)
    caps = ctx.capitals
    gap = capital_layouts.min_gap(ctx, caps) if len(caps) > 1 else 1.0
    ring_n = ring_size(ctx)
    ring = ring_sites(ctx, caps, ring_n, spacing, gap)
    fixed = np.concatenate([caps, ring])
    free = relax(ctx, fixed, total - len(fixed), caps=caps)
    if ctx.twin:       # order so that site i + n/2 is the twin of site i
        halves = [np.split(a, 2) for a in (caps, ring, free)]
        pts = np.concatenate([h[0] for h in halves] + [h[1] for h in halves])
        half = len(caps) // 2
        cap_index = [i if i < half else total // 2 + i - half for i in range(len(caps))]
    else:
        pts, cap_index = np.concatenate([fixed, free]), list(range(len(caps)))

    rng = ctx.rng("sizes")
    n = len(pts)
    size = rng.choice([-1, 0, 1], n, p=[ctx.theme.small, 1 - ctx.theme.small - ctx.theme.large, ctx.theme.large])
    if ctx.twin:
        size[n // 2:] = size[:n // 2]
    size[cap_index] = 0
    near = cKDTree(capital_layouts.keep_inside(ctx, pts, 0), boxsize=[ctx.aspect * ctx.wrap_x, 1.0 * ctx.wrap_y])
    for c in cap_index:                # rings stay ordinary so no capital is squeezed or bloated
        for j in near.query(pts[c], k=min(n, ring_n + 1))[1]:
            size[j] = 0
    weights = np.array([-0.20, 0.0, 0.22])[size + 1] * spacing**2
    weights[cap_index] = 0.10 * spacing**2
    plane = build_with_rings(ctx, "Surface", pts, weights, "surface", cap_index, ring_sets(ctx, len(caps), ring_n, n))
    for p, s in zip(plane.provinces, size):
        p.size = int(s)
    for row, i in enumerate(cap_index):
        plane.provinces[i].start = ctx.cap_players[row]
    ctx.data["cap_index"] = cap_index
    ctx.planes = [plane]


__all__ = ["build_plane", "build_with_rings", "relax"]
