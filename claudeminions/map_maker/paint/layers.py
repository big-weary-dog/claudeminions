"""Painting layers. Each is ``layer(style, scene, img) -> img`` on a float RGB image,
so a style is mostly a list of these plus colours. All of them read shared shapes
from the scene and leave geometry alone.
"""
from __future__ import annotations

import numpy as np

from ..world.model import Border, Terrain as T
from . import stamps as st
from .image_tools import F, mix, rgb, smooth


# -- land -------------------------------------------------------------------

GROUND = {T.PLAINS: ("grass", "grass2"), T.FARM: ("grass", "grass2"), T.FOREST: ("forest", "forest"),
          T.HIGHLAND: ("highland", "highland2"), T.MOUNTAIN: ("highland2", "rock"), T.SWAMP: ("swamp", "swamp2"),
          T.WASTE: ("waste", "waste2"), T.CAVE: ("cave", "cave2"), T.CAVE_FOREST: ("cave_forest", "cave_forest"),
          T.CAVE_HIGHLAND: ("cave_highland", "cave2"), T.CAVE_SWAMP: ("cave_swamp", "cave_swamp"),
          T.CAVE_WASTE: ("cave_waste", "cave_waste")}


def ground(style, sc, img):
    """Every province's base colour, melted together where biomes meet."""
    c = style.colours(sc)
    t = np.clip(sc.noise("ground", 0.55, 5, gain=0.55) * F(0.9) + F(0.5), 0, 1)[..., None]
    out, total = np.zeros((sc.h, sc.w, 3), F), np.full((sc.h, sc.w), 1e-4, F)
    for ter, (a, b) in GROUND.items():
        if sc.has(ter):
            w = sc.weight(ter)
            col = mix(rgb(c[a]), rgb(c[b]), t)
            if ter is T.WASTE and "ember" not in c:        # sand where it is warm, ash and gravel where it is cold
                col = mix(mix(rgb(c["ash"]), rgb(c["ash2"]), t), col, smooth(sc.temp_full, -0.45, 0.10)[..., None])
            out += col * w[..., None]
            total += w
    out /= total[..., None]
    out[total < 0.02] = rgb(c["cave" if sc.cave else "grass"])
    # a whisper of difference between neighbours helps the eye tell provinces apart
    tone = sc.soft(sc.per_province(1 + sc.rng("tone").normal(0, 0.035, sc.n)), 0.02)
    out *= (tone * (1 + F(0.045) * sc.noise("grain", 0.035, 2)))[..., None]
    if not sc.cave:      # hot country yellows, cold country greys
        t = sc.temp_full
        land = sc.weight(T.PLAINS, T.FARM, T.FOREST, T.HIGHLAND)
        out = mix(out, out * rgb("ffe9b0") * F(1.04), smooth(t, 0.35, 0.95) * land * F(0.55))
        out = mix(out, mix(out.mean(-1, keepdims=True), out, F(0.55)) * rgb("eaf2ff"), smooth(t, -0.25, -0.8) * F(0.7))
    return out


def farmland(style, sc, img):
    """Patchwork fields: a rotated, wobbling grid per province with furrows and hedges."""
    if not sc.has(T.FARM):
        return img
    c = style.colours(sc)
    w = sc.weight(T.FARM, sigma=0.02)
    mask = smooth(w + F(0.45) * sc.noise("fieldedge", 0.20, 3), 0.52, 0.62) * (1 - sc.river_near) * smooth(-sc.shore, 0.035, 0.07)
    ys, xs = np.nonzero(mask > 0.01)
    if not len(ys):
        return img
    own = sc.biome[ys, xs]
    ang = sc.rng("fields").uniform(0, np.pi, sc.n).astype(F)[own]
    dx, dy = xs + F(0.5) - sc.site[own, 0].astype(F), ys + F(0.5) - sc.site[own, 1].astype(F)
    if sc.wrap_x:
        dx -= sc.w * np.round(dx / sc.w)
    if sc.wrap_y:
        dy -= sc.h * np.round(dy / sc.h)
    S = F(sc.S)
    wx = sc.up(sc.coarse_noise("fieldwarp", 0.5, 2))[ys, xs] * F(0.10)
    u = (dx * np.cos(ang) + dy * np.sin(ang)) / S + wx
    v = (-dx * np.sin(ang) + dy * np.cos(ang)) / S - wx
    col = np.floor(u / F(0.135))
    v = v + (np.sin(col * F(12.9898) + own) * F(0.05))
    row = np.floor(v / F(0.085))
    hsh = np.modf(np.abs(np.sin(col * F(127.1) + row * F(311.7) + own * F(74.7))) * F(43758.5))[0]
    crops = np.stack([rgb(x) for x in c["farm"]])
    color = crops[np.minimum((hsh * len(crops)).astype(int), len(crops) - 1)]
    fallow = np.modf(hsh * 53)[0] < 0.17                        # some fields rest under grass
    color = np.where(fallow[:, None], rgb(c["grass"]) * F(0.97), color)
    fu, fv = u / F(0.135) - col, v / F(0.085) - row
    along = np.modf(hsh * 17)[0] > 0.5
    furrow = np.sin(np.where(along, v, u) * F(2 * np.pi / 0.0125)) if sc.S > 110 else 0
    color = color * (1 + F(0.075) * furrow + F(0.10) * (np.modf(hsh * 91)[0] - F(0.5)))[..., None]
    hedge = np.minimum(np.minimum(fu, 1 - fu) * F(0.135), np.minimum(fv, 1 - fv) * F(0.085)) * S
    k = np.clip(F(max(0.9, sc.S / 105)) - hedge, 0, 1) * (F(0.45) + F(0.50) * (np.modf(np.abs(np.sin(col * F(3.7) + row * F(9.1))) * 41)[0] > 0.45))
    color = color + (rgb(c["hedge"]) - color) * k[:, None]
    img[ys, xs] += (color - img[ys, xs]) * mask[ys, xs][:, None]
    return img


