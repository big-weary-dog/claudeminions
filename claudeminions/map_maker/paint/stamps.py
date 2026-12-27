"""Little procedural drawings (trees, peaks, reeds, towns) and the brush that places them.

A sprite is a grey light map plus coverage, so one drawing can be tinted a
thousand ways. An optional second light map ("cap") takes a fixed colour, for
snow, gold or glowing parts. Sprites stand on their bottom centre.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from .image_tools import F

SS = 5     # supersampling while drawing


@dataclass
class Sprite:
    light: np.ndarray        # HxW, 1 = the tint itself, above 1 brighter
    alpha: np.ndarray        # HxW, 0..1
    cap: np.ndarray | None = None   # HxW, 0..1 share of the cap colour
    foot: float = 0.5        # where along the width the drawing stands


class Pad:
    """Supersampled drawing board with coordinates in units of the sprite's width."""

    def __init__(self, w_px: float, tall: float = 1.0):
        self.w, self.h = max(3, int(np.ceil(w_px))), max(3, int(np.ceil(w_px * tall)))
        self.k = self.w * SS
        size = (self.w * SS, self.h * SS)
        self.light, self.alpha, self.cap = (Image.new("F", size, 0.0) for _ in range(3))
        self.draws = [ImageDraw.Draw(i) for i in (self.light, self.alpha, self.cap)]

    def _p(self, pts):
        return [(x * self.k, y * self.k) for x, y in pts]

    def poly(self, pts, light, alpha=1.0, cap=0.0):
        for d, v in zip(self.draws, (light, alpha, cap)):
            if v is not None:
                d.polygon(self._p(pts), fill=float(v))

    def disc(self, x, y, r, light, alpha=1.0, cap=0.0, ry=None):
        ry = r if ry is None else ry
        box = [((x - r) * self.k, (y - ry) * self.k), ((x + r) * self.k, (y + ry) * self.k)]
        for d, v in zip(self.draws, (light, alpha, cap)):
            if v is not None:
                d.ellipse(box, fill=float(v))

    def stroke(self, pts, width, light, alpha=1.0, cap=0.0):
        for d, v in zip(self.draws, (light, alpha, cap)):
            if v is not None:
                d.line(self._p(pts), fill=float(v), width=max(1, int(width * self.k)), joint="curve")

    def done(self, soften: float = 0.0) -> Sprite:
        a = np.asarray(self.alpha, F)
        l, c = np.asarray(self.light, F) * a, np.asarray(self.cap, F) * a
        shrink = lambda m: m.reshape(self.h, SS, self.w, SS).mean((1, 3))
        a, l, c = shrink(a), shrink(l), shrink(c)
        if soften:
            blurred = [np.asarray(Image.fromarray(m).filter(ImageFilter.GaussianBlur(soften)), F) for m in (a, l, c)]
            a, l, c = blurred
        s = np.maximum(a, 1e-4)
        return Sprite(l / s, a, c / s if c.any() else None)


# -- drawings ---------------------------------------------------------------

def broadleaf(px, rng, outline=0.0) -> Sprite:
    p = Pad(px, 1.12)
    p.stroke([(0.5, 0.7), (0.5, 1.08)], 0.09, 0.34)
    blobs = [(0.5 + 0.23 * np.cos(a) * rng.uniform(0.7, 1.1), 0.50 + 0.20 * np.sin(a), rng.uniform(0.19, 0.26))
             for a in np.linspace(0, 2 * np.pi, 7)[:-1] + rng.uniform(0, 1)] + [(0.5, 0.45, 0.27)]
    blobs.sort(key=lambda b: b[1])
    if outline:
        for x, y, r in blobs:
            p.disc(x, y, r + outline, 0.16)
    for x, y, r in blobs:
        p.disc(x, y, r, 0.56)
    for x, y, r in blobs:
        p.disc(x - 0.035, y - 0.045, r * 0.80, 0.82)
    for x, y, r in blobs[:5]:
        p.disc(x - 0.08, y - 0.09, r * 0.48, 1.12)
    p.disc(0.40, 0.30, 0.09, 1.38)
    return p.done()


