"""Layers for hand-drawn looks: ink on paper, storybook outlines, and the astral chart."""
from __future__ import annotations

import numpy as np

from ..world.model import Border, Terrain as T
from . import stamps as st
from .image_tools import F, mix, rgb, slope, smooth
from .layers import GROUND, _dot, cave_flora, clearance, hamlets, litter, mouths, paint_order, shades, tree_bank, woods


# -- shared --------------------------------------------------------------------

def hatch(sc, step: float, slant: float = 1.0, thick: float = 0.35) -> np.ndarray:
    """Parallel pen strokes that tile across the map. *step* in provinces."""
    ny, nx = max(1, round(sc.h / (step * sc.S))), max(1, round(sc.w * abs(slant) / (step * sc.S)))
    nx = nx if slant > 0 else -nx
    wob = sc.up(sc.coarse_noise("hatch", 0.4, 2)) * F(0.8)
    v = (np.arange(sc.h, dtype=F)[:, None] * F(ny / sc.h) + np.arange(sc.w, dtype=F)[None] * F(nx / sc.w) + wob) % 1
    return smooth(np.abs(v - F(0.5)), thick * 0.5 + 0.12, thick * 0.5 - 0.05)


def ranges(style, sc) -> list:
    """Peaks along mountain walls and across mountain provinces, small ones on passes; hills on highland."""
    if sc.cave:
        return []
    c = style.colours(sc)
    dry = 1 - np.clip(sc.river_near * F(1.4), 0, 1)
    m = sc.massing * dry
    calm = 1 - F(0.55) * sc.calm * (1 - sc.ranges[1])
    out = []
    for name, gap, lo, hi, size, lift in (("minor", 0.150, 0.14, 0.42, 0.150, 0.0), ("major", 0.215, 0.38, 0.62, 0.270, 0.03)):
        x, y = st.scatter(sc, name, gap, smooth(m, lo, hi) * calm, jitter=0.30)
        cold = st.sample(sc.temp_full, x, y) < (0.55 if sc.winter else 0.05 if name == "minor" else 0.35)
        rng = sc.rng("peaks", name)
        bank = [st.peak(size * sc.S * rng.uniform(0.85, 1.15), rng, outline=style.pen, snow=s * rng.uniform(0.8, 1.15))
                for s in (0.0, 0.34 if name == "major" else 0.26) for _ in range(5)]
        out.append((x, y + lift * sc.S, rng.integers(0, 5, len(x)) + 5 * cold,
                    shades(sc, "peak", [c["rock"], c["rock"], c["highland"]], len(x), 0.05) * F(style.peak_lum), bank))
    h = sc.weight(T.HIGHLAND, sigma=0.03) * smooth(sc.edge, 0.02, 0.06) * smooth(-sc.shore, 0.05, 0.09) * (1 - F(0.75) * sc.calm) \
        * (1 - smooth(m, 0.05, 0.2)) * dry
    x, y = st.scatter(sc, "hills", 0.150, h * F(0.92), jitter=0.30)
    rng = sc.rng("hills")
    out.append((x, y, rng.integers(0, 4, len(x)), shades(sc, "hill", [c["highland"]], len(x), 0.05) * F(style.peak_lum),
                [st.hill(0.165 * sc.S * rng.uniform(0.85, 1.15), rng, outline=style.pen * 1.1) for _ in range(4)]))
    return out


def coast_ink(style, sc, img):
    """One confident line round every shore (or cavern wall)."""
    return mix(img, rgb(style.colours(sc)["ink"]), sc.line(np.abs(sc.shore), style.coast_px) * F(0.92))


def dashes(sc, d, px: float, step: float = 0.045) -> np.ndarray:
    """A broken stroke along a distance layer."""
    n, m = max(1, round(sc.h / (step * sc.S))), max(1, round(sc.w / (step * sc.S)))
    y = np.sin(np.arange(sc.h, dtype=F) * F(2 * np.pi * n / sc.h))[:, None]
    x = np.sin(np.arange(sc.w, dtype=F) * F(2 * np.pi * m / sc.w))[None]
    return sc.line(d, px) * smooth(x + y, -0.55, -0.15)