def mountains(style, sc, img):
    """Bare rock where the ground climbs, with snow on the summits."""
    if sc.cave:
        return img
    c, p, H = style.colours(sc), sc.peaks, sc.height / F(sc.S)
    hills = sc.weight(T.HIGHLAND)
    if hills.any():
        crag = smooth(H + F(0.02) * sc.noise("crag", 0.07, 3), 0.052, 0.085) * hills
        img = mix(img, rgb(c["rock"]), crag * F(0.65))
    if not p.any():
        return img
    rough = sc.noise("rock", 0.06, 3)
    rocky = smooth(p + F(0.16) * rough + F(1.1) * (H - F(0.10)), 0.12, 0.42)
    face = mix(rgb(c["rock2"]), rgb(c["rock"]), np.clip(H * F(3.4) + rough * F(0.35) + F(0.05), 0, 1)[..., None])
    img = mix(img, face, rocky)
    cap = smooth(H + F(0.035) * rough - F(0.10) * np.clip(sc.temp_full, -0.8, 0.8), 0.235, 0.275) * rocky
    return mix(img, rgb(c["snow"]) * F(1.02), cap)


def swamp(style, sc, img):
    if not sc.has(T.SWAMP):
        return img
    c = style.colours(sc)
    pool = sc.swamp_pools * (1 - sc.sea)
    img = mix(img, img * F(0.72), smooth(pool, 0.02, 0.4) * (1 - pool))
    gleam = np.clip(sc.noise("gleam", 0.09, 3) * F(1.6), 0, 1)
    water = mix(rgb(c["pool"]), rgb(c["pool"]) * F(1.9), gleam[..., None] * F(0.55))
    return mix(img, water, pool * F(0.93))


def embers(style, sc, img):
    """Lava veins in wasteland when the palette defines an ember colour."""
    c = style.colours(sc)
    if "ember" not in c or not sc.has(T.WASTE):
        return img
    vein = np.abs(sc.noise("veins", 0.22, 4))
    patch = smooth(sc.noise("veinpatch", 0.5, 2), -0.05, 0.3) * sc.weight(T.WASTE) * (1 - sc.sea)
    img = img + rgb(c["ember"]) * (np.clip(1 - vein * F(3.4), 0, 1) ** 2 * patch * F(0.40))[..., None]
    return mix(img, rgb(c["ember"]) * F(1.15) + F(0.08), np.clip(1 - vein * F(9), 0, 1) * patch)


def snowfall(style, sc, img):
    if sc.cave or not sc.snow.any():
        return img
    s, c = sc.snow, style.colours(sc)
    patchy = np.clip(s * F(1.25) + (F(0.35) * sc.noise("drift", 0.12, 3) - F(0.12)) * (1 - s), 0, 1)
    if sc.has(T.SWAMP):
        patchy = patchy * (1 - F(0.6) * sc.swamp_pools)
    shade = F(0.93) + F(0.07) * np.clip(sc.noise("ground", 0.55, 5, gain=0.55) + F(0.5), 0, 1)
    return mix(img, rgb(c["snow"]) * shade[..., None], patchy * F(0.90))