def conifer(px, rng, outline=0.0) -> Sprite:
    p = Pad(px * 0.80, 1.75)
    p.stroke([(0.5, 1.5), (0.5, 1.72)], 0.10, 0.32)
    tiers = 4
    if outline:
        p.poly([(0.5, 0.0), (0.98, 1.60), (0.02, 1.60)], 0.16)
    for i in range(tiers):
        top, bot = 0.05 + 0.33 * i, 0.62 + 0.33 * i
        half = 0.20 + 0.075 * i + rng.uniform(-0.02, 0.02)
        p.poly([(0.5, top), (0.5 + half, bot), (0.5, bot - 0.05), (0.5 - half, bot)], 0.52)
        p.poly([(0.5, top), (0.52, bot - 0.07), (0.5 - half, bot)], 0.98)
        p.poly([(0.5, top), (0.5 - half * 0.45, bot - 0.16), (0.5 - half, bot)], 1.28)
    return p.done()


def snowy(sprite: Sprite, amount: float = 0.85) -> Sprite:
    """The same tree under snow: whatever faces the light turns white."""
    cap = np.clip((sprite.light - 0.70) / 0.35, 0, 1) * F(amount)
    return Sprite(sprite.light, sprite.alpha, cap, sprite.foot)


def palm(px, rng, outline=0.0) -> Sprite:
    p = Pad(px, 1.15)
    lean = rng.uniform(-0.10, 0.10)
    top = (0.5 + lean, 0.42)
    p.stroke([(0.5, 1.12), (0.5 + lean * 0.4, 0.75), top], 0.07, 0.50)
    for a in np.linspace(-0.35, np.pi + 0.35, 8):
        ex, ey = top[0] + 0.44 * np.cos(a), top[1] - 0.30 * np.sin(a) + 0.13
        mx, my = top[0] + 0.25 * np.cos(a), top[1] - 0.30 * np.sin(a) - 0.05
        p.stroke([top, (mx, my), (ex, ey)], 0.085, 0.72 if np.cos(a) > 0.1 else 1.15)
    p.disc(top[0], top[1], 0.07, 1.25)
    return p.done()


def bare_tree(px, rng, outline=0.0) -> Sprite:
    p = Pad(px, 1.2)
    p.stroke([(0.5, 1.18), (0.48, 0.65)], 0.09, 0.7)
    for a in (-1.0, -0.5, 0.1, 0.6, 1.05):
        a += rng.uniform(-0.15, 0.15)
        ln = rng.uniform(0.34, 0.52)
        x, y = 0.48 + ln * np.sin(a), 0.65 - ln * np.cos(a)
        p.stroke([(0.48, 0.70), ((0.48 + x) / 2 + 0.03, (0.70 + y) / 2), (x, y)], 0.055, 0.8)
        p.stroke([((0.48 + x) / 2, (0.70 + y) / 2), (x + 0.12 * np.sign(a or 1), y + 0.09)], 0.035, 0.95)
    return p.done()


def reeds(px, rng, outline=0.0) -> Sprite:
    p = Pad(px, 1.0)
    for i in range(6):
        x = 0.16 + 0.135 * i + rng.uniform(-0.03, 0.03)
        t = rng.uniform(-0.12, 0.12)
        top = rng.uniform(0.08, 0.35)
        p.stroke([(x, 0.98), (x + t * 0.4, 0.6), (x + t, top)], 0.05, rng.uniform(0.75, 1.25))
        if i % 2:
            p.stroke([(x + t, top), (x + t * 0.9, top + 0.20)], 0.085, 0.45)
    return p.done()


def rock(px, rng, outline=0.0) -> Sprite:
    p = Pad(px, 0.8)
    top = (rng.uniform(0.38, 0.58), rng.uniform(0.04, 0.18))
    l, r = (0.06, 0.74), (0.94, 0.72)
    mid = (0.55, 0.78)
    if outline:
        p.poly([(top[0], top[1] - outline), (0.0, 0.78), (1.0, 0.78)], 0.18)
    p.poly([l, (0.22, 0.28), top, (0.80, 0.33), r, mid], 0.55)
    p.poly([l, (0.22, 0.28), top, (0.50, 0.42), mid], 1.05)
    p.poly([(0.22, 0.28), top, (0.50, 0.42)], 1.32)
    return p.done()


