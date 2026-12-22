"""Smooth periodic scalar fields and noise.

World coordinates: x in [0, aspect), y in [0, 1), y pointing DOWN (image order).
A :class:`Field` is a coarse grid that can be sampled at any resolution, so the
logic pass and the full-size painting agree on where everything is.
"""
from __future__ import annotations

import hashlib

import numpy as np
from scipy import ndimage

GRID_H = 256


def rng_for(seed: int, *names: object) -> np.random.Generator:
    """Independent stream per (seed, names): editing one stage never reshuffles another."""
    key = "/".join([str(int(seed)), *map(str, names)]).encode()
    return np.random.default_rng(int.from_bytes(hashlib.blake2b(key, digest_size=8).digest(), "little"))


class Field:
    def __init__(self, data: np.ndarray, aspect: float):
        self.data = np.asarray(data, dtype=np.float32)
        self.aspect = float(aspect)

    @property
    def shape(self) -> tuple[int, int]:
        return self.data.shape

    def at(self, x, y, order: int = 1) -> np.ndarray:
        h, w = self.data.shape
        x, y = np.asarray(x, np.float32), np.asarray(y, np.float32)
        coords = np.stack([np.atleast_1d(y) * h - 0.5, np.atleast_1d(x) * (w / self.aspect) - 0.5])
        return ndimage.map_coordinates(self.data, coords, order=order, mode="grid-wrap").reshape(x.shape)

    def grid(self, h: int, w: int) -> np.ndarray:
        """Resample onto an h x w pixel grid covering the whole map."""
        x, y = pixel_coords(h, w, self.aspect)
        return self.at(x, y)

    def map(self, fn) -> "Field":
        return Field(fn(self.data), self.aspect)

    def blur(self, radius: float) -> "Field":
        return Field(ndimage.gaussian_filter(self.data, radius * self.data.shape[0], mode="wrap"), self.aspect)


def grid_shape(aspect: float, h: int = GRID_H) -> tuple[int, int]:
    return h, int(round(h * aspect))


def pixel_coords(h: int, w: int, aspect: float) -> tuple[np.ndarray, np.ndarray]:
    ys = (np.arange(h, dtype=np.float32) + 0.5) / h
    xs = (np.arange(w, dtype=np.float32) + 0.5) * (aspect / w)
    return np.meshgrid(xs, ys)


def perlin(rng: np.random.Generator, h: int, w: int, fy: int, fx: int) -> np.ndarray:
    """One octave of tileable gradient noise with fy by fx cells, about [-1, 1]."""
    ang = rng.uniform(0, 2 * np.pi, (fy, fx))
    gx, gy = np.cos(ang).astype(np.float32), np.sin(ang).astype(np.float32)
    ys = (np.arange(h, dtype=np.float32) + 0.5) * (fy / h)
    xs = (np.arange(w, dtype=np.float32) + 0.5) * (fx / w)
    y0, x0 = np.floor(ys).astype(int), np.floor(xs).astype(int)
    ty, tx = (ys - y0)[:, None], (xs - x0)[None, :]
    y0, x0 = y0 % fy, x0 % fx
    y1, x1 = (y0 + 1) % fy, (x0 + 1) % fx

    def corner(yi, xi, dy, dx):
        ix = np.ix_(yi, xi)
        return gx[ix] * dx + gy[ix] * dy

    sy, sx = ty**3 * (ty * (ty * 6 - 15) + 10), tx**3 * (tx * (tx * 6 - 15) + 10)
    top = corner(y0, x0, ty, tx) * (1 - sx) + corner(y0, x1, ty, tx - 1) * sx
    bot = corner(y1, x0, ty - 1, tx) * (1 - sx) + corner(y1, x1, ty - 1, tx - 1) * sx
    return (top * (1 - sy) + bot * sy) * 1.5


def fbm_grid(rng, h, w, freq: float, octaves: int = 5, gain: float = 0.5, ridged: bool = False) -> np.ndarray:
    """Fractal noise on a pixel grid. *freq* is cells per map height."""
    out = np.zeros((h, w), np.float32)
    amp = total = 1.0
    total = 0.0
    for _ in range(octaves):
        fy, fx = max(1, round(freq)), max(1, round(freq * w / h))
        if fy * 2 > h:
            break
        n = perlin(rng, h, w, fy, fx)
        out += amp * ((1 - 2 * np.abs(n)) if ridged else n)
        total += amp
        amp *= gain
        freq *= 2
    return out / max(total, 1e-6)


def fbm(rng, aspect: float, freq: float, octaves: int = 5, gain: float = 0.5, ridged: bool = False,
        h: int = GRID_H) -> Field:
    gh, gw = grid_shape(aspect, h)
    return Field(fbm_grid(rng, gh, gw, freq, octaves, gain, ridged), aspect)


def normalise(a: np.ndarray) -> np.ndarray:
    lo, hi = float(a.min()), float(a.max())
    return (a - lo) / (hi - lo) if hi > lo else np.zeros_like(a)