def sunlight(style, sc, img):
    """Light the land: warm in the sun, cool in the shade."""
    lit = 1 + (sc.light - 1) * F(style.relief)
    if not sc.cave and sc.peaks.any():       # meadows at a mountain's foot should not glare
        lit = np.minimum(lit, F(1.08) + F(0.6) * smooth(sc.peaks, 0.12, 0.45) + F(0.25) * sc.weight(T.HIGHLAND, T.WASTE))
    warm, cool = rgb(style.sun), rgb(style.shade)
    t = np.clip(lit - F(0.35), 0, 1)[..., None]
    return img * lit[..., None] * (cool + (warm - cool) * t)


# -- water ----------------------------------------------------------------------

def sea(style, sc, img):
    """Shallows to abyss, with kelp, drowned mountains, foam and a wet beach."""
    if sc.cave or not sc.is_sea.any():
        return img
    c = style.colours(sc)
    d = sc.shore
    n = sc.noise("swell", 0.6, 4)
    beach = smooth(d, -0.055, -0.012) * (1 - smooth(sc.peaks, 0.1, 0.3)) * (1 - F(0.75) * sc.snow)
    img = mix(img, rgb(c["sand"]) * (F(0.98) + F(0.05) * n)[..., None], beach * F(0.88))
    img = img * (1 - F(0.22) * smooth(d, -0.022, 0.0))[..., None]
    dd = d + F(0.05) * n
    water = mix(rgb(c["sea0"]), rgb(c["sea1"]), smooth(dd, 0.0, 0.17)[..., None])
    water = mix(water, rgb(c["sea2"]), smooth(dd, 0.12, 0.62))
    if sc.has(T.GORGE):
        water = mix(water, rgb(c["gorge"]), sc.weight(T.GORGE, sigma=0.11) * F(0.6) * smooth(d, 0.02, 0.12))
    if sc.has(T.DEEP):
        dp = np.clip(sc.weight(T.DEEP, sigma=0.13) * F(1.2) + F(0.25) * n, 0, 1)
        water = mix(water, rgb(c["deep"]), dp * smooth(d, 0.0, 0.10) * F(0.95))
    if sc.has(T.KELP):
        k = sc.weight(T.KELP, sigma=0.12) + F(0.16) * sc.noise("kelp", 0.16, 4) + F(0.22) * n
        water = mix(water, rgb(c["kelp"]), smooth(k, 0.38, 0.86) * smooth(d, 0.02, 0.07) * F(0.72))
    if sc.seabed is not None:
        water = water * (1 + (sc.seabed - 1) * F(0.8))[..., None]
    ripple = sc.noise("ripple", 0.05, 3)
    water = water * (1 + F(0.045) * n + F(0.03) * ripple)[..., None]
    if style.foam:
        fr = d + F(0.007) * sc.noise("foam", 0.10, 3)
        lap = np.exp(-((fr - F(0.010)) / F(0.0075)) ** 2) * F(0.85)
        lap += np.exp(-((fr - F(0.045)) / F(0.0065)) ** 2) * F(0.34) * smooth(n + F(0.4) * ripple, -0.25, 0.25)
        lap += np.exp(-((fr - F(0.085)) / F(0.006)) ** 2) * F(0.18) * smooth(n, -0.05, 0.3)
        water = mix(water, rgb(c["foam"]), np.clip(lap, 0, 1) * F(style.foam))
    if sc.winter:
        floe = smooth(F(0.45) * sc.noise("floes", 0.14, 4) - sc.temp_full, 0.32, 0.42) * smooth(d, 0.55, 0.05)
        crack = smooth(np.abs(sc.noise("icecrack", 0.09, 3)), 0.0, 0.05)
        water = mix(water, rgb(c["ice"]) * F(1.12), floe * (F(0.45) + F(0.45) * crack))
    return mix(img, water, sc.sea)


def rivers(style, sc, img):
    r = sc.rivers
    if not r.any():
        return img
    c = style.colours(sc)
    near = np.clip(sc.river_near - r, 0, 1)
    img = mix(img, img * rgb(c["leaf"][0]) * F(1.7), near * F(0.34))                       # lush banks
    img = mix(img, img * F(0.55), np.clip(sc.blur(r, 0.010) * F(1.7) - r, 0, 1) * F(0.65))   # shaded edge
    core = smooth(sc.blur(r, 0.012), 0.45, 0.95)
    out = smooth(sc.shore, -0.22, 0.0)
    col = mix(rgb(c["river"]) * F(1.10), mix(rgb(c["river"]) * F(0.72), rgb(c["sea0"]), out[..., None]), core)
    col = col * (1 + F(0.12) * sc.noise("ripple", 0.05, 3))[..., None]
    if sc.winter:
        col = mix(col, rgb(c["ice"]), sc.snow * F(0.8))
    img = mix(img, col, r)
    return mix(img, rgb(c["foam"]), smooth(r, 0.90, 1.0) * smooth(sc.noise("glint", 0.05, 2), 0.25, 0.5) * F(0.35))