# -- parchment --------------------------------------------------------------------

def paper(style, sc, img):
    """Aged vellum: blotches, foxing and fibre."""
    c = style.colours(sc)
    n, blot = sc.noise("ground", 0.55, 5, gain=0.55), sc.up(sc.coarse_noise("blot", 2.2, 4))
    out = mix(rgb(c["paper"]), rgb(c["paper2"]), np.clip(blot * F(0.9) + n * F(0.35) + F(0.42), 0, 1)[..., None])
    fox = smooth(sc.up(sc.coarse_noise("fox", 0.12, 2)), 0.42, 0.62) * smooth(blot, -0.1, 0.4)
    out = mix(out, rgb(c["paper2"]) * F(0.78), fox * F(0.35))
    return out * (1 + F(0.035) * sc.noise("grain", 0.035, 2) + F(0.03) * n)[..., None]


def washes(style, sc, img):
    """Thin watercolour tints, one per terrain, pooling darker at their edges."""
    c = style.colours(sc)
    pool = (F(0.82) + F(0.30) * np.exp(-(sc.edge / F(0.035)) ** 2) + F(0.30) * sc.noise("ground", 0.55, 5, gain=0.55)) * (1 - sc.sea)
    for ter, (a, _) in GROUND.items():
        if sc.has(ter):
            tint = rgb(c["wash_" + ter.value]) if "wash_" + ter.value in c else mix(rgb(c[a]), F(1.0), F(0.25))
            img = img * (1 + (tint * F(1.25) - 1) * np.clip(sc.weight(ter, sigma=0.018) * pool * F(style.wash), 0, 1)[..., None])
    if sc.winter and not sc.cave:
        img = mix(img, rgb(c["snow"]) * F(0.88), sc.snow * F(0.62) * (1 - sc.sea))
    return img


def ink_sea(style, sc, img):
    """Engraver's water: a cool wash, lines echoing the coast, and wavelets. Underground, cross-hatched rock."""
    c = style.colours(sc)
    d, ink = sc.shore, rgb(c["ink"])
    if sc.cave:
        solid = mix(img * F(0.42), ink, hatch(sc, 0.030) * F(0.65))
        solid = mix(solid, ink, hatch(sc, 0.034, -1.0) * smooth(d, 0.06, 0.16) * F(0.6))
        return mix(img, solid, sc.sea)
    if not sc.is_sea.any():
        return img
    deep = sc.weight(T.DEEP, sigma=0.09)
    water = img * mix(rgb(c["seawash"]), rgb(c["seawash2"]), np.clip(smooth(d, 0.0, 0.55) * F(0.6) + deep * F(0.7), 0, 1)[..., None])
    if sc.has(T.KELP):
        water = mix(water, water * rgb("b9d8a6"), sc.weight(T.KELP, sigma=0.06) * F(0.85))
    if deep.any():
        water = mix(water, ink, hatch(sc, 0.045, 0.6) * smooth(deep, 0.3, 0.8) * F(0.20))
    if sc.has(T.GORGE):
        water = mix(water, ink, smooth(np.abs(sc.noise("gorge", 0.22, 2)), 0.05, 0.015) * sc.weight(T.GORGE) * F(0.42))
    for k, at in enumerate((0.030, 0.058, 0.092, 0.134)):
        water = mix(water, ink, sc.line(np.abs(d - F(at) + F(0.004 * (k + 1)) * sc.noise("swell", 0.6, 4)), 1.5) * F(0.48 - 0.11 * k))
    img = mix(img, water, sc.sea)
    x, y = st.scatter(sc, "waves", 0.17, smooth(d, 0.17, 0.22) * (1 - sc.calm) * smooth(sc.edge, 0.03, 0.06) * F(0.38))
    st.stamp(sc, img, litter(sc, st.wavelet, 0.085, 3, "waves"), x, y, sc.rng("wv").integers(0, 3, len(x)), ink, alpha=0.45)
    if sc.has(T.KELP):
        x, y = st.scatter(sc, "kelp", 0.11, smooth(sc.weight(T.KELP), 0.5, 0.8) * smooth(d, 0.05, 0.09) * (1 - F(0.7) * sc.calm) * F(0.6))
        st.stamp(sc, img, litter(sc, st.kelp, 0.075, 5, "kelp"), x, y, sc.rng("kl").integers(0, 5, len(x)), rgb(c["leaf"][0]) * F(0.75), alpha=0.8)
    return img


