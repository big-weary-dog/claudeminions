"""Outlines a realm can take. Each gives every spot a score; the best-scoring provinces become ground.

    fn(rng, u, v, arms) -> (score, hearts)

u and v run from -1 to 1 across the plane. *arms* is how many ways in there will be, for outlines that
care. *hearts* lists the (u, v) of strongholds, most important first.
"""
from __future__ import annotations

import numpy as np

SHAPES: dict[str, callable] = {}
TAU = 2 * np.pi


def shape(fn):
    SHAPES[fn.__name__] = fn
    return fn


def _polar(u, v):
    return np.hypot(u, v), np.arctan2(v, u)


def _apart(a, b):
    return np.abs((a - b + np.pi) % TAU - np.pi)


def _segment(u, v, a, b):
    """Distance to the line from a to b."""
    d = np.subtract(b, a)
    t = np.clip(((u - a[0]) * d[0] + (v - a[1]) * d[1]) / max(float(d @ d), 1e-9), 0, 1)
    return np.hypot(u - a[0] - t * d[0], v - a[1] - t * d[1])


@shape
def rings(rng, u, v, arms):
    """Broken circles round a citadel, joined by causeways that do not line up."""
    r, a = _polar(u, v)
    n, best, last = int(rng.integers(2, 4)), 0.16 - r, 0.0
    for k in range(1, n + 1):
        at = 0.92 * k / n
        best = np.maximum(best, 0.12 - np.abs(r - at))
        for way in rng.uniform(0, TAU) + np.arange(int(rng.integers(1, 3)) + k - 1) * TAU / max(1, k):
            best = np.maximum(best, np.where((r > last) & (r < at), 0.11 - r * _apart(a, way), -1))
        last = at
    return best, [(0, 0)]


@shape
def spiral(rng, u, v, arms):
    r, a = _polar(u, v)
    n, turn = int(rng.integers(1, 4)), rng.uniform(0.9, 1.7) * rng.choice([-1, 1])
    wave = np.cos(n * (a - turn * TAU / 2 * r / 0.9 - rng.uniform(0, TAU)))
    return np.maximum(0.55 * wave - 0.2 - 0.25 * r, 0.6 - 2.4 * r), [(0, 0)]


@shape
def petals(rng, u, v, arms):
    """A pocket for each way in, meeting only at the hub."""
    n, a0, wide = max(2, arms), rng.uniform(0, TAU), min(0.34, 1.5 / max(2, arms))
    best = 0.20 - np.hypot(u, v)
    for k in range(n):
        c = np.array([np.cos(a0 + k * TAU / n), np.sin(a0 + k * TAU / n)])
        best = np.maximum(best, wide - np.hypot(u - 0.72 * c[0], v - 0.72 * c[1]))
        best = np.maximum(best, 0.07 - _segment(u, v, np.zeros(2), 0.72 * c))
    return best, [(0, 0)]


@shape
def wheel(rng, u, v, arms):
    """A hub, spokes and a rim."""
    r, a = _polar(u, v)
    n, rim, a0 = int(rng.integers(3, 6)), rng.uniform(0.72, 0.88), rng.uniform(0, TAU)
    spoke = np.min([r * _apart(a, a0 + k * TAU / n) for k in range(n)], axis=0)
    return np.maximum.reduce([0.22 - r, 0.11 - np.abs(r - rim), np.where(r < rim, 0.09 - spoke, -1)]), [(0, 0)]


@shape
def lobes(rng, u, v, arms):
    """Two or three separate lands with a neck between each."""
    n, a0 = int(rng.integers(2, 4)), rng.uniform(0, TAU)
    at = [0.55 * np.array([np.cos(a0 + k * TAU / n), np.sin(a0 + k * TAU / n)]) for k in range(n)]
    best = np.max([rng.uniform(0.32, 0.42) - np.hypot(u - c[0], v - c[1]) for c in at], axis=0)
    for a, b in zip(at, at[1:]):
        best = np.maximum(best, 0.06 - _segment(u, v, a, b))
    return best, [tuple(c) for c in at]


@shape
def maze(rng, u, v, arms):
    """Winding tunnels with no plan to them."""
    s = np.zeros_like(u)
    for f in (3.0, 5.5):
        k, p = rng.normal(0, f, (4, 2)), rng.uniform(0, TAU, 4)
        s = s - np.abs(sum(np.sin(a * u + b * v + q) for (a, b), q in zip(k, p))) / f
    return s - 0.05 * np.hypot(u, v), [(0, 0)]


@shape
def crescent(rng, u, v, arms):
    r, a = _polar(u, v)
    gap = rng.uniform(0, TAU)
    return np.minimum(0.26 - np.abs(r - 0.62), 0.5 * (_apart(a, gap) - rng.uniform(0.5, 0.9))), \
        [(0.62 * np.cos(gap + np.pi), 0.62 * np.sin(gap + np.pi))]


@shape
def shards(rng, u, v, arms):
    """Islands of every size, scattered."""
    pts = rng.uniform(-0.9, 0.9, (int(rng.integers(6, 11)), 2))
    for _ in range(12):
        d = pts[:, None] - pts[None]
        n = np.hypot(*np.moveaxis(d, -1, 0)) + 1e-6
        pts = np.clip(pts + 0.05 * (d / n[..., None] * np.clip(0.7 - n, 0, None)[..., None]).sum(1), -0.9, 0.9)
    size = rng.uniform(0.12, 0.34, len(pts))
    best = np.max([s - np.hypot(u - x, v - y) for (x, y), s in zip(pts, size)], axis=0)
    mid = min(pts, key=lambda p: float(np.hypot(*p)))
    return best, [tuple(mid)]


@shape
def loop(rng, u, v, arms):
    """One road that ends where it began."""
    r, a = _polar(u, v)
    n, p = int(rng.integers(2, 5)), rng.uniform(0, TAU)
    at = 0.68 + 0.16 * np.sin(n * a + p)
    where = rng.uniform(0, TAU)
    return 0.12 - np.abs(r - at), [(0.68 * np.cos(where), 0.68 * np.sin(where))]


@shape
def bridge(rng, u, v, arms):
    """A single winding span from side to side."""
    bend, f = rng.uniform(0.25, 0.55) * rng.choice([-1, 1]), rng.uniform(2.5, 4.5)
    return 0.15 - np.abs(v - bend * np.sin(f * u)), [(0, 0)]