def roads(style, sc, img):
    if not sc.pairs(Border.ROAD):
        return img
    c, d, off = style.colours(sc), sc.roads, 1 - sc.sea
    img = mix(img, rgb(c["border"]), sc.line(d, 7.5) * F(0.32) * off)
    dirt = rgb(c["road"]) * (1 + F(0.09) * sc.noise("grain", 0.035, 2))[..., None]
    return mix(img, dirt, sc.line(d, 4.4) * F(0.92) * off)


def borders(style, sc, img):
    """Province edges: a pale stroke in a soft dark bed; none where a river already marks it."""
    if not sc.world.config.borders:
        return img
    c, d, sea = style.colours(sc), sc.edge, sc.sea
    free = 1 - np.clip(sc.rivers * F(3), 0, 1)
    img = mix(img, rgb(c["border"]), np.exp(-(d / F(0.022)) ** 2) * free * F(0.42 * style.border) * (1 - sea))
    img = mix(img, rgb(c["borderline"]), sc.line(d, 2.0) * free * F(min(1, 0.55 * style.border)) * (1 - sea))
    return mix(img, rgb(c["seaborder"]), sc.line(d, 1.8) * F(0.40 * style.border) * sea)


def pass_marks(style, sc, img):
    """A dotted trail across every pass and planks across every bridge."""
    c, S = style.colours(sc), sc.S
    for kind in (Border.PASS, Border.BRIDGE):
        for k in sc.pairs(kind):
            if k not in sc.meeting:
                continue
            x, y = sc.meeting[k]
            dx, dy = sc.delta(sc.site[k[0]], sc.site[k[1]])
            ln = np.hypot(dx, dy) + 1e-6
            ux, uy = dx / ln, dy / ln
            if kind is Border.PASS:
                for rad, col, al in ((0.0135, c["border"], 0.75), (0.0095, c["pass"], 1.0)):
                    for t in np.linspace(-0.17, 0.17, 7):
                        bend = 0.018 * np.sin(t * 32)
                        _dot(sc, img, x + (ux * t - uy * bend) * S, y + (uy * t + ux * bend) * S, rad * S, rgb(col), al)
            else:
                _bar(sc, img, x, y, ux, uy, 0.075 * S, 0.026 * S, rgb(c["border"]), 0.9)
                _bar(sc, img, x, y, ux, uy, 0.069 * S, 0.018 * S, rgb(c["road"]) * F(0.92), 1.0)
    return img


def _window(sc, x, y, r):
    ys, xs = np.arange(int(y - r) - 1, int(y + r) + 3), np.arange(int(x - r) - 1, int(x + r) + 3)
    if not sc.wrap_y:
        ys = ys[(ys >= 0) & (ys < sc.h)]
    if not sc.wrap_x:
        xs = xs[(xs >= 0) & (xs < sc.w)]
    return ys, xs, np.ix_(ys % sc.h, xs % sc.w)


def _dot(sc, img, x, y, r, color, alpha):
    ys, xs, ix = _window(sc, x, y, r)
    a = np.clip(r + 0.5 - np.hypot(ys[:, None] + 0.5 - y, xs[None] + 0.5 - x), 0, 1) * alpha
    img[ix] += (color - img[ix]) * a[..., None].astype(F)


def _bar(sc, img, x, y, ux, uy, half_len, half_wid, color, alpha):
    ys, xs, ix = _window(sc, x, y, half_len + half_wid)
    dx, dy = xs[None] + 0.5 - x, ys[:, None] + 0.5 - y
    a = np.clip(half_len + 0.5 - np.abs(dx * ux + dy * uy), 0, 1) * np.clip(half_wid + 0.5 - np.abs(-dx * uy + dy * ux), 0, 1)
    img[ix] += (color - img[ix]) * (a * alpha)[..., None].astype(F)


# -- things that stand up ---------------------------------------------------------