def curiosities(style, sc, img):
    """A compass rose and sea serpents, parked in open water away from every province name."""
    if sc.cave or not sc.is_sea.any():
        return img
    room = sc.down(np.minimum(sc.shore, 0.9)) - F(1.1) * sc.down(sc.calm)
    k = sc.h / sc.lh
    c = style.colours(sc)
    for i, (make, size, need) in enumerate([(st.compass, 0.62, 0.30)] + [(st.serpent, 0.50, 0.21)] * max(1, sc.n // 60)):
        y, x = divmod(int(np.argmax(room)), sc.lw)
        if room[y, x] < need:
            continue
        sp = make(size * sc.S, sc.rng("curio", i))
        st.stamp(sc, img, [sp], [x * k], [y * k + 0.44 * sp.alpha.shape[0]], [0], rgb(c["paper"]) * F(0.95), alpha=0.88)
        dy, dx = np.abs(np.arange(sc.lh) - y)[:, None], np.abs(np.arange(sc.lw) - x)[None]
        room[np.hypot(np.minimum(dy, sc.lh - dy), np.minimum(dx, sc.lw - dx)) * k < 2.2 * sc.S] = -9
    return img


def ink_rivers(style, sc, img):
    r = sc.rivers
    if not r.any():
        return img
    c = style.colours(sc)
    halo = np.clip(sc.blur(r, 0.006) * F(2.2), 0, 1)
    img = mix(img, rgb(c["ink"]), np.clip(halo - r * F(0.4), 0, 1) * F(0.8) * (1 - sc.sea))
    return mix(img, rgb(c["ice" if sc.winter else "river"]), smooth(r, 0.55, 1.0) * F(0.95))


def ink_borders(style, sc, img):
    if not sc.world.config.borders:
        return img
    c, d = style.colours(sc), sc.edge
    free = 1 - np.clip(sc.rivers * F(3), 0, 1)
    img = mix(img, rgb(c["border"]), np.exp(-(d / F(0.016)) ** 2) * free * F(0.22) * (1 - sc.sea))
    img = mix(img, rgb(c["border"]), dashes(sc, d, 3.0) * free * F(0.85) * (1 - sc.sea))
    return mix(img, rgb(c["ink"]), dashes(sc, d, 1.8) * F(0.45) * sc.sea)


def ink_roads(style, sc, img):
    if not sc.pairs(Border.ROAD):
        return img
    c, off = style.colours(sc), 1 - sc.sea
    img = mix(img, rgb(c["ink"]), sc.line(sc.roads, 5.2) * F(0.75) * off)
    return mix(img, rgb(c["paper"]), sc.line(sc.roads, 2.6) * off)


def ink_flora(style, sc, img):
    """Everything that stands on the land, outlined and drawn back to front."""
    if sc.cave:
        return cave_flora(style, sc, img)
    c = style.colours(sc)
    clear = clearance(sc)
    gap = smooth(sc.edge, 0.015, 0.035)
    groups = ranges(style, sc)
    x, y = st.scatter(sc, "trees", style.tree * 0.66, woods(sc) * clear * gap)
    if len(x):
        groups.append(tree_bank(style, sc, x, y))
    quiet = 1 - F(0.85) * sc.calm
    if sc.has(T.SWAMP):
        x, y = st.scatter(sc, "reeds", 0.085, sc.weight(T.SWAMP) * clear * gap * quiet * F(0.8))
        groups.append((x, y, sc.rng("r").integers(0, 5, len(x)), rgb(c["reed"]) * F(style.reed_lum), litter(sc, st.reeds, 0.075, 5, "reeds")))
    if sc.has(T.WASTE):
        x, y = st.scatter(sc, "rocks", 0.13, sc.weight(T.WASTE) * clear * gap * quiet * F(0.45))
        groups.append((x, y, sc.rng("k").integers(0, 6, len(x)), rgb(c["waste2"]) * F(1.05), litter(sc, st.rock, 0.062, 6, "rocks", 0.05)))
    if style.scrub:
        w = sc.weight(T.PLAINS, T.FARM) * clear * gap * quiet * smooth(sc.noise("copse", 0.16, 2), 0.30, 0.45)
        x, y = st.scatter(sc, "copse", style.tree * 1.1, w * F(0.5 * style.scrub))
        if len(x):
            groups.append(tree_bank(style, sc, x, y, "copse"))
    groups.append(hamlets(style, sc))
    paint_order(sc, img, groups, rgb(c["snow"]))
    return img


def ink_ground(style, sc, img):
    """Pen texture on bare land: stippled wastes and flooded mires."""
    c, land = style.colours(sc), 1 - sc.sea
    ink = rgb(c["ink"])
    if sc.has(T.WASTE):
        img = mix(img, ink, smooth(sc.dunes, 0.55, 0.78) * sc.weight(T.WASTE) * land * F(0.34) * (1 - F(0.6) * sc.calm))
    if sc.has(T.CAVE_SWAMP):
        n = sc.noise("drips", 0.24, 3) - (1 - sc.weight(T.CAVE_SWAMP)) * F(0.9)
        img = mix(img, img * rgb("7fa9b4"), smooth(n, 0.03, 0.09) * land)
        img = mix(img, ink, smooth(np.abs(n - F(0.05)), 0.03, 0.01) * land * F(0.55))
    if sc.has(T.CAVE_WASTE):
        v = np.abs(sc.noise("cavevein", 0.26, 4))
        img = mix(img, rgb("9c3a1c"), smooth(v, 0.045, 0.015) * sc.weight(T.CAVE_WASTE) * land * (F(0.65) - F(0.4) * sc.calm))
    if sc.has(T.SWAMP):
        pool = sc.swamp_pools * land
        img = mix(img, img * rgb(c["seawash"]) * F(0.92), pool * F(0.9))
        img = mix(img, ink, smooth(np.abs(pool - F(0.5)), 0.42, 0.1) * F(0.40))
    return img


# -- storybook ----------------------------------------------------------------------

def toon_sea(style, sc, img):
    """Flat bands of bright water with a crisp white hem."""
    if sc.cave or not sc.is_sea.any():
        return img
    swell = sc.noise("swell", 0.6, 4)
    c, d = style.colours(sc), sc.shore + F(0.022) * swell
    px = F(1.2 / sc.S)
    water = np.broadcast_to(rgb(c["sea0"]), (sc.h, sc.w, 3)).copy()
    for at, name in ((0.085, "sea1"), (0.26, "sea2")):
        water = mix(water, rgb(c[name]), smooth(d, at - px, at + px))
    if sc.has(T.DEEP):
        water = mix(water, rgb(c["deep"]), smooth(sc.weight(T.DEEP, sigma=0.09) + F(0.12) * swell, 0.50, 0.54))
    if sc.has(T.KELP):
        water = mix(water, rgb(c["kelp"]), smooth(sc.weight(T.KELP, sigma=0.07) + F(0.25) * sc.noise("kelp", 0.2, 2), 0.55, 0.60) * F(0.8))
    if sc.seabed is not None:
        water = water * (1 + (np.round((sc.seabed - 1) * 7) / 7) * F(0.75))[..., None]
    if sc.winter:
        water = mix(water, rgb(c["ice"]) * F(1.1), smooth(F(0.45) * sc.noise("floes", 0.14, 3) - sc.temp_full, 0.33, 0.37) * smooth(d, 0.45, 0.05))
    water = mix(water, rgb(c["foam"]), sc.line(np.abs(sc.shore - F(0.022)), 4.5) * F(0.95))
    water = mix(water, rgb(c["foam"]), sc.line(np.abs(d - F(0.052)), 2.2) * smooth(sc.noise("foam", 0.10, 3), -0.1, 0.05) * F(0.6))
    img = mix(img, rgb(c["sand"]), smooth(sc.shore, -0.05, -0.042) * (1 - F(0.75) * sc.snow))
    img = mix(img, water, sc.sea)
    x, y = st.scatter(sc, "waves", 0.19, smooth(sc.shore, 0.15, 0.2) * (1 - sc.calm) * smooth(sc.edge, 0.03, 0.06) * F(0.42))
    st.stamp(sc, img, litter(sc, st.wavelet, 0.090, 3, "waves"), x, y, sc.rng("wv").integers(0, 3, len(x)), rgb(c["foam"]), alpha=0.55)
    return img


# -- astral ---------------------------------------------------------------------------

def firmament(style, sc, img):
    """Night sky: drifting nebulae and stars. Seas are open sky; land is dark glass."""
    c = style.colours(sc)
    a, b = sc.noise("neb", 1.6, 5, gain=0.58), sc.noise("neb2", 1.1, 5, gain=0.58)
    sky = np.broadcast_to(rgb(c["void"]), (sc.h, sc.w, 3)).copy()
    sky += rgb(c["nebula"]) * (np.clip(a + F(0.18), 0, 1) ** 1.6 * F(0.85))[..., None]
    sky += rgb(c["nebula2"]) * (np.clip(b + F(0.08), 0, 1) ** 1.6 * F(0.80))[..., None]
    sky *= (1 - F(0.55) * smooth(sc.noise("dustlane", 0.7, 4, ridged=True), 0.25, 0.75))[..., None]
    rng = sc.rng("stars")
    hue = mix(rgb("ffe9c9"), rgb("bcd4ff"), smooth(a, -0.2, 0.2)[..., None])
    for count, r, power in ((26, 0.0042, 0.75), (7, 0.0075, 1.0), (1.1, 0.012, 1.25)):
        n = int(count * sc.n)
        ys, xs = (rng.uniform(0, 1, n) * sc.h).astype(int), (rng.uniform(0, 1, n) * sc.w).astype(int)
        dots = np.zeros((sc.h, sc.w), F)
        np.maximum.at(dots, (ys, xs), rng.uniform(0.3, 1, n).astype(F))
        s = max(0.55, r * sc.S)
        glow = sc.blur(dots, s / sc.S) * F(6.28 * s * s)
        sky += hue * (np.clip(glow, 0, 1.3) * F(power) * (1 - F(0.75) * sc.calm))[..., None]
    return sky


ASTRAL = {T.PLAINS: "7de8a0", T.FARM: "f7d765", T.FOREST: "2fd07a", T.HIGHLAND: "f0a45a", T.MOUNTAIN: "ff6fa8", T.SWAMP: "9b7bff",
          T.WASTE: "ff7a4a", T.CAVE: "c9a27a", T.CAVE_FOREST: "57e0c0", T.CAVE_HIGHLAND: "f0a45a", T.CAVE_SWAMP: "4ab8ff", T.CAVE_WASTE: "ff6a3a",
          T.SEA: "4a8cff", T.KELP: "3ae0b0", T.GORGE: "8a9cff", T.DEEP: "5a4adf"}
RUGGED = {T.PLAINS: 0.7, T.FARM: 0.55, T.FOREST: 1.1, T.HIGHLAND: 1.9, T.MOUNTAIN: 1.6, T.SWAMP: 0.8, T.WASTE: 1.3, T.CAVE_HIGHLAND: 1.9}


def contours(style, sc, img):
    """Land as glowing isolines, dense where it is steep, coloured by terrain."""
    solid = 1 - sc.sea
    hue, tot = np.zeros((sc.h, sc.w, 3), F), np.full((sc.h, sc.w), 1e-4, F)
    for t, col in ASTRAL.items():
        if sc.has(t) and not t.is_water:
            w = sc.weight(t, sigma=0.03)
            hue += rgb(col) * w[..., None]
            tot += w
    hue /= tot[..., None]
    img = mix(img, rgb(style.colours(sc)["glass"]) + hue * F(0.115), solid * F(0.86))
    rugged = sc.soft(sc.per_province([RUGGED.get(p.terrain, 1.0) for p in sc.provinces]), 0.10)
    H = sc.blur(sc.height, 0.022) / F(sc.S) + F(0.050) * rugged * sc.noise("iso", 0.42, 2)
    for step, width, power in ((0.0085, 1.1, 0.42), (0.0425, 1.9, 0.62)):
        v = H / F(step)
        gy, gx = slope(v, sc.wrap_y, sc.wrap_x)
        g = np.sqrt(gx * gx + gy * gy) + F(1e-4)
        away = np.abs(v - np.round(v)) / g                    # pixels to the nearest isoline
        line = np.clip(F(max(0.5, width * sc.S / 170) / 2 + 0.5) - away, 0, 1) * smooth(g, 0.55, 0.25)
        img = img + hue * (line * solid * F(power) * (1 - F(0.55) * sc.calm))[..., None]
    if sc.has(T.FOREST):
        x, y = st.scatter(sc, "trees", 0.062, smooth(sc.weight(T.FOREST), 0.5, 0.75) * smooth(-sc.shore, 0.02, 0.04) * smooth(sc.edge, 0.02, 0.04) * F(0.75) * (1 - F(0.6) * sc.calm))
        dots = np.zeros((sc.h, sc.w), F)
        dots[y.astype(int) % sc.h, x.astype(int) % sc.w] = 1
        s = max(0.7, 0.009 * sc.S)
        img = img + rgb(ASTRAL[T.FOREST]) * np.clip(sc.blur(dots, s / sc.S) * F(6.28 * s * s), 0, 1)[..., None] * F(0.95)
    if sc.has(T.FARM):
        w = sc.weight(T.FARM) * (1 - F(0.6) * sc.calm) * solid
        img = img + rgb(ASTRAL[T.FARM]) * ((hatch(sc, 0.060, 1.0, 0.16) + hatch(sc, 0.060, -1.0, 0.16)) * w * F(0.20))[..., None]
    if sc.winter and not sc.cave:
        frost = F(0.10) + F(0.10) * np.clip(sc.noise("grain", 0.035, 2), 0, 1)
        img = img + rgb("cfe6ff") * (sc.snow * solid * frost)[..., None]
    return img


def sea_glyphs(style, sc, img):
    """Tint and texture each water type so it still reads at a glance."""
    if sc.cave or not sc.is_sea.any():
        return img
    for t, power in ((T.SEA, 0.10), (T.KELP, 0.16), (T.GORGE, 0.13), (T.DEEP, 0.0)):
        if not sc.has(t):
            continue
        w, col = sc.weight(t, sigma=0.05) * sc.sea, rgb(ASTRAL[t])
        img = img + col * (w * F(power))[..., None]
        if t is T.DEEP:
            img = img * (1 - F(0.62) * w)[..., None]
        if t is T.KELP:
            img = img + col * (smooth(np.abs(sc.noise("kelpveins", 0.14, 3)), 0.06, 0.0) * w * F(0.42))[..., None]
        if t is T.GORGE:
            img = img + col * (smooth(np.abs((sc.noise("trench", 0.42, 3) * 7) % 1 - F(0.5)), 0.12, 0.02) * w * F(0.30))[..., None]
    return img


def _glow(sc, img, d, col, px, spread, power):
    img = img + rgb(col) * (np.exp(-d / F(spread)) * F(0.32 * power))[..., None]
    return mix(img, np.minimum(rgb(col) * F(0.75) + F(0.30), 1), sc.line(d, px) * F(min(1, 0.9 * power)))


def neon_edges(style, sc, img):
    """Shores, borders, rivers, walls and roads as light."""
    c = style.colours(sc)
    img = _glow(sc, img, np.abs(sc.shore), c["shoreglow"], 2.6, 0.045, 1.0)
    if sc.world.config.borders:
        img = mix(img, rgb(c["borderglow"]), sc.line(sc.edge, 1.7) * F(0.60) * (1 - smooth(sc.rivers, 0.1, 0.3)))
    ks = [] if sc.rocky else sc.pairs(Border.WALL)
    if ks:
        img = _glow(sc, img, sc.distance(sc.pair_mask(ks), 0.3), "ff3f7f", 5.0, 0.035, 0.95)
    if sc.rivers.any():
        img = img + rgb("3fb4ff") * (np.clip(sc.blur(sc.rivers, 0.03) * F(1.6), 0, 1) * F(0.45))[..., None]
        img = mix(img, rgb("a8e2ff"), sc.rivers * F(0.95))
    if sc.pairs(Border.ROAD):
        img = mix(img, rgb("ffe2a8"), dashes(sc, sc.roads, 3.4) * F(0.9) * (1 - sc.sea))
    return img


def star_sites(style, sc, img):
    """Thrones blaze as eight-pointed stars, gates burn as rings, passes glint amber."""
    S, gates = sc.S, mouths(sc)
    for k in sc.pairs(Border.PASS):
        if k in sc.meeting:
            x, y = sc.meeting[k]
            for r, col, a in ((0.030, "ffb23f", 0.35), (0.017, "ffe6b0", 1.0)):
                _dot(sc, img, x, y, r * S, rgb(col), a)
    for p in sc.provinces:
        if not p.throne and p.index not in gates:
            continue
        x, y = sc.site[p.index]
        r = 0.34 * S
        ys, xs = np.arange(int(y - r), int(y + r) + 1), np.arange(int(x - r), int(x + r) + 1)
        ys = ys if sc.wrap_y else ys[(ys >= 0) & (ys < sc.h)]
        xs = xs if sc.wrap_x else xs[(xs >= 0) & (xs < sc.w)]
        dy, dx = ((ys + 0.5 - y) / S)[:, None], ((xs + 0.5 - x) / S)[None]
        rad, ix = np.hypot(dx, dy), np.ix_(ys % sc.h, xs % sc.w)
        if p.throne:
            a, b = (dx + dy) * 0.71, (dx - dy) * 0.71
            ray = sum(np.exp(-np.abs(u) / 0.0065) * np.exp(-np.abs(v) / ln)
                      for u, v, ln in ((dx, dy, 0.115), (dy, dx, 0.115), (a, b, 0.050), (b, a, 0.050)))
            ring = np.exp(-((rad - 0.20) / 0.0065) ** 2) + 0.5 * np.exp(-((rad - 0.225) / 0.004) ** 2)
            img[ix] += rgb("ffd36a") * (np.clip(ray + ring, 0, 1.4) * smooth(rad, 0.34, 0.24) * 0.95)[..., None].astype(F)
        if p.index in gates:
            ring = np.exp(-((np.hypot(dx - 0.20, dy - 0.10) - 0.045) / 0.009) ** 2)
            img[ix] += rgb("7af0ff") * ring[..., None].astype(F)
    return img
