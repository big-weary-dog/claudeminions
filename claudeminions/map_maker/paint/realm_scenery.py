"""Planes beyond the world: ground adrift over a gulf of lava, stars, cloud, mist or black water.

Solid provinces of a realm are the gulf. Every style paints realms in its own hand: painted styles get
glowing depths and cliffs, inked ones washes and hatching, and star charts coloured light. The realm's own
colours come from its recipe, so a new realm needs no code here. A new gulf is one function in ``GULFS``.
"""
from __future__ import annotations

import numpy as np

from ..world.model import Border, Terrain as T
from . import hand_drawn_layers as D, layers as L, stamps as st
from .image_tools import F, mix, rgb, shift, smooth

GULFS: dict[str, callable] = {}


def gulf_kind(fn):
    GULFS[fn.__name__] = fn
    return fn


def _hex(v) -> str:
    return "".join(f"{int(round(255 * float(x))):02x}" for x in np.clip(v, 0, 1))


def colours(style, sc, base: dict) -> dict:
    """The recipe's palette spread over everything the layers ask for."""
    p = sc.realm["colours"]
    a, b, ridge, growth, glow = (rgb(x) for x in (*p["ground"], p["ridge"], p["growth"], p["glow"]))
    if style.exposure < 1:                   # dark styles would swallow ground this dim
        a, b, ridge = a * F(1.4), b * F(1.5), ridge * F(1.3)
    hot, mid, deep = (rgb(x) for x in p["gulf"])
    waste = rgb(p["waste"]) if "waste" in p else mix(b * F(0.75), mid, F(0.25))
    farm = rgb(p["farm"]) if "farm" in p else mix(a, glow, F(0.45))
    if style.exposure < 1:
        waste, farm, growth = waste * F(1.4), farm * F(1.2), growth * F(1.2)
    c = dict(base)
    c.update({k: _hex(v) for k, v in {
        "grass": a * 1.12, "grass2": mix(a, b, 0.35), "forest": mix(b, growth, 0.70), "highland": mix(a, ridge, 0.80), "highland2": mix(b, ridge, 0.60),
        "swamp": mix(b, deep, 0.35), "swamp2": b, "pool": mid * 0.8, "waste": waste * 1.25, "waste2": waste, "hedge": b * 0.6, "rock": ridge, "rock2": b * 0.8,
        "reed": growth, "stone": mix(ridge, F(1.0), 0.45), "gold": mix(glow, rgb("f2c14a"), 0.4), "border": deep * 0.5,
        "snow": mix(ridge, rgb(p["light"]), 0.45), "borderline": mix(rgb(p["light"]), F(1.0), 0.15), "void": deep * 0.6, "nebula": hot * 0.7, "nebula2": mid, "shoreglow": glow,
        "glass": mix(deep, b, 0.3) * 0.7}.items()})
    c["farm"] = [_hex(farm * F(k)) for k in (0.82, 0.94, 1.06)] + [_hex(mix(farm, growth, F(0.35))), _hex(mix(farm, a, F(0.4)))]
    c["ember"] = p["glow"]
    c["leaf"] = [_hex(growth * F(k) + rgb(p["light"]) * F(j)) for k, j in ((0.85, 0.0), (1.0, 0.04), (1.12, 0.08), (0.72, 0.02))]
    if D.paper in style.layers:              # on vellum the land keeps the paper's lightness and only takes a tint
        tint = {T.PLAINS: a, T.FARM: farm, T.FOREST: growth, T.HIGHLAND: ridge, T.MOUNTAIN: ridge, T.SWAMP: mid, T.WASTE: waste}
        for t, v in tint.items():
            c["wash_" + t.value] = _hex(mix(v / max(float(v.max()), 0.2) * F(0.92), rgb(base["paper"]), F(0.35)))
        c["rock"] = c["highland"] = _hex(mix(rgb(base["rock"]), ridge, F(0.3)))
        c["void"] = _hex(mix(deep, rgb(base["ink"]), F(0.35)))
    return c