def clearance(sc) -> np.ndarray:
    """Where plants may grow: off roads, rivers, beaches and crags, with a clearing at special sites."""
    a = smooth(-sc.shore, 0.035, 0.06) * (1 - np.clip(sc.river_near * F(1.6), 0, 1)) * (1 - smooth(sc.massing, 0.16, 0.34))
    if sc.pairs(Border.ROAD):
        a = a * smooth(sc.roads, 0.02, 0.04)
    for p in sc.provinces:
        if p.start is not None or p.throne:
            x, y = sc.site[p.index]
            r = 0.20 * sc.S
            ys, xs, ix = _window(sc, x, y, r)
            a[ix] *= np.clip((np.hypot(xs[None] - x, (ys[:, None] - y) * 1.3) - r * 0.75) / (r * 0.25), 0, 1).astype(F)
    return a


def shades(sc, name, colours, n, spread=0.09):
    rng = sc.rng("tint", name)
    base = np.stack([rgb(x) for x in colours])[rng.integers(0, len(colours), n)]
    return base * rng.normal(1, spread, (n, 1)).astype(F)


def litter(sc, make, size, count, name, outline=0.0):
    rng = sc.rng("sprite", name)
    px = max(3.0, size * sc.S)
    return [make(px * rng.uniform(0.82, 1.2), rng, outline=outline) for _ in range(count)]


def paint_order(sc, img, groups, cap):
    """Merge several crowds (x, y, which, tint, sprites) and draw them all back to front."""
    groups = [g for g in groups if len(g[0])]
    if not groups:
        return
    bank, xs, ys, wh, ti = [], [], [], [], []
    for x, y, which, tint, sprites in groups:
        xs.append(x), ys.append(y), wh.append(np.asarray(which) + len(bank)), ti.append(np.broadcast_to(tint, (len(x), 3)))
        bank += sprites
    x, y, w, t = (np.concatenate(v) for v in (xs, ys, wh, ti))
    o = np.argsort(y, kind="stable")
    st.stamp(sc, img, bank, x[o], y[o], w[o], t[o], cap=cap)


def woods(sc) -> np.ndarray:
    """Tree cover of forest provinces: dense hearts, ragged edges that spill over a little, glades, room at the site."""
    glade = sc.noise("glade", 0.32, 3)
    w = sc.weight(T.FOREST, sigma=0.05)
    heart = F(0.62) + F(0.38) * smooth(sc.edge + F(0.06) * glade, 0.02, 0.13)
    holes = 1 - F(0.85) * smooth(sc.noise("clearing", 0.24, 2), 0.40, 0.52)
    return smooth(w + F(0.42) * glade, 0.40, 0.62) * heart * holes * (1 - F(0.50) * sc.calm)


def tree_bank(style, sc, x, y, name="trees"):
    """Species, tint, size and snow for trees at the given points, as a paintable crowd."""
    c, rng, n, nv = style.colours(sc), sc.rng("species", name), len(x), 8
    hills = sc.weight(T.HIGHLAND, T.MOUNTAIN)
    t = st.sample(sc.temp_full, x, y) + 0.10 * rng.normal(size=n) - 0.35 * st.sample(hills, x, y)
    dead = rng.random(n) < style.dead + 0.5 * (st.sample(sc.weight(T.SWAMP), x, y) > 0.3)
    hot = (t > 0.42) & (rng.random(n) < 0.75)
    kind = np.where(dead, 3, np.where(t < style.conifer_line, 1, np.where(hot, 2, 0)))
    bank = []
    for make, key, k in ((st.broadleaf, "leaf", 1.0), (st.conifer, "needle", 1.0), (st.palm, "palm", 1.05), (st.bare_tree, "bare", 1.0)):
        r = sc.rng("sprite", key)
        bank += [make(max(3.0, style.tree * k * f * sc.S), r, outline=style.outline) for f in np.linspace(0.68, 1.28, nv)]
    # big old trees in the depths, saplings at the fringe
    rank = np.clip(rng.normal(0.5, 0.24, n) + 0.9 * (st.sample(sc.edge, x, y) - 0.10), 0, 0.999)
    which = kind * nv + (rank * nv).astype(int)
    sets = np.stack([shades(sc, k, col, n) for k, col in (("leaf", c["leaf"]), ("needle", c["needle"]), ("palm", c["palm"]),
                                                         ("bare", ["8a7a66", "75695c"]))])
    tint = sets[kind, np.arange(n)]
    stand = 1 + F(0.30) * st.sample(sc.noise("stand", 0.20, 2), x, y)            # light and dark stands
    # crowns pick up the lay of the land, and darken under the province name
    tint = tint * (stand * (0.80 + 0.20 * st.sample(sc.light, x, y) - 0.14 * st.sample(sc.calm, x, y)))[:, None]
    snow = st.sample(sc.snow, x, y) > rng.uniform(0.25, 0.6, n)
    return x, y, which + len(bank) * snow, tint, bank + [st.snowy(s) for s in bank]


