"""Endless variety: landforms and themes composed from the seed instead of picked from a list."""
from __future__ import annotations

import json
from dataclasses import replace
from functools import lru_cache
from pathlib import Path

import numpy as np

from ..world.model import Theme
from ..world.noise import Field, normalise, rng_for
from ..world.registry import landforms, themes
from .context import Context
from .landforms import _bumps, _field, _rough, _spread

THEME_DIR = Path(__file__).resolve().parent.parent / "data" / "themes"
# A fixed list, so installing a plugin never changes what an old seed makes.
SHAPES = ("pangaea", "continents", "archipelago", "inland_sea", "great_island", "rift", "shattered", "spiral",
          "ring_world", "river_deltas", "highlands")


# -- primitives: fn(ctx, rng) -> array the size of ctx.xy() -------------------
def _stripes(ctx, rng):
    """Slanted bands of land and sea. Whole-number waves, so they join at the edges."""
    x, y = ctx.xy()
    kx, ky = int(rng.integers(-3, 4)), int(rng.integers(0, 3))
    if kx == ky == 0:
        ky = 1
    bend = rng.uniform(0.3, 1.6) * _rough(ctx, rng.uniform(1.5, 3), 3)
    return np.cos(2 * np.pi * (kx * x / ctx.aspect + ky * y) + rng.uniform(0, 6.28) + bend)


def _blobs(ctx, rng):
    n = int(rng.integers(3, 16))
    r = rng.uniform(0.35, 0.8) / np.sqrt(n) * rng.uniform(0.6, 1.5, 64)
    pts = _spread(ctx, n)
    return _bumps(ctx, pts, r[:len(pts)])


def _star(ctx, rng):
    """A lobed island or bay somewhere on the map."""
    x, y = ctx.xy()
    dx, dy = ctx.offset(x, y, ctx.aspect * rng.uniform(0.3, 0.7), rng.uniform(0.3, 0.7))
    r, a = np.hypot(dx / np.sqrt(ctx.aspect), dy), np.arctan2(dy, dx)
    lobes = 1 + rng.uniform(0.1, 0.6) * np.cos(int(rng.integers(2, 8)) * a + rng.uniform(0, 6.28))
    return np.tanh((rng.uniform(0.2, 0.42) * lobes - r) * 8)


def _cells(ctx, rng):
    x, y = ctx.xy()
    w = rng.uniform(0.02, 0.12)
    wx, wy = w * _rough(ctx, 4, 3), w * _rough(replace(ctx, seed=ctx.seed + 1), 4, 3)
    d = np.sort(np.stack([ctx.dist(x + wx, y + wy, *p) for p in _spread(ctx, int(rng.integers(5, 20)))]), axis=0)
    return np.clip((d[1] - d[0]) / rng.uniform(0.06, 0.2), 0, 1)


def _ridges(ctx, rng):
    return ctx.noise("ridge", rng.uniform(1.2, 5), 4, ridged=True).data


def _cloud(ctx, rng):
    return ctx.noise("cloud", rng.uniform(1, 5), 5).data


PRIMITIVES = (_stripes, _blobs, _star, _cells, _ridges, _cloud)


@landforms.register("uncharted", label="Uncharted", water=0.28,
                    help="Shapes nobody has drawn: a new kind of world composed from every seed.")