def peak(px, rng, outline=0.03, snow=0.0, strokes=5) -> Sprite:
    """A storybook mountain: lit left face, shaded right face, ragged edges."""
    p = Pad(px, 0.95)
    tx = rng.uniform(0.42, 0.58)
    n = 7

    def side(x0, x1, y1):
        t = np.linspace(0, 1, n)
        x = x0 + (x1 - x0) * t ** 1.08 + np.r_[0, rng.uniform(-0.022, 0.022, n - 2), 0]
        y = 0.05 + (y1 - 0.05) * t + np.r_[0, rng.uniform(-0.028, 0.028, n - 2), 0]
        return list(zip(x, y))

    left, right = side(tx, 0.03, 0.92), side(tx, 0.97, 0.90)
    crease = side(tx, tx + rng.uniform(-0.02, 0.14), 0.93)
    p.poly(left + right[::-1], 0.60)
    p.poly(left + crease[::-1], 1.10)
    for _ in range(strokes):
        t = rng.uniform(0.25, 0.85)
        x, y = tx + (0.85 - tx) * t * rng.uniform(0.3, 0.9), 0.05 + 0.85 * t
        p.stroke([(x, y - 0.12), (x + 0.05, y + 0.05)], 0.016, 0.40)
        x = tx - tx * t * rng.uniform(0.3, 0.85)
        p.stroke([(x, y - 0.10), (x - 0.05, y + 0.05)], 0.014, 0.86)
    if snow > 0:
        cut = 0.05 + 0.87 * snow
        tooth = lambda a, b: [(a + (b - a) * u, cut + (0.09 if k % 2 else -0.03) * snow * 1.6) for k, u in enumerate(np.linspace(0, 1, 7))]
        fl, fr = tx + (0.03 - tx) * snow, tx + (0.97 - tx) * snow
        p.poly([(tx, 0.05)] + tooth(fl, fr), None, None, 1.0)
    if outline:
        p.stroke(left, outline, 0.15)
        p.stroke(right, outline * 1.3, 0.12)
    s = p.done()
    return s


def mushroom(px, rng, outline=0.0) -> Sprite:
    p = Pad(px, 1.1)
    for x, h, r in ((0.5, 0.75, 0.33), (0.20, 0.45, 0.17), (0.82, 0.38, 0.15)):
        y = 1.05 - h
        p.stroke([(x, 1.05), (x, y)], r * 0.36, 0.75)
        p.disc(x, y, r, 0.62, cap=0.75, ry=r * 0.62)
        p.disc(x - r * 0.15, y - r * 0.12, r * 0.70, 1.0, cap=0.95, ry=r * 0.38)
        p.disc(x - r * 0.30, y - r * 0.2, r * 0.22, 1.6, cap=0.35, ry=r * 0.13)
    return p.done()


def crystal(px, rng, outline=0.0) -> Sprite:
    p = Pad(px, 1.15)
    for x, lean, h, w in ((0.30, -0.16, 0.62, 0.10), (0.72, 0.18, 0.55, 0.10), (0.5, 0.02, 1.0, 0.14)):
        top = (x + lean, 1.10 - h)
        p.poly([(x - w, 1.08), (x - w + lean * 0.8, 1.10 - h * 0.78), top, (x + w + lean * 0.8, 1.10 - h * 0.78), (x + w, 1.08)], 0.60, cap=0.85)
        p.poly([(x - w, 1.08), (x - w + lean * 0.8, 1.10 - h * 0.78), top, (x, 1.08)], 1.25, cap=0.75)
    return p.done()