def flora(style, sc, img):
    """Trees by climate, reeds in the mire, scrub on the plains, stones on the hills."""
    if sc.cave:
        return cave_flora(style, sc, img)
    c = style.colours(sc)
    clear = clearance(sc)
    glade = sc.noise("glade", 0.32, 3)
    size = style.tree
    dens = woods(sc)
    hills, plains = sc.weight(T.HIGHLAND, T.MOUNTAIN), sc.weight(T.PLAINS, T.FARM)
    copse = smooth(sc.noise("copse", 0.16, 2), 0.36, 0.46) * plains * F(0.55 * style.scrub)
    loose = np.maximum(copse, hills * smooth(glade, 0.12, 0.4) * F(0.40 * style.scrub)) * (1 - F(0.9) * sc.calm)
    dens = np.maximum(dens, loose) * clear
    edge_gap = smooth(sc.edge, 0.012, 0.028)
    x, y = st.scatter(sc, "trees", size * 0.60, dens * edge_gap)
    out: list = []
    if style.tufts:
        tx, ty = st.scatter(sc, "tufts", 0.050, plains * clear * smooth(sc.noise("tuft", 0.20, 3), -0.10, 0.28) * F(0.62 * style.tufts)
                            * (1 - sc.weight(T.FARM)) * (1 - F(0.8) * sc.snow) * (1 - F(0.6) * sc.calm) * edge_gap)
        out.append((tx, ty, sc.rng("tf").integers(0, 5, len(tx)), shades(sc, "tuft", [c["leaf"][0], c["hedge"], c["grass2"]], len(tx)) * F(0.95),
                    litter(sc, st.reeds, 0.034, 5, "tufts")))
    if len(x):
        out.append(tree_bank(style, sc, x, y))
        st.shadows(sc, img, x, y, size, 0.50)
    out.append(hamlets(style, sc))
    if sc.has(T.SWAMP):
        w = sc.weight(T.SWAMP) * clear * (1 - F(0.8) * sc.calm)
        x, y = st.scatter(sc, "reeds", 0.050, np.clip(w * smooth(glade, -0.35, 0.25) * F(0.75), 0, 1) * edge_gap)
        out.append((x, y, sc.rng("r").integers(0, 5, len(x)), shades(sc, "reed", [c["reed"], c["swamp2"]], len(x)),
                    litter(sc, st.reeds, 0.052, 5, "reeds")))
        x, y = st.scatter(sc, "snags", 0.14, w * F(0.40) * edge_gap)
        out.append((x, y, sc.rng("s").integers(0, 4, len(x)), shades(sc, "snag", ["6b6253", "857a66"], len(x)),
                    litter(sc, st.bare_tree, 0.095, 4, "snags")))
    stony = np.maximum(hills * F(0.45), sc.weight(T.WASTE) * F(0.22)) * clear * edge_gap * (1 - F(0.8) * sc.calm)
    if stony.any():
        x, y = st.scatter(sc, "rocks", 0.115, stony)
        out.append((x, y, sc.rng("k").integers(0, 6, len(x)), shades(sc, "rock", [c["rock"], c["rock2"]], len(x)),
                    litter(sc, st.rock, 0.052, 6, "rocks", style.outline)))
    paint_order(sc, img, out, rgb(c["snow"]))
    if sc.has(T.KELP):
        w = smooth(sc.weight(T.KELP), 0.4, 0.8) * smooth(sc.shore, 0.05, 0.09) * edge_gap * (1 - F(0.7) * sc.calm)
        x, y = st.scatter(sc, "kelp", 0.095, w * F(0.62))
        st.stamp(sc, img, litter(sc, st.kelp, 0.080, 5, "kelp"), x, y, sc.rng("kl").integers(0, 5, len(x)),
                 shades(sc, "kelp", c["kelpleaf"], len(x)), alpha=0.58)
    return img


def mouths(sc) -> set[int]:
    """Provinces on this plane with a gate to another."""
    return {g.prov_a if g.plane_a == sc.plane_index else g.prov_b for g in sc.world.gates
            if sc.plane_index in (g.plane_a, g.plane_b)}