# -- gulfs: what lies beneath, as if there were no land at all --------------------------------------

def _pal(sc):
    return [rgb(x) for x in sc.realm["colours"]["gulf"]]


@gulf_kind
def lava(sc):
    """Cooling crust, split by bright channels that run hottest in the open."""
    hot, mid, deep = _pal(sc)
    n = np.abs(sc.noise("lavaflow", 0.62, 5, gain=0.52) + F(0.25) * sc.up(sc.coarse_noise("lavabend", 1.4, 2)))
    fine = np.abs(sc.noise("lavacrack", 0.17, 3))
    river, seep = smooth(n, 0.115, 0.0), smooth(fine, 0.055, 0.0) * smooth(n, 0.42, 0.10)
    crust = deep * (F(0.80) + F(0.95) * np.clip(sc.noise("crust", 0.11, 4, ridged=True) + F(0.25), 0, 1))[..., None]
    out = mix(crust, mid * F(0.55), smooth(n, 0.38, 0.02) * F(0.55))                     # heat under the crust
    out = mix(out, mid * F(0.72), np.clip(river * F(0.9) + seep * F(0.35), 0, 1))       # dimmer than the land, which holds what matters
    return mix(out, hot * F(0.74), smooth(river, 0.35, 1.0) * F(0.62))


@gulf_kind
def stars(sc):
    """Two nebulae, lanes of dust, and stars of three sizes."""
    a_, b_, deep = _pal(sc)
    a, b = sc.noise("neb", 1.5, 5, gain=0.56), sc.noise("neb2", 1.0, 5, gain=0.56)
    sky = np.broadcast_to(deep, (sc.h, sc.w, 3)).copy()
    sky += a_ * (np.clip(a + F(0.14), 0, 1) ** 1.7 * F(0.95))[..., None] + b_ * (np.clip(b + F(0.12), 0, 1) ** 1.5 * F(0.85))[..., None]
    sky *= (1 - F(0.6) * smooth(sc.noise("dustlane", 0.7, 4, ridged=True), 0.25, 0.8))[..., None]
    rng, hue = sc.rng("stars"), mix(rgb("ffe9c9"), rgb("cfe0ff"), smooth(a, -0.2, 0.2)[..., None])
    for count, r, power in ((34, 0.0042, 0.8), (8, 0.0080, 1.05), (1.3, 0.014, 1.3)):
        n = int(count * sc.n)
        dots = np.zeros((sc.h, sc.w), F)
        np.maximum.at(dots, ((rng.uniform(0, 1, n) * sc.h).astype(int), (rng.uniform(0, 1, n) * sc.w).astype(int)), rng.uniform(0.3, 1, n).astype(F))
        s = max(0.55, r * sc.S)
        sky += hue * (np.clip(sc.blur(dots, s / sc.S) * F(6.28 * s * s), 0, 1.3) * F(power))[..., None]
    return sky


@gulf_kind
def clouds(sc):
    """Heaped cloud lit from the upper left, with blue in the gaps."""
    top, mid, deep = _pal(sc)
    n = np.abs(sc.noise("billow", 1.05, 4, gain=0.42)) * F(1.9) - F(0.38) + F(0.45) * sc.noise("bank", 1.7, 3)      # round tops, creased between
    k = max(1, int(0.045 * sc.S))
    lit = np.clip((n - shift(n, -k, -k, sc.wrap_y, sc.wrap_x)) * F(-1.1) + F(0.35) + n * F(0.55), 0, 1)
    out = mix(np.broadcast_to(deep, (sc.h, sc.w, 3)), mid, smooth(n, -0.55, 0.05)[..., None])
    return mix(out, top, smooth(n, -0.30, 0.25) * smooth(lit, 0.15, 0.95))