def stalagmite(px, rng, outline=0.0) -> Sprite:
    p = Pad(px, 1.15)
    for x, h, w in ((0.27, 0.62, 0.13), (0.77, 0.52, 0.12), (0.5, 1.0, 0.17)):
        x += rng.uniform(-0.04, 0.04)
        p.poly([(x - w, 1.1), (x + 0.01, 1.12 - h), (x + w, 1.1)], 0.55)
        p.poly([(x - w, 1.1), (x + 0.01, 1.12 - h), (x + w * 0.1, 1.1)], 1.2)
    return p.done()


def stone_ring(px, rng, outline=0.012) -> Sprite:
    """Throne site: a worn dais in a ring of standing stones. Open in the middle, where the game draws its own."""
    p = Pad(px, 0.72)
    p.disc(0.5, 0.40, 0.47, 0.42, 0.42, ry=0.28)
    p.disc(0.5, 0.40, 0.36, 0.95, 0.50, cap=0.30, ry=0.205)
    p.disc(0.5, 0.40, 0.31, 0.62, 0.46, ry=0.175)
    p.disc(0.5, 0.40, 0.15, 0.95, 0.42, cap=0.4, ry=0.085)
    p.disc(0.5, 0.40, 0.115, 0.55, 0.42, ry=0.065)

    def stone(x, y, h, w=0.042):
        p.poly([(x - w - outline, y + outline), (x - w - outline * 0.5, y - h - outline),
                (x + w, y - h - outline), (x + w + outline, y + outline)], 0.15)
        p.poly([(x - w, y), (x - w * 0.8, y - h), (x + w * 0.8, y - h * 0.94), (x + w, y)], 0.60)
        p.poly([(x - w, y), (x - w * 0.8, y - h), (x, y - h), (x, y)], 1.12, cap=0.25)

    for a in sorted(np.linspace(0, 2 * np.pi, 10)[:-1] + 0.2, key=np.sin):
        stone(0.5 + 0.44 * np.cos(a), 0.42 + 0.25 * np.sin(a), rng.uniform(0.13, 0.19))
    return p.done()

def cottage(px, rng, outline=0.05) -> Sprite:
    p = Pad(px, 0.95)
    p.poly([(0.04, 0.94), (0.04, 0.48), (0.24, 0.02), (0.84, 0.02), (0.98, 0.48), (0.98, 0.94)], 0.16)
    p.poly([(0.10, 0.88), (0.10, 0.48), (0.42, 0.48), (0.42, 0.88)], 1.15)
    p.poly([(0.42, 0.88), (0.42, 0.48), (0.92, 0.48), (0.92, 0.88)], 0.74)
    p.poly([(0.06, 0.52), (0.26, 0.08), (0.44, 0.52)], 1.0, cap=0.6)
    p.poly([(0.26, 0.08), (0.80, 0.08), (0.97, 0.52), (0.44, 0.52)], 0.92, cap=1.0)
    p.poly([(0.19, 0.88), (0.19, 0.64), (0.32, 0.64), (0.32, 0.88)], 0.25)
    return p.done()


def cave_mouth(px, rng, outline=0.02) -> Sprite:
    p = Pad(px, 0.75)
    p.poly([(0.02, 0.72), (0.14, 0.34), (0.34, 0.12), (0.56, 0.05), (0.80, 0.22), (0.98, 0.72)], 0.20)
    p.poly([(0.06, 0.70), (0.17, 0.36), (0.35, 0.16), (0.55, 0.09), (0.77, 0.25), (0.94, 0.70)], 0.70)
    p.poly([(0.06, 0.70), (0.17, 0.36), (0.35, 0.16), (0.55, 0.09), (0.46, 0.34), (0.26, 0.70)], 1.15)
    p.disc(0.54, 0.56, 0.21, 0.10, ry=0.27)
    p.poly([(0.33, 0.71), (0.33, 0.56), (0.75, 0.56), (0.75, 0.71)], 0.10)
    return p.done()


def kelp(px, rng, outline=0.0) -> Sprite:
    p = Pad(px, 1.3)
    for x0 in (0.25, 0.5, 0.75):
        ph, h = rng.uniform(0, 6), rng.uniform(0.75, 1.2)
        pts = [(x0 + 0.10 * np.sin(ph + 5 * t) * t, 1.28 - h * t) for t in np.linspace(0, 1, 9)]
        p.stroke(pts, 0.075, 0.8)
        p.stroke([(x - 0.02, y) for x, y in pts[3:]], 0.035, 1.35)
    return p.done()