def hamlets(style, sc):
    """Clusters of cottages in farm country and wherever a road comes to an end."""
    c, rng = style.colours(sc), sc.rng("hamlets")
    ends: dict[int, int] = {}
    for a, b in sc.pairs(Border.ROAD):
        ends[a], ends[b] = ends.get(a, 0) + 1, ends.get(b, 0) + 1
    xs, ys = [], []
    for p in sc.provinces:
        lone = ends.get(p.index) == 1 and p.start is None and not p.throne and p.terrain is not T.MOUNTAIN
        if p.is_water or not (p.terrain is T.FARM or lone):
            continue
        a = rng.uniform(0, 2 * np.pi)
        r = 0.0 if lone else 0.27
        cx, cy = sc.site[p.index] + np.array([np.cos(a), np.sin(a) * 0.9]) * r * sc.S + np.array([0, 0.13 * sc.S * lone])
        for _ in range(int(rng.integers(4, 8))):
            x, y = (cx + rng.normal(0, 0.055) * sc.S) % sc.w, (cy + rng.normal(0, 0.036) * sc.S) % sc.h
            iy, ix = int(y) % sc.h, int(x) % sc.w
            if sc.shore[iy, ix] < -0.05 and sc.river_near[iy, ix] < 0.4 and sc.edge[iy, ix] > 0.03:
                xs.append(x), ys.append(y)
    n = len(xs)
    return (np.array(xs), np.array(ys), rng.integers(0, 4, n), np.broadcast_to(rgb(c["stone"]), (n, 3)),
            [_roofed(st.cottage(0.046 * sc.S * rng.uniform(0.9, 1.15), rng), rgb(c["roof"]), rgb(c["stone"])) for _ in range(4)])


def _roofed(sprite, roof, wall):
    """Bake a coloured roof in by darkening, since a crowd shares one cap colour (snow)."""
    lum = lambda v: float(v @ np.array([0.30, 0.59, 0.11], F))
    k = sprite.cap if sprite.cap is not None else 0
    sprite.light = sprite.light * (1 - k + k * F(min(1, 1.5 * lum(roof) / max(lum(wall), 0.05))))
    sprite.cap = None
    return sprite


def landmarks(style, sc, img):
    """Stone rings at throne sites and cave mouths beside gates. Forts and temples are the game's to draw."""
    c, rng, S = style.colours(sc), sc.rng("landmarks"), sc.S
    gates, items = mouths(sc), []
    for p in sc.provinces:
        x, y = sc.site[p.index]
        if p.throne:
            items.append((x, y + 0.15 * S, st.stone_ring(0.40 * S * style.landmark, rng), rgb(c["stone"]) * F(0.92), rgb(c["gold"])))
        if p.index in gates:
            items.append((x + 0.21 * S, y + 0.12 * S, st.cave_mouth(0.14 * S * style.landmark, rng), rgb(c["rock"]), rgb(c["gold"])))
    for x, y, sprite, tint, cap in sorted(items, key=lambda i: i[1]):
        st.stamp(sc, img, [sprite], [x], [y], [0], tint, cap=cap)
    return img


# -- underworld -------------------------------------------------------------------

def caverns(style, sc, img):
    """Rock mass between lit chambers. Walls tower over the floor and throw it into shade."""
    if not sc.cave:
        return img
    c = style.colours(sc)
    d = sc.shore                       # positive inside solid rock
    n = sc.noise("strata", 0.35, 5)
    rock = mix(rgb(c["wall"]), rgb(c["wall2"]), np.clip(n + F(0.45) - smooth(d, 0.0, 0.45) * F(0.5), 0, 1)[..., None])
    bands = np.sin(sc.noise("bedding", 0.9, 3) * F(26) + d * F(5))        # beds of sediment, lost in the dark further in
    rock = rock * (sc.cliff * (1 + F(0.17) * bands) * (F(1.30) - F(0.55) * smooth(d, 0.03, 0.40)))[..., None]
    rock = mix(rock, rgb(c["wall2"]) * F(1.9), np.exp(-((d - F(0.018)) / F(0.016)) ** 2) * F(0.55))
    floor = img * (F(0.42) + F(0.70) * smooth(-d, 0.0, 0.17))[..., None]
    if sc.has(T.CAVE_SWAMP):
        w = sc.weight(T.CAVE_SWAMP)
        n2 = sc.noise("drips", 0.24, 3) - (1 - w) * F(0.9)
        pool = smooth(n2, 0.03, 0.09)
        depth = smooth(n2, 0.03, 0.42)
        glow = smooth(n2, -0.12, 0.05) * (1 - pool)
        floor = floor + rgb(c["drip"]) * (glow * F(0.16))[..., None]
        water = mix(rgb(c["drip"]) * F(0.88), rgb(c["drip"]) * F(0.24), depth[..., None])
        floor = mix(floor, water, pool * F(0.92))
    if sc.has(T.CAVE_WASTE):
        w, v = sc.weight(T.CAVE_WASTE) * (1 - F(0.72) * sc.calm), np.abs(sc.noise("cavevein", 0.26, 4))
        v = v + F(0.12) * smooth(sc.noise("swell", 0.6, 4), 0.05, -0.25)
        hot = rgb(c["crystal"][0])
        floor = floor + hot * (np.clip(1 - v * F(3.2), 0, 1) ** 2 * w * F(0.30))[..., None]
        floor = mix(floor, hot * F(1.1) + F(0.10), np.clip(1 - v * F(14), 0, 1) * w)
    return mix(floor, rock, sc.sea)