@gulf_kind
def mist(sc):
    """Slow veils over darkness, thickest at the shore."""
    pale, mid, deep = _pal(sc)
    n = sc.noise("veil", 1.1, 5, gain=0.5)
    band = np.sin(n * F(9) + sc.shore * F(7)) * F(0.5) + F(0.5)
    out = mix(np.broadcast_to(deep, (sc.h, sc.w, 3)), mid, np.clip(n + F(0.5), 0, 1)[..., None])
    return mix(out, pale, band * (F(0.22) + F(0.45) * smooth(sc.shore, 0.35, 0.0)))


@gulf_kind
def water(sc):
    """Black water with drowned light far down."""
    pale, mid, deep = _pal(sc)
    n = np.abs(sc.noise("caustic", 0.26, 3))
    out = mix(np.broadcast_to(mid, (sc.h, sc.w, 3)), deep, smooth(sc.shore, 0.0, 0.40)[..., None])
    out = mix(out, pale, smooth(n, 0.05, 0.0) * smooth(sc.shore, 0.45, 0.02) * F(0.42))
    return mix(out, pale, np.exp(-((sc.shore - F(0.012)) / F(0.010)) ** 2) * F(0.7))


# -- painted styles ----------------------------------------------------------------------------------

def abyss(style, sc, img):
    """The gulf, with cliffs hanging from every southern shore and its light on the rim of the land."""
    c, p, land = style.colours(sc), sc.realm["colours"], 1 - sc.sea
    under = GULFS[sc.realm["gulf"]](sc)
    # Land throws a shadow into the gulf, then its own flank covers the top of that shadow.
    glowing = sc.realm["gulf"] in ("lava", "stars")
    under = under * (1 - F(0.30 if glowing else 0.42) * smooth(sc.shore, 0.22, 0.0))[..., None]
    drop = (0.17 if sc.realm["gulf"] in ("stars", "clouds") else 0.10) * sc.S
    steps = max(4, min(18, int(drop / 1.5)))
    ragged = F(0.5) + F(0.5) * np.clip(sc.noise("flank", 0.13, 4, ridged=True) * F(1.3) + F(0.35), 0, 1)
    face, depth = np.zeros((sc.h, sc.w), F), np.zeros((sc.h, sc.w), F)
    for i in range(steps, 0, -1):
        t = i / steps
        s = shift(land, int(round(t * drop)), 0, sc.wrap_y, sc.wrap_x) * smooth(ragged, t - 0.12, t + 0.05)
        depth = depth * (1 - s) + F(t) * s
        face = np.maximum(face, s)
    grain = F(0.80) + F(0.45) * np.clip(sc.noise("strata", 0.08, 3), -0.6, 0.6)
    stone = mix(rgb(c["rock"]) * F(0.72), rgb(p["gulf"][2]) * F(0.8), smooth(depth, 0.0, 1.0)[..., None]) * grain[..., None]
    if glowing:
        stone = stone + rgb(p["glow"]) * (smooth(depth, 0.45, 1.0) * F(0.34 if sc.realm["gulf"] == "lava" else 0.12))[..., None]
    under = mix(under, stone, face * F(0.97))
    rim = np.exp(-(np.minimum(sc.shore, 0) / F(0.030)) ** 2)
    img = img + rgb(p["glow"]) * (rim * F(0.26 if glowing else 0.12))[..., None]
    img = mix(img, rgb(p["light"]), np.exp(-((sc.shore + F(0.006)) / F(0.006)) ** 2) * F(0.45))
    return mix(img, under, sc.sea)


