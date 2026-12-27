"""World shapes.

Each landform returns an elevation field. Only the ordering of values matters:
the sea level is chosen later so that the requested share of provinces floods.
``water`` in the registration is that share when the user leaves it on auto.
"""
from __future__ import annotations

import numpy as np

from ..world.noise import Field, normalise
from ..world.registry import landforms
from .context import Context


def _rough(ctx: Context, freq=3.0, octaves=5) -> np.ndarray:
    return ctx.noise("landform", freq, octaves).data


def _bumps(ctx: Context, centres, radius) -> np.ndarray:
    x, y = ctx.xy()
    out = np.zeros_like(x)
    for (cx, cy), r in zip(centres, np.broadcast_to(radius, len(centres))):
        out = np.maximum(out, np.exp(-(ctx.dist(x, y, cx, cy) / r) ** 2))
    return out


def _spread(ctx: Context, n: int, name="centres") -> np.ndarray:
    """n points kept well apart (best-candidate sampling); symmetric when asked."""
    rng = ctx.rng(name)
    pts: list = []
    while len(pts) < n:
        cand = rng.uniform((0, 0), (ctx.aspect, 1), (40, 2))
        if pts:
            d = np.min([ctx.dist(cand[:, 0], cand[:, 1], *p) for p in pts], axis=0)
            if ctx.twin:
                own_twin = ctx.dist(cand[:, 0], cand[:, 1], ctx.aspect - cand[:, 0], 1 - cand[:, 1])
                d = np.minimum(d, own_twin)
            p = cand[int(np.argmax(d))]
        else:
            p = cand[0]
        pts.append(p)
        if ctx.twin and len(pts) < n:
            pts.append(np.array([ctx.aspect - p[0], 1 - p[1]]))
    return np.array(pts)


def _field(ctx: Context, a: np.ndarray) -> Field:
    f = ctx.symmetrise(Field(a, ctx.aspect))
    return Field(normalise(f.data) * 2 - 1, ctx.aspect)


@landforms.register("pangaea", label="Pangaea", water=0.10,
                    help="One great landmass with inland lakes. Land wars everywhere.")
def pangaea(ctx):
    return _field(ctx, _rough(ctx, 3) + 0.4 * ctx.noise("lakes", 6, 3).data)


@landforms.register("continents", label="Continents", water=0.28,
                    help="Two to four large landmasses joined by land bridges, with seas between.")
def continents(ctx):
    n = 2 + ctx.config.players // 6
    n += n % 2 if ctx.twin else 0
    return _field(ctx, 1.1 * _bumps(ctx, _spread(ctx, n), 0.62 / np.sqrt(n)) + 0.55 * _rough(ctx, 3))


@landforms.register("archipelago", label="Archipelago", water=0.45,
                    help="Scattered islands and causeways. Fleets, amphibians and flyers shine.")
def archipelago(ctx):
    n = max(8, ctx.config.players * 2)
    return _field(ctx, 0.8 * _bumps(ctx, _spread(ctx, n), 0.42 / np.sqrt(n)) + 0.6 * _rough(ctx, 5))


@landforms.register("inland_sea", label="Inland Sea", water=0.30,
                    help="Nations ringed around one central sea, Mediterranean style.")
def inland_sea(ctx):
    x, y = ctx.xy()
    dx, dy = x - ctx.aspect / 2, y - 0.5
    r = np.hypot(dx / ctx.aspect * 1.25, dy)
    return _field(ctx, 1.6 * np.clip(r / 0.42, 0, 1.3) + 0.45 * _rough(ctx, 4))


@landforms.register("great_island", label="Great Island", water=0.35,
                    help="A single island continent in an encircling ocean.")
def great_island(ctx):
    x, y = ctx.xy()
    r = np.hypot((x - ctx.aspect / 2) / ctx.aspect * 1.05, (y - 0.5) * 1.05)
    return _field(ctx, -2.2 * np.clip(r / 0.5, 0, 1.4) ** 2 + 0.6 * _rough(ctx, 4))


@landforms.register("rift", label="Rift Valley", water=0.20,
                    help="A flooded rift tears the world in two, bridged at a few hot crossings.")
def rift(ctx):
    x, y = ctx.xy()
    bend = 0.14 * np.sin(2 * np.pi * y + (0 if ctx.twin else ctx.rng("bend").uniform(0, 6.28)))
    d = np.abs(ctx.offset(x, y, ctx.aspect / 2, 0.5)[0] - bend + 0.10 * ctx.noise("bend", 3, 3).data)
    return _field(ctx, 1.5 * np.clip(d / 0.22, 0, 1.2) + 0.5 * _rough(ctx, 4))


@landforms.register("shattered", label="Shattered World", water=0.30,
                    help="Plates cracked apart by winding channels.")
def shattered(ctx):
    x, y = ctx.xy()
    wx, wy = 0.09 * ctx.noise("wx", 4, 3).data, 0.09 * ctx.noise("wy", 4, 3).data
    n = ctx.config.players + 4
    n += n % 2 if ctx.twin else 0
    d = np.sort(np.stack([ctx.dist(x + wx, y + wy, *p) for p in _spread(ctx, n)]), axis=0)
    return _field(ctx, 1.5 * np.clip((d[1] - d[0]) / 0.16, 0, 1.2) + 0.35 * _rough(ctx, 5))


@landforms.register("spiral", label="Spiral", water=0.33,
                    help="Arms of land coil round a maelstrom. Long fronts, no corners.")
def spiral(ctx):
    x, y = ctx.xy()
    dx, dy = (x - ctx.aspect / 2) / ctx.aspect * 1.6, y - 0.5
    r, a = np.hypot(dx, dy), np.arctan2(dy, dx)
    arms = 2 if ctx.twin or ctx.config.players < 8 else 3
    wave = np.cos(arms * a + 11 * np.sqrt(r + 0.02) + 0.9 * ctx.noise("twist", 3, 3).data)
    return _field(ctx, wave * np.clip(r / 0.12, 0, 1) + 0.45 * _rough(ctx, 4))


@landforms.register("ring_world", label="Ring of the Gods", water=0.36,
                    help="A ring of land circles a sacred central isle, with ocean between.")
def ring_world(ctx):
    x, y = ctx.xy()
    r = np.hypot((x - ctx.aspect / 2) / ctx.aspect * 1.05, y - 0.5) + 0.05 * ctx.noise("ringwarp", 3, 3).data
    ring = np.exp(-((r - 0.36) / 0.10) ** 2) + 1.1 * np.exp(-(r / 0.10) ** 2)
    return _field(ctx, 1.5 * ring + 0.35 * _rough(ctx, 4))


@landforms.register("river_deltas", label="Drowned Deltas", water=0.24,
                    help="Fingers of sea reach deep inland. Coasts and river mouths all over.")
def river_deltas(ctx):
    ridges = ctx.noise("fingers", 2.5, 4, ridged=True).data
    return _field(ctx, -1.3 * ridges + 0.35 * _rough(ctx, 4))


@landforms.register("highlands", label="Roof of the World", water=0.05,
                    help="Almost no sea. Mountain chains carve the land into valleys.", mountains=1.7)
def highlands(ctx):
    return _field(ctx, ctx.noise("ranges", 3, 5, ridged=True).data + 0.4 * _rough(ctx, 3))