def cave_flora(style, sc, img):
    c = style.colours(sc)
    clear = smooth(-sc.shore, 0.04, 0.09) * smooth(sc.edge, 0.012, 0.03) * (1 - F(0.75) * sc.calm)
    groups, glow = [], np.zeros((sc.h, sc.w, 3), F)
    crowds = (("fungi", T.CAVE_FOREST, 0.095, 0.80, st.mushroom, 0.085, c["fungus"], True, "b9b0a4"),
              ("crystals", T.CAVE_WASTE, 0.13, 0.60, st.crystal, 0.125, c["crystal"], True, "8a5a50"),
              ("spikes", T.CAVE_HIGHLAND, 0.105, 0.62, st.stalagmite, 0.080, ["ffffff"], False, c["cave_highland"]),
              ("boulders", T.CAVE, 0.15, 0.35, st.rock, 0.052, ["ffffff"], False, c["cave"]))
    for name, terrain, gap, dens, make, size, colours, glows, tint in crowds:
        if not sc.has(terrain):
            continue
        clump = smooth(sc.noise(name, 0.22, 2), -0.25, 0.25)
        x, y = st.scatter(sc, name, gap, sc.weight(terrain) * clear * clump * F(dens))
        rng = sc.rng(name)
        pick = rng.integers(0, len(colours), len(x))
        for i, col in enumerate(colours):
            sel = pick == i
            if not sel.any():
                continue
            groups.append((y[sel], x[sel], rng.integers(0, 4, int(sel.sum())), rgb(tint), litter(sc, make, size, 4, f"{name}{i}"), rgb(col)))
            if glows:
                dots = np.zeros((sc.h, sc.w), F)
                np.add.at(dots, (y[sel].astype(int) % sc.h, x[sel].astype(int) % sc.w), 1)
                halo = sc.blur(dots, 0.055) * F((0.055 * sc.S) ** 2 * 6.28)
                glow += rgb(col) * np.clip(halo * F(0.55), 0, 1.1)[..., None]
    img = img + glow * F(style.glow) * (F(0.35) + F(0.65) * (1 - sc.sea))[..., None]
    for y, x, which, tint, bank, cap in groups:
        st.stamp(sc, img, bank, x, y, which, tint, cap=cap)
    return img


def lamplight(style, sc, img):
    """Pools of warm light in every inhabited cavern, brightest at capitals and thrones."""
    if not sc.cave:
        return img
    dots, q = np.zeros((sc.lh, sc.lw), F), sc.lh / sc.h
    for p in sc.provinces:
        if p.passable:
            x, y = sc.site[p.index]
            dots[int(y * q) % sc.lh, int(x * q) % sc.lw] += 1.5 if p.start is not None else 1.2 if p.throne else 0.6
    pool = sc.soft(dots, 0.24) * F(6.28 * (0.24 * sc.S * q) ** 2)
    return img * (F(0.80) + rgb(style.colours(sc)["cavelight"]) * (pool * F(0.75))[..., None])


# -- finishing -----------------------------------------------------------------------

def grade(style, sc, img):
    """Final saturation, contrast and tint, then hush the ground under province names."""
    grey = (img @ np.array([0.30, 0.59, 0.11], F))[..., None]
    img = grey + (img - grey) * F(style.saturation)
    img = np.clip(img * rgb(style.tint) * F(style.exposure), 0, 1.4)
    img = img + F(style.contrast) * (img - F(0.45)) * np.clip(F(1.2) - np.abs(img - F(0.45)), 0, 1)
    lum = np.clip(img @ np.array([0.30, 0.59, 0.11], F), 1e-3, None)
    knee = F(style.name_lum + (0.16 if sc.winter and not sc.cave else 0))
    want = np.minimum(lum, knee + (lum - knee) * F(0.25))
    hush = (want / lum - 1) * sc.calm * F(style.hush)
    img = img * (1 + hush[..., None] * rgb("fff0dc"))          # keeps a little more blue, so it reads as shade
    over = np.clip(img - F(0.86), 0, None)          # roll highlights off instead of clipping them
    return np.where(img > 0.86, F(0.86) + over / (1 + over * F(4.5)), img)