def veins(style, sc, img):
    """What burns below shows through cracked ground, most of all in wasteland and near the hearts."""
    if sc.realm["gulf"] not in ("lava", "stars"):
        return img
    glow, near = rgb(sc.realm["colours"]["glow"]), sc.soft(sc.per_province([min(1.0, max(0.0, sc.realm["tiers"].get(p.index, 0)) / 3) for p in sc.provinces]), 0.12)
    v = np.abs(sc.noise("veins", 0.24, 4))
    where = np.clip(sc.weight(T.WASTE) * F(0.45) + near * F(0.75), 0, 1) * smooth(sc.noise("veinpatch", 0.5, 2), -0.35, 0.25) * (1 - F(0.72) * sc.calm) * (1 - sc.sea)
    power = F(1.0 if sc.realm["gulf"] == "lava" else 0.55)
    img = img + glow * (np.clip(1 - v * F(3.6), 0, 1) ** 2 * where * F(0.34) * power)[..., None]
    return mix(img, np.minimum(glow * F(1.1) + F(0.10), 1), np.clip(1 - v * F(12), 0, 1) * where * power)


def riches(style, sc, img):
    """Gold in the ground of the best provinces, so that a prize shows before anyone reads a number."""
    op = [p.wealth for p in sc.provinces if p.passable]
    top = max(1.0, sorted(op)[-max(1, len(op) // 5)])         # richer than ordinary land, or it is no prize
    rich = sc.soft(sc.per_province([float(p.passable and p.wealth >= top) for p in sc.provinces]), 0.05) * (1 - sc.sea)
    if not rich.any():
        return img
    gold = rgb("f2c14a")
    img = mix(img, img * F(0.72) + gold * F(0.20), rich * F(0.75))
    lode = smooth(np.abs(sc.noise("lode", 0.20, 3)), 0.045, 0.0) * smooth(sc.noise("lodepatch", 0.35, 2), -0.10, 0.20)
    return mix(img, gold, lode * rich * (1 - F(0.8) * sc.calm) * F(0.85))


def crossings(sc) -> list[tuple[int, int]]:
    """Borders to bridge: between islands, and wherever the rough shoreline hides that armies may pass."""
    found = list(sc.plane.fields.get("spans") or ())
    for k, kind in sorted(sc.plane.borders.items()):
        if kind is not Border.WALL and k not in found and k in sc.meeting:
            x, y = sc.meeting[k]
            if st.sample(sc.shore, [min(x, sc.w - 1)], [min(y, sc.h - 1)])[0] > -0.035:
                found.append(k)
    return found


def spans(style, sc, img):
    """A narrow bridge over the gulf wherever armies can cross it."""
    p, S = sc.realm["colours"], sc.S
    light, glow, deep = rgb(p["light"]), rgb(p["glow"]), rgb(p["gulf"][2])
    for k in crossings(sc):
        if k not in sc.meeting:
            continue
        x, y = sc.meeting[k]
        dx, dy = np.subtract(sc.site[k[1]], sc.site[k[0]]) / (np.hypot(*np.subtract(sc.site[k[1]], sc.site[k[0]])) + 1e-6)
        ends = []
        for way in (-1, 1):
            at = np.linspace(0.02, 0.55, 28) * S
            sx, sy = np.clip(x + way * at * dx, 0, sc.w - 1), np.clip(y + way * at * dy, 0, sc.h - 1)
            land = np.flatnonzero(st.sample(sc.shore, sx, sy) < -0.03)
            ends.append(float(at[land[0]] if len(land) else at[-1]) + 0.03 * S)
        ys, xs, ix = L._window(sc, x, y, 0.62 * S)
        rx, ry = xs[None] - x, ys[:, None] - y
        t, q = (rx * dx + ry * dy) / S, (ry * dx - rx * dy) / S
        inside = smooth(np.maximum(-t - ends[0] / S, t - ends[1] / S), 0.008, -0.008)
        near = lambda half: (np.clip((half - np.abs(q)) * S + 0.5, 0, 1) * inside).astype(F)[..., None]
        a = img[ix]
        a = a + glow * (np.exp(-(q / 0.075) ** 2) * inside * 0.38).astype(F)[..., None]
        a = mix(a, deep * F(0.5), near(0.050)[..., 0])
        deck = (F(0.72) + F(0.20) * (np.sin(t * 2 * np.pi / 0.042) > -0.6))[..., None] * mix(light, glow, F(0.30))
        img[ix] = a + (np.minimum(deck, 0.97) - a) * near(0.036)
    return img


def edges(style, sc, img):
    """Province borders, bolder than on the surface: dark cracked ground hides a thin line."""
    img = L.borders(style, sc, img)
    if not sc.world.config.borders:
        return img
    line = rgb(sc.realm["colours"]["light"])
    img = img * (1 - F(0.38) * np.exp(-(sc.edge / F(0.030)) ** 2) * (1 - sc.sea))[..., None]
    return mix(img, line, sc.line(sc.edge, 2.4) * F(0.62) * (1 - sc.sea))


def growths(style, sc, img):
    """Crags, spikes, glowing crystals, dead trees and peaks, back to front."""
    c, p = style.colours(sc), sc.realm["colours"]
    clear = L.clearance(sc) * smooth(sc.edge, 0.012, 0.03) * (1 - F(0.85) * sc.calm)
    gentle = sc.realm["gulf"] not in ("lava", "stars")          # things grow where nothing burns
    woods = c["leaf"] if gentle else c["reed"]
    groups = D.ranges(style, sc) if not style.sculpt else []
    glow = np.zeros((sc.h, sc.w), F)
    crowds = (("spikes", (T.HIGHLAND, T.MOUNTAIN), 0.105, 0.50, st.stalagmite, 0.085, c["highland"], None),
              ("crystals", (T.WASTE,), 0.150, 0.20, st.crystal, 0.105, c["rock2"], p["glow"]),
              ("snags", (T.FOREST,), 0.056 if gentle else 0.072, 0.95, st.broadleaf if gentle else st.bare_tree, style.tree if gentle else 0.105, woods, None),
              ("mire", (T.SWAMP,), 0.080, 0.60, st.reeds, 0.060, c["reed"], None),
              ("boulders", (T.PLAINS, T.WASTE, T.SWAMP), 0.125, 0.30, st.rock, 0.050, c["rock"], None))
    for name, where, gap, dens, make, size, tint, light in crowds:
        if not sc.has(*where):
            continue
        clump = smooth(sc.noise(name, 0.30, 2), -0.15, 0.25) if name != "snags" else smooth(sc.noise(name, 0.30, 2), -0.55, 0.0)
        x, y = st.scatter(sc, name, gap, sc.weight(*where) * clear * clump * F(dens * (1.0 if style.scrub >= 1 else 0.7)))
        if not len(x):
            continue
        # A crowd shares one cap colour, so crystals are tinted by their own light instead.
        groups.append((x, y, sc.rng(name).integers(0, 5, len(x)), L.shades(sc, name, [light, p["light"]] if light else tint if isinstance(tint, list) else [tint], len(x)),
                       L.litter(sc, make, size, 5, name, style.outline)))
        if light:
            np.add.at(glow, (y.astype(int) % sc.h, x.astype(int) % sc.w), 1)
        else:
            st.shadows(sc, img, x, y, size, 0.35)
    if glow.any():
        halo = np.clip(sc.blur(glow, 0.055) * F((0.055 * sc.S) ** 2 * 6.28 * 0.55), 0, 1)
        img = img + rgb(p["glow"]) * (halo * F(0.45 * min(1, style.glow * 2.5)) * (1 - sc.sea))[..., None]
    L.paint_order(sc, img, groups, rgb(p["light"]))
    return img


def portals(style, sc, img):
    """A standing ring of light beside every gate, and a glow over every heart."""
    p, S = sc.realm["colours"], sc.S
    light, glow = rgb(p["light"]), rgb(p["glow"])
    for i in sc.realm["hearts"]:
        ys, xs, ix = L._window(sc, *sc.site[i], 0.62 * S)
        d = np.hypot((ys[:, None] - sc.site[i][1]) * 1.2, xs[None] - sc.site[i][0]) / S
        img[ix] += glow * (np.exp(-(d / 0.30) ** 2) * 0.20)[..., None].astype(F) * (1 - sc.sea[ix])[..., None]
    for i in L.mouths(sc):
        x, y = sc.site[i][0] + 0.21 * S, sc.site[i][1] + 0.02 * S
        if st.sample(sc.shore, [min(x + 0.05 * S, sc.w - 1)], [y])[0] > -0.03:      # stand on the other side rather than over the edge
            x -= 0.42 * S
        ys, xs, ix = L._window(sc, x, y, 0.26 * S)
        d = np.hypot((ys[:, None] - y) / 1.25, xs[None] - x) / S
        ring, fill = np.exp(-((d - 0.062) / 0.0095) ** 2), smooth(d, 0.062, 0.03)
        a = img[ix]
        a = mix(a, rgb(p["gulf"][2]) * F(0.6) + glow * F(0.25), fill.astype(F) * F(0.85))
        a = a + glow * (np.exp(-(d / 0.11) ** 2) * 0.55)[..., None].astype(F)
        img[ix] = mix(a, light, np.clip(ring, 0, 1).astype(F))
    return img


def thrones(style, sc, img):
    """Stone rings only: a realm has portals where the surface has cave mouths."""
    c, rng = style.colours(sc), sc.rng("landmarks")
    for p in sc.provinces:
        if p.throne:
            x, y = sc.site[p.index]
            st.stamp(sc, img, [st.stone_ring(0.40 * sc.S * style.landmark, rng)], [x], [y + 0.15 * sc.S], [0], rgb(c["stone"]) * F(0.92), cap=rgb(c["gold"]))
    return img


# -- inked styles ----------------------------------------------------------------------------------------

def inked_gulf(style, sc, img):
    """The same depths in washes and pen: flow lines for lava, a dark sky for stars, billows for the rest."""
    c, ink = style.colours(sc), rgb(style.colours(sc)["ink"])
    under, kind = GULFS[sc.realm["gulf"]](sc), sc.realm["gulf"]
    paper = img
    if kind == "stars":
        out = mix(rgb(c["void"]) * (F(0.9) + F(0.12) * sc.noise("grain", 0.035, 2))[..., None], under, F(0.62))
    else:
        lum = under @ np.array([0.30, 0.59, 0.11], F)
        out = paper * mix(F(1.0), under * F(1.25) + F(0.12), F(0.78))
        level = lum * 9 if kind == "lava" else sc.noise("swell", 0.6, 4) * 7
        out = mix(out, ink, smooth(np.abs(level % 1 - F(0.5)), 0.10, 0.02) * F(0.30))
        out = mix(out, ink, D.hatch(sc, 0.036) * smooth(sc.shore, 0.10, 0.0) * F(0.45))
    return mix(img, out, sc.sea)


# -- star charts ---------------------------------------------------------------------------------------------

def charted_gulf(style, sc, img):
    """Coloured light of whatever lies below, so that hell does not look like the void."""
    if sc.realm["gulf"] == "stars":
        return img
    return mix(img, img * F(0.35) + GULFS[sc.realm["gulf"]](sc) * F(0.62) * (1 - F(0.5) * sc.calm)[..., None], sc.sea)


def layers_for(style) -> tuple:
    """How this style paints a realm, judged by what it paints the world with. A style may set ``realm_layers``."""
    own = getattr(style, "realm_layers", None)
    if own:
        return own
    if D.firmament in style.layers:
        return (D.firmament, charted_gulf, D.contours, D.neon_edges, spans, D.star_sites, L.grade)
    if D.paper in style.layers:
        return (D.paper, D.washes, D.ink_ground, inked_gulf, D.coast_ink, D.ink_borders, spans, growths, thrones, portals, L.grade)
    drawn = (D.coast_ink,) if D.coast_ink in style.layers else ()
    return (L.ground, L.farmland, L.mountains, L.swamp, riches, veins, L.sunlight, abyss, *drawn, edges, spans, growths, thrones, portals, L.grade)