def uncharted(ctx: Context) -> Field:
    rng = ctx.rng("uncharted")

    def layer(k: int) -> np.ndarray:
        sub = replace(ctx, seed=int(rng.integers(0, 2**31 - 1)), data={}, notes=[])
        if rng.random() < 0.4:
            a = landforms.get(SHAPES[int(rng.integers(len(SHAPES)))])(sub).data
        else:
            a = PRIMITIVES[int(rng.integers(len(PRIMITIVES)))](sub, rng)
        a = normalise(np.asarray(a, np.float32)) * 2 - 1
        if rng.random() < 0.5:
            a = a[:, ::-1]
        if rng.random() < 0.5:
            a = a[::-1]
        if rng.random() < 0.25:
            a = -a
        if not ctx.twin:        # slide it round the world wherever the edges join
            a = np.roll(a, (int(rng.integers(a.shape[0])) * ctx.wrap_y, int(rng.integers(a.shape[1])) * ctx.wrap_x), (0, 1))
        return a

    a = layer(0)
    for k in range(1, int(rng.integers(2, 5))):
        b, how = layer(k), rng.integers(5)
        if how == 0:
            a = a + rng.uniform(0.4, 1.0) * b
        elif how == 1:
            a = np.maximum(a, b)
        elif how == 2:
            a = np.minimum(a, b + 0.3)
        elif how == 3:
            m = 1 / (1 + np.exp(-9 * ctx.noise(f"mask{k}", rng.uniform(1, 2.5), 2).data))
            a = a * m + b * (1 - m)
        else:
            a = a - rng.uniform(0.3, 0.8) * np.abs(b)
    amp = rng.uniform(0.0, 0.14)
    x, y = ctx.xy()
    f = Field(a, ctx.aspect)
    a = f.at(x + amp * ctx.noise("bendx", 3, 3).data, y + amp * ctx.noise("bendy", 3, 3).data)
    ctx.data["water_share"] = float(np.clip(rng.beta(2.0, 4.0) * 0.8, 0.03, 0.55))
    ctx.data["mountain_boost"] = float(rng.uniform(0.6, 1.7))
    return _field(ctx, normalise(a) * 2 - 1 + rng.uniform(0.15, 0.5) * ctx.noise("grain", rng.uniform(4, 7), 4).data)


# -- themes -------------------------------------------------------------------
@lru_cache(maxsize=1)
def parents() -> dict[str, Theme]:
    return {p.stem: Theme.from_dict({"name": p.stem, **json.loads(p.read_text(encoding="utf-8"))})
            for p in sorted(THEME_DIR.glob("*.json"))}


MINGLED = Theme("mingled", "Mingled Lands", "A seeded blend of two or three other themes: a new climate every time.",
                {"plains": 1.0}, palette={"mood": "temperate", "blend": True})
themes.add("mingled", MINGLED, label=MINGLED.label, help=MINGLED.help, mood="temperate", landform_hint=None)


def blended(seed: int) -> Theme:
    """The world's own theme, bred from two or three built-in ones."""
    rng = rng_for(seed, "mingled")
    pool = parents()
    names = [str(n) for n in rng.choice(sorted(pool), int(rng.integers(2, 4)), replace=False)]
    w = np.sort(rng.dirichlet([2.0] * len(names)))[::-1]
    ps = [pool[n] for n in names]
    lead = ps[0]

    def mix(field: str) -> dict[str, float]:
        out: dict[str, float] = {}
        for p, k in zip(ps, w):
            d = getattr(p, field)
            for t, v in d.items():
                out[t] = out.get(t, 0) + float(k) * v / sum(d.values())
        return {t: round(v * float(np.exp(rng.normal(0, 0.22))), 4) for t, v in out.items()}

    def avg(field: str) -> float:
        return float(sum(k * getattr(p, field) for p, k in zip(ps, w)))

    pal = {**lead.palette, "blend": names}
    for key in ("mountains", "rivers"):
        pal[key] = float(sum(k * p.palette.get(key, 1.0) for p, k in zip(ps, w)))
    return replace(MINGLED, terrain=mix("terrain"), water_terrain=mix("water_terrain"), cave_terrain=mix("cave_terrain"),
                   temperature=float(np.clip(avg("temperature") + rng.normal(0, 0.12), -1, 1)),
                   moisture=float(np.clip(avg("moisture") + rng.normal(0, 0.12), -1, 1)),
                   clustering=avg("clustering"), many_sites=avg("many_sites"), large=avg("large"), small=avg("small"),
                   palette=pal, names=lead.names,
                   help="A blend of " + ", ".join(p.label for p in ps) + ".")
