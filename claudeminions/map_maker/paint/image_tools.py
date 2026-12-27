"""Array tools for painting: resampling, noise, distances, all wrap-aware."""
from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from scipy import ndimage

F = np.float32
POOL = ThreadPoolExecutor(4, thread_name_prefix="paint")


def tiled(fn, *args):
    """``fn(*args)`` worked out in four bands at once for big images. Only for per-pixel functions.

    Runs plainly inside a pool thread, where waiting for the same pool could lock up.
    """
    big = [a.shape for a in args if isinstance(a, np.ndarray) and a.ndim >= 2]
    h = max((s[0] for s in big), default=0)
    if h < 64 or max(int(np.prod(s)) for s in big) < 300_000 or threading.current_thread().name.startswith("paint"):
        return fn(*args)
    cuts = [h * k // 4 for k in range(5)]

    def part(k):
        return fn(*[a[cuts[k]:cuts[k + 1]] if isinstance(a, np.ndarray) and a.ndim >= 2 and a.shape[0] == h else a for a in args])

    return np.concatenate(list(POOL.map(part, range(4))))


def smooth(x, lo, hi):
    """Smoothstep from 0 at lo to 1 at hi (lo may exceed hi)."""
    return tiled(_smooth, x, lo, hi)


def _smooth(x, lo, hi):
    t = np.clip((x - lo) / (hi - lo), 0, 1)
    return t * t * (3 - 2 * t)


def mix(a, b, t):
    """Blend images or scalars; t may be HxW against HxWx3."""
    if isinstance(t, np.ndarray) and t.ndim == 2 and np.ndim(a) == 3:
        t = t[..., None]
    elif isinstance(t, np.ndarray) and t.ndim == 2 and np.ndim(b) in (1, 3):
        t = t[..., None]
    return tiled(_mix, a, b, t)


def _mix(a, b, t):
    return a + (b - a) * t


def rgb(c) -> np.ndarray:
    if isinstance(c, str):
        c = c.lstrip("#")
        c = [int(c[i:i + 2], 16) for i in (0, 2, 4)]
    return np.asarray(c, F) / F(255)


def _axis(n: int, m: int, wrap: bool):
    p = (np.arange(n) + 0.5) * (m / n) - 0.5
    i = np.floor(p).astype(int)
    t = (p - i).astype(F)
    if wrap:
        return i % m, (i + 1) % m, t
    return np.clip(i, 0, m - 1), np.clip(i + 1, 0, m - 1), t


def resize(a: np.ndarray, h: int, w: int, wrap_y=True, wrap_x=True) -> np.ndarray:
    """Bilinear resample. Seamless on wrapped axes."""
    if a.shape[:2] == (h, w):
        return a.astype(F, copy=False)
    a = a.astype(F, copy=False)
    y0, y1, ty = _axis(h, a.shape[0], wrap_y)
    x0, x1, tx = _axis(w, a.shape[1], wrap_x)
    ty = ty.reshape(-1, *([1] * (a.ndim - 1)))
    tx = tx.reshape(1, -1, *([1] * (a.ndim - 2)))
    r = a[y0]
    r += (a[y1] - r) * ty
    out = r[:, x0]
    out += (r[:, x1] - out) * tx
    return out


def perlin(rng, h: int, w: int, fy: int, fx: int) -> np.ndarray:
    """Tileable gradient noise, about [-1, 1]. Interpolates along x per lattice row, then
    along y, so each pixel costs two row blends instead of four corner lookups."""
    ang = rng.uniform(0, 2 * np.pi, (fy, fx))
    gx, gy = np.cos(ang).astype(F), np.sin(ang).astype(F)
    ys = (np.arange(h, dtype=F) + F(0.5)) * F(fy / h)
    xs = (np.arange(w, dtype=F) + F(0.5)) * F(fx / w)
    y0, x0 = np.floor(ys).astype(int), np.floor(xs).astype(int)
    ty, tx = (ys - y0)[:, None], xs - x0
    y0, x0 = y0 % fy, x0 % fx
    x1 = (x0 + 1) % fx
    ease = lambda t: t * t * t * (t * (t * 6 - 15) + 10)
    sx, sy = ease(tx), ease(ty)
    along = gx[:, x0] * ((1 - sx) * tx) + gx[:, x1] * (sx * (tx - 1))
    level = gy[:, x0] * (1 - sx) + gy[:, x1] * sx
    y1 = (y0 + 1) % fy
    top = level[y0]
    top *= ty
    top += along[y0]
    bot = level[y1]
    bot *= ty - 1
    bot += along[y1]
    bot -= top
    bot *= sy
    top += bot
    top *= F(1.5)
    return top


def noise(rng, h: int, w: int, freq: float, octaves: int = 4, gain: float = 0.5, ridged: bool = False) -> np.ndarray:
    """Tileable fractal noise, about [-1, 1]. Coarse octaves are computed small and enlarged."""
    out = np.zeros((h, w), F)
    amp, total = 1.0, 0.0
    for _ in range(octaves):
        fy, fx = max(1, round(freq)), max(1, round(freq * w / h))
        seed = int(rng.integers(2**62))
        if fy * 3.4 > h:                    # finer than the pixels can show
            break
        s = max(1, int(h / fy / 5))
        n = perlin(np.random.default_rng(seed), max(2 * fy, h // s), max(2 * fx, w // s), fy, fx)
        if ridged:
            n = 1 - 2 * np.abs(n)
        out += F(amp) * resize(n, h, w)
        total += amp
        amp *= gain
        freq *= 2
    return out / F(max(total, 1e-6))


def blur(a: np.ndarray, sigma: float, modes) -> np.ndarray:
    if sigma <= 0.3:
        return a.astype(F, copy=False)
    a = a.astype(F, copy=False)
    if a.ndim == 3:
        return np.stack([ndimage.gaussian_filter(a[..., k], sigma, mode=modes, truncate=3) for k in range(a.shape[2])], -1)
    return ndimage.gaussian_filter(a, sigma, mode=modes, truncate=3)


def distance(mask: np.ndarray, reach: float, wrap_y: bool, wrap_x: bool) -> np.ndarray:
    """Pixels to the nearest True in mask, valid up to *reach*, across wrapped edges."""
    h, w = mask.shape
    if not mask.any():
        return np.full((h, w), reach * 4, F)
    py = min(h, int(reach) + 2) if wrap_y else 0
    px = min(w, int(reach) + 2) if wrap_x else 0
    m = np.pad(mask, ((py, py), (px, px)), mode="wrap") if py or px else mask
    d = ndimage.distance_transform_edt(~m).astype(F)
    return d[py:py + h, px:px + w]


def slope(H: np.ndarray, wrap_y: bool, wrap_x: bool) -> tuple[np.ndarray, np.ndarray]:
    gy = (np.roll(H, -1, 0) - np.roll(H, 1, 0)) * F(0.5)
    gx = (np.roll(H, -1, 1) - np.roll(H, 1, 1)) * F(0.5)
    if not wrap_y:
        gy[0] = gy[-1] = 0
    if not wrap_x:
        gx[:, 0] = gx[:, -1] = 0
    return gy, gx


def shift(a: np.ndarray, dy: int, dx: int, wrap_y: bool, wrap_x: bool) -> np.ndarray:
    out = np.roll(a, (dy, dx), (0, 1))
    if not wrap_y and dy:
        out[:dy] = 0 if dy > 0 else out[:dy]
    if not wrap_x and dx:
        out[:, :dx] = 0 if dx > 0 else out[:, :dx]
    return out


def gullies(H: np.ndarray, mask: np.ndarray, cell: float, strength: float, rng, wrap_y: bool, wrap_x: bool,
            octaves: int = 4) -> np.ndarray:
    """Erosion detail: creases that run down the slopes of H, about [-1, 1], zero off *mask*.

    Each octave sums little cosine waves, one per grid cell, turned so their
    crests follow the fall line and bent by the octave before.
    """
    h, w = H.shape
    out = np.zeros((h, w), F)
    ys, xs = np.nonzero(mask)
    if not len(ys):
        return out
    gy, gx = slope(H, wrap_y, wrap_x)
    gy, gx = gy[ys, xs], gx[ys, xs]
    grids = []
    for _ in range(octaves):
        if cell < 2.6:
            break
        ny, nx = max(2, round(h / cell)), max(2, round(w / cell))
        grids.append((ny, nx, rng.uniform(-0.42, 0.42, (2, ny, nx)).astype(F)))
        cell *= 0.5
    cuts = np.array_split(np.arange(len(ys)), 8)
    parts = POOL.map(lambda c: _gully_part(ys[c], xs[c], gy[c], gx[c], h, w, strength, grids), cuts)
    out[ys, xs] = np.concatenate(list(parts))
    return out


def _gully_part(ys, xs, gy, gx, h, w, strength, grids) -> np.ndarray:
    s = np.sqrt(gy * gy + gx * gx) + F(1e-6)
    m = np.minimum(s * strength, 1) * F(1.25) / s
    dy0, dx0 = gx * m, -gy * m             # across the slope, in waves per cell
    ey, ex, eh = np.zeros_like(s), np.zeros_like(s), np.zeros_like(s)
    amp, total = 1.0, 0.0
    fys, fxs, tau = ys.astype(F) + F(0.5), xs.astype(F) + F(0.5), F(2 * np.pi)
    for ny, nx, jit in grids:
        py, px = fys * F(ny / h), fxs * F(nx / w)
        cy, cx = np.floor(py).astype(np.int32), np.floor(px).astype(np.int32)
        ry, rx = py - cy - F(0.5), px - cx - F(0.5)
        dy, dx = dy0 - ex * F(0.45), dx0 + ey * F(0.45)
        sh, sy, sx, wt = (np.zeros_like(s) for _ in range(4))
        for oy in (-1, 0, 1):
            jy = (cy + oy) % ny
            for ox in (-1, 0, 1):
                jx = (cx + ox) % nx
                qy, qx = ry - oy - jit[0][jy, jx], rx - ox - jit[1][jy, jx]
                g = np.exp(-2.6 * (qy * qy + qx * qx))
                ph = (qy * dy + qx * dx) * tau
                sh += np.cos(ph) * g
                sn = np.sin(ph) * g
                sy -= sn * dy
                sx -= sn * dx
                wt += g
        eh += F(amp) * sh / wt
        ey += F(amp) * sy / wt
        ex += F(amp) * sx / wt
        total += amp
        amp *= 0.52
    return eh / F(total) if total else eh


def cast_shadow(H: np.ndarray, wrap_y: bool, wrap_x: bool, rise: float = 0.75, steps: int = 16,
                reach: float = 170.0) -> np.ndarray:
    """0..1 darkness thrown to the lower right by tall ground (light from the upper left)."""
    h, w = H.shape
    s = 2 if min(h, w) > 400 else 1
    small = H[::s, ::s] if s > 1 else H
    top = np.full_like(small, -1e9)
    k = 1
    for _ in range(steps):
        d = max(1, int(k))
        moved = np.roll(small, (d, d), (0, 1))
        if not wrap_y:
            moved[:d] = -1e9
        if not wrap_x:
            moved[:, :d] = -1e9
        top = np.maximum(top, moved - F(d * s * 1.414 * rise))
        k = k * 1.22 + 0.7
    sh = np.clip((top - small) / (0.05 * reach), 0, 1)
    sh = ndimage.gaussian_filter(sh, 0.9, mode=("wrap" if wrap_y else "nearest", "wrap" if wrap_x else "nearest"))
    return resize(sh, h, w, wrap_y, wrap_x)