def hill(px, rng, outline=0.03) -> Sprite:
    """A round hill drawn with one bold line and a few hatches on its dark side."""
    p = Pad(px, 0.55)
    a = np.linspace(np.pi, 0, 15)
    lump = rng.uniform(0.92, 1.05)
    dome = [(0.5 + 0.46 * np.cos(t), 0.50 - 0.40 * lump * np.sin(t) ** 0.8) for t in a]
    p.poly(dome, 1.0)
    p.poly([(0.56, 0.12), *dome[8:], (0.62, 0.50)], 0.80)
    for k in range(4):
        x = 0.62 + 0.075 * k
        p.stroke([(x, 0.18 + 0.055 * k), (x + 0.05, 0.36 + 0.03 * k)], 0.018, 0.30)
    if outline:
        p.stroke(dome, outline, 0.14)
    return p.done()


def wavelet(px, rng, outline=0.0) -> Sprite:
    p = Pad(px, 0.32)
    t = np.linspace(0, 1, 15)
    p.stroke(list(zip(0.06 + 0.88 * t, 0.17 + 0.09 * np.sin(t * 2 * np.pi * 1.5))), 0.055, 1.0, 0.95)
    return p.done()


def serpent(px, rng, outline=0.0) -> Sprite:
    """Here be monsters: three coils, a head and a tail above the waves."""
    p = Pad(px, 0.55)
    for x, r in ((0.40, 0.115), (0.62, 0.095), (0.80, 0.070)):
        t = np.linspace(np.pi, 0, 14)
        for w, v in ((0.070, 0.16), (0.042, 1.0)):
            p.stroke([(x + r * np.cos(a), 0.47 - r * 1.75 * np.sin(a)) for a in t], w, v)
    neck = [(0.22, 0.47), (0.20, 0.33), (0.225, 0.20), (0.19, 0.11), (0.12, 0.10)]
    for w, v in ((0.080, 0.16), (0.050, 1.0)):
        p.stroke(neck, w, v)
    p.poly([(0.20, 0.03), (0.06, 0.10), (0.03, 0.155), (0.12, 0.165), (0.21, 0.15)], 0.16)
    p.poly([(0.185, 0.055), (0.08, 0.108), (0.075, 0.135), (0.18, 0.135)], 1.0)
    p.disc(0.145, 0.092, 0.012, 0.1)
    for w, v in ((0.05, 0.16), (0.026, 1.0)):
        p.stroke([(0.90, 0.47), (0.93, 0.34), (0.975, 0.28)], w, v)
    for x in np.linspace(0.05, 0.95, 7):
        p.stroke([(x - 0.05, 0.50), (x, 0.475), (x + 0.05, 0.50)], 0.016, 0.16)
    return p.done()


def compass(px, rng, outline=0.0) -> Sprite:
    p = Pad(px, 1.0)
    for r, w in ((0.36, 0.012), (0.33, 0.006), (0.16, 0.008)):
        t = np.linspace(0, 2 * np.pi, 60)
        p.stroke(list(zip(0.5 + r * np.cos(t), 0.5 + r * np.sin(t))), w, 0.16)
    for k, (ln, wd) in [(i, (0.27, 0.05)) for i in range(1, 8, 2)] + [(i, (0.48, 0.075)) for i in range(0, 8, 2)]:
        a = k * np.pi / 4
        tip = (0.5 + ln * np.sin(a), 0.5 - ln * np.cos(a))
        side = (wd * np.cos(a), wd * np.sin(a))
        b = (0.5 + wd * np.sin(a), 0.5 - wd * np.cos(a))
        p.poly([tip, (b[0] + side[0], b[1] + side[1]), (0.5, 0.5)], 0.16)
        p.poly([tip, (b[0] - side[0], b[1] - side[1]), (0.5, 0.5)], 1.0)
        p.stroke([tip, (b[0] - side[0], b[1] - side[1]), (0.5, 0.5)], 0.008, 0.16)
    return p.done()

