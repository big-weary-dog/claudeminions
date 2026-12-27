"""Where capitals go. Each layout returns (n, 2) world coordinates for the surface
capitals. ``settle`` then nudges them apart so no layout can produce a cramped start.

With twin symmetry a layout only has to place the first half; the map maker mirrors it.
"""
from __future__ import annotations

import numpy as np

from ..world.registry import layouts
from .context import Context


def delta(ctx: Context, a: np.ndarray, b: np.ndarray) -> np.ndarray:
    d = b - a
    if ctx.wrap_x:
        d[..., 0] -= ctx.aspect * np.round(d[..., 0] / ctx.aspect)
    if ctx.wrap_y:
        d[..., 1] -= np.round(d[..., 1])
    return d


def min_gap(ctx: Context, pts: np.ndarray) -> float:
    d = np.hypot(*np.moveaxis(delta(ctx, pts[:, None], pts[None]), -1, 0))
    np.fill_diagonal(d, np.inf)
    return float(d.min())


def keep_inside(ctx: Context, pts: np.ndarray, margin: float) -> np.ndarray:
    out = pts.copy()
    for ax, wrap, size in ((0, ctx.wrap_x, ctx.aspect), (1, ctx.wrap_y, 1.0)):
        out[:, ax] = np.mod(out[:, ax], size) if wrap else np.clip(out[:, ax], margin, size - margin)
    return out


def mirror(ctx: Context, pts: np.ndarray) -> np.ndarray:
    return np.array([ctx.aspect, 1.0]) - pts


def settle(ctx: Context, pts: np.ndarray, steps: int = 200, strength: float = 1.0) -> np.ndarray:
    """Push capitals apart until spacing is close to the best this map allows."""
    n = len(pts)
    if n == 1:
        return keep_inside(ctx, pts, 0.3)
    if ctx.twin:        # a point on the turning axis is its own twin: nudge it off
        pts = pts + np.where(np.arange(n)[:, None] < n // 2, 1, -1) * np.array([1e-3, 2e-3])
    ideal = np.sqrt(ctx.aspect / n * 2 / np.sqrt(3))
    margin = 0.36 * ideal
    pts = keep_inside(ctx, pts, margin)
    for s in range(int(steps * strength)):
        d = delta(ctx, pts[:, None], pts[None])           # vector i -> j
        r = np.maximum(np.hypot(d[..., 0], d[..., 1]), 1e-6) + np.eye(n)
        push = np.clip(1.15 * ideal - r, 0, None) * (1 - np.eye(n))
        move = -(d / r[..., None] * push[..., None]).sum(1)
        pts = pts + move * 0.25 * (1 - s / (steps + 1))
        if ctx.twin:
            half = n // 2
            pts[half:] = mirror(ctx, pts[:half])
        pts = keep_inside(ctx, pts, margin)
    return pts


def _half(ctx: Context, n: int) -> int:
    return n // 2 if ctx.twin else n


def _finish(ctx: Context, pts: np.ndarray) -> np.ndarray:
    return np.concatenate([pts, mirror(ctx, pts)]) if ctx.twin else pts


@layouts.register("even", label="Even spread", help="Capitals as far apart as possible, no obvious pattern.")
def even(ctx: Context, n: int) -> np.ndarray:
    if n == 1:
        return np.array([[ctx.aspect / 2, 0.5]])
    best, gap = None, -1.0
    for t in range(12):
        rng = ctx.rng("even", t)
        pts = _finish(ctx, rng.uniform((0, 0), (ctx.aspect, 1), (_half(ctx, n), 2)))
        pts = settle(ctx, pts)
        g = min_gap(ctx, pts)
        if g > gap:
            best, gap = pts, g
    return best


@layouts.register("ring", label="Ring", help="Capitals on an oval, fighting over the middle.")
def ring(ctx: Context, n: int) -> np.ndarray:
    rng = ctx.rng("ring")
    a = rng.uniform(0, 2 * np.pi) + 2 * np.pi * np.arange(n) / n
    pts = np.stack([ctx.aspect * (0.5 + 0.34 * np.cos(a)), 0.5 + 0.34 * np.sin(a)], 1)
    pts += rng.normal(0, 0.012, pts.shape)
    return _finish(ctx, pts[:n // 2]) if ctx.twin else pts


@layouts.register("two_fronts", label="Two fronts", help="Capitals line up in two facing rows.")
def two_fronts(ctx: Context, n: int) -> np.ndarray:
    rng = ctx.rng("fronts")
    pts = []
    for i in range(n):
        side, k = i * 2 // n, i - (n + 1) // 2 * (i * 2 // n)
        row = (n + 1) // 2 if side == 0 else n // 2
        pts.append(((k + 0.5 + 0.25 * side) / row * ctx.aspect, 0.25 + 0.5 * side))
    out = np.array(pts) + rng.normal(0, 0.012, (n, 2))
    return _finish(ctx, out[:n // 2]) if ctx.twin else out


@layouts.register("wild", label="Wild", help="Uneven and organic. Characterful, and less fair.", settle=0.12)
def wild(ctx: Context, n: int) -> np.ndarray:
    return _finish(ctx, ctx.rng("wild").uniform((0, 0), (ctx.aspect, 1), (_half(ctx, n), 2)))