# -- placing ------------------------------------------------------------------

def scatter(scene, name: str, gap: float, accept: np.ndarray, jitter: float = 0.42) -> tuple[np.ndarray, np.ndarray]:
    """Jittered grid points about *gap* provinces apart, kept with probability accept[y, x]."""
    ny, nx = max(1, round(scene.h / (gap * scene.S * 0.87))), max(1, round(scene.w / (gap * scene.S)))
    rng = scene.rng("scatter", name)
    gy, gx = np.mgrid[0:ny, 0:nx].astype(F)
    gx = gx + 0.5 * (gy % 2)
    y = (gy + 0.5 + rng.uniform(-jitter, jitter, gy.shape)) / ny * scene.h
    x = (gx + 0.25 + rng.uniform(-jitter, jitter, gx.shape)) / nx * scene.w
    roll = rng.random(gx.shape)
    y, x, roll = y.ravel() % scene.h, x.ravel() % scene.w, roll.ravel()
    a = accept[np.minimum(y.astype(int), scene.h - 1), np.minimum(x.astype(int), scene.w - 1)]
    ok = roll < a
    y, x = y[ok], x[ok]
    order = np.argsort(y, kind="stable")
    return x[order], y[order]


def sample(a: np.ndarray, x, y) -> np.ndarray:
    return a[np.minimum(np.asarray(y).astype(int), a.shape[0] - 1), np.minimum(np.asarray(x).astype(int), a.shape[1] - 1)]


def shadows(scene, img: np.ndarray, x, y, r: float, strength: float, color=(0.05, 0.07, 0.10)) -> None:
    """One soft pass of contact shadows under a crowd of stamps. *r* in provinces."""
    if not len(x):
        return
    dots = np.zeros((scene.h, scene.w), F)
    o = 0.35 * r * scene.S
    yy = (np.asarray(y) + o * 0.3).astype(int) % scene.h
    xx = (np.asarray(x) + o).astype(int) % scene.w
    np.add.at(dots, (yy, xx), 1)
    s = 0.42 * r * scene.S
    a = np.clip(scene.blur(dots, 0.42 * r) * F(2 * np.pi * s * s * 0.9), 0, 1) * F(strength)
    img += (np.asarray(color, F) - img) * a[..., None]


def stamp(scene, img: np.ndarray, sprites: list[Sprite], x, y, which, tint, cap=(0.95, 0.97, 1.0), alpha=1.0) -> None:
    """Draw sprites back to front. *tint* is (n, 3) or one colour."""
    H, W = scene.h, scene.w
    tint = np.broadcast_to(np.asarray(tint, F), (len(x), 3))
    cap = np.asarray(cap, F)
    for i in range(len(x)):
        s = sprites[which[i]]
        h, w = s.alpha.shape
        x0, y0 = int(round(x[i] - w * s.foot)), int(round(y[i] - h * 0.93))
        col = s.light[..., None] * tint[i]
        if s.cap is not None:
            c = s.cap[..., None]
            col = col * (1 - c) + cap * (np.minimum(s.light, 1.35)[..., None] * F(0.35) + F(0.62)) * c
        a = s.alpha[..., None] * F(alpha)
        if x0 >= 0 and y0 >= 0 and x0 + w <= W and y0 + h <= H:
            v = img[y0:y0 + h, x0:x0 + w]
            v += (col - v) * a
            continue
        ys, xs = np.arange(y0, y0 + h), np.arange(x0, x0 + w)
        ky = np.ones(h, bool) if scene.wrap_y else (ys >= 0) & (ys < H)
        kx = np.ones(w, bool) if scene.wrap_x else (xs >= 0) & (xs < W)
        if ky.any() and kx.any():
            ix = np.ix_(ys[ky] % H, xs[kx] % W)
            sub = np.ix_(ky, kx)
            v = img[ix]
            img[ix] = v + (col[sub] - v) * a[sub]
