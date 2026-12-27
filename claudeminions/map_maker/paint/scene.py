"""Everything a painter needs to know about a plane, at the size being painted.

All lengths are in units of S, the average province width in pixels, so a
preview and the full-size image show the same picture. Derived layers are
computed on first use and shared by every layer that asks.
"""
from __future__ import annotations

import weakref
from functools import cached_property

import numpy as np

from ..world.geometry import border_mask
from ..world.model import Border, Terrain as T, World
from ..world.noise import Field, rng_for
from .image_tools import F, POOL, blur, cast_shadow, distance, gullies, noise, resize, slope, smooth

ORDER = list(T)
CODE = {t: i for i, t in enumerate(ORDER)}
_labels: dict[tuple, tuple] = {}
# Noise most styles use: ((name, size, octaves), only when one of these terrains is present).
AHEAD = ((("glade", 0.32, 3), ()), (("copse", 0.16, 2), ()), (("clearing", 0.24, 2), (T.FOREST,)), (("stand", 0.20, 2), ()),
         (("snowline", 0.35, 4), ()), (("foam", 0.10, 3), (T.SEA, T.DEEP, T.KELP, T.GORGE)), (("kelp", 0.16, 4), (T.KELP,)),
         (("fieldedge", 0.20, 3), (T.FARM,)), (("tuft", 0.20, 3), ()))


def full_labels(part, h: int, w: int) -> np.ndarray:
    """Rasterised provinces, remembered for the last few sizes (winter and summer share them)."""
    key = (id(part), h, w)
    hit = _labels.get(key)
    if hit and hit[0]() is part:
        return hit[1]
    lab = part.rasterise(h, w)
    while len(_labels) >= 4:
        _labels.pop(next(iter(_labels)))
    _labels[key] = (weakref.ref(part), lab)
    return lab


class Scene:
    def __init__(self, world: World, plane: int, h: int, w: int, winter: bool = False, sculpt: bool = True):
        self.world, self.plane_index, self.plane = world, plane, world.planes[plane]
        self.h, self.w, self.winter, self.sculpt = h, w, winter, sculpt
        part = self.plane.partition
        self.wrap_x, self.wrap_y = part.wrap_x, part.wrap_y
        self.modes = ("wrap" if self.wrap_y else "nearest", "wrap" if self.wrap_x else "nearest")
        self.S = part.spacing * h
        self.lab = full_labels(part, h, w)
        self.provinces = self.plane.provinces
        self.n = len(self.provinces)
        self.cave = self.plane.is_cave
        self.realm = self.plane.realm                           # a plane beyond the world, painted by realm_scenery.py
        self.rocky = self.cave or bool(self.realm)              # solid provinces take the place of the sea
        self.code = np.array([CODE[p.terrain] for p in self.provinces])
        self.site = np.array([(p.x % part.aspect * h, p.y % 1.0 * h) for p in self.provinces])   # x, y in pixels
        self.theme = self._theme()
        self.q = max(1, int(self.S / 48))                       # coarse grid step for soft layers
        self.lh, self.lw = max(8, round(h / self.q)), max(8, round(w / self.q))

    def _theme(self):
        used = getattr(self.world, "theme", None)      # blended themes differ from world to world
        if used is not None:
            return used
        from ..world import registry
        return registry.themes.get(self.world.config.theme)

    def warm(self) -> None:
        """Work out the shared shapes in parallel, in groups that do not depend on each other."""
        self.coarse_biome, self.shore, self.meeting
        jobs = [lambda: (self.sea, self.rivers, self.river_near), lambda: self.edge, lambda: self.calm,
                lambda: self.noise("ground", 0.55, 5, gain=0.55), lambda: self.noise("grain", 0.035, 2)]
        if self.cave:
            jobs.append(lambda: self.cliff)
        else:
            jobs += [lambda: self.temp_full, lambda: self.noise("ripple", 0.05, 3), lambda: self.noise("swell", 0.6, 4)]
        for j in [POOL.submit(j) for j in jobs]:
            j.result()
        if not self.cave:
            self.light
        # Shapes the painting layers will ask for one by one: worked out together here instead.
        here = [t for t in ORDER if self.has(t)]
        todo = [lambda t=t: self.weight(t) for t in here]
        if not self.cave:
            todo += [lambda k=k: self._ahead(*k) for k, need in AHEAD if not need or self.has(*need)]
        for j in [POOL.submit(j) for j in todo]:
            j.result()

    def _ahead(self, name, size, octaves):
        self.__dict__.setdefault("_early", {})[name, size, octaves] = noise(
            self.rng(name), self.h, self.w, self.h / (size * self.S), octaves)

    # -- small helpers -----------------------------------------------------
    def rng(self, *names):
        return rng_for(getattr(self.world, "seed", self.world.config.seed), "render", self.plane.name, *names)

    def noise(self, name: str, size: float, octaves: int = 4, **kw) -> np.ndarray:
        """Fractal noise whose largest features are *size* provinces across."""
        cache = self.__dict__.setdefault("_noise", {})
        key = (name, size, octaves)
        if key not in cache:
            early = self.__dict__.get("_early", {})
            if key in early and not kw:
                return early.pop(key)
            n = noise(self.rng(name), self.h, self.w, self.h / (size * self.S), octaves, **kw)
            if name not in ("ground", "ripple", "grain", "swell"):    # only the reused ones are worth the memory
                return n
            cache[key] = n
        return cache[key]

    def coarse_noise(self, name: str, size: float, octaves: int = 3, **kw) -> np.ndarray:
        return noise(self.rng(name), self.lh, self.lw, self.h / (size * self.S), octaves, **kw)

    def up(self, a: np.ndarray) -> np.ndarray:
        return resize(a, self.h, self.w, self.wrap_y, self.wrap_x)

    def down(self, a: np.ndarray) -> np.ndarray:
        """Nearest-sample a full-size array onto the coarse grid."""
        ys = ((np.arange(self.lh) + 0.5) * self.h / self.lh).astype(int)
        xs = ((np.arange(self.lw) + 0.5) * self.w / self.lw).astype(int)
        return a[ys[:, None], xs]

    def soft(self, coarse: np.ndarray, sigma: float) -> np.ndarray:
        """Blur a coarse array by *sigma* provinces and bring it to full size."""
        return self.up(blur(coarse, sigma * self.S * self.lh / self.h, self.modes))

    def blur(self, a: np.ndarray, sigma: float) -> np.ndarray:
        return blur(a, sigma * self.S, self.modes)

    def distance(self, mask: np.ndarray, reach: float = 0.6) -> np.ndarray:
        """Distance to mask in provinces."""
        return distance(mask, reach * self.S, self.wrap_y, self.wrap_x) / F(self.S)

    def line(self, d: np.ndarray, width_px: float) -> np.ndarray:
        """Antialiased stroke from a distance layer. Width is at the reference size S = 170."""
        half = max(0.35, width_px * self.S / 170 / 2)
        return np.clip(half + 0.5 - d * F(self.S), 0, 1) * F(min(1, width_px * self.S / 170 + 0.35))

    def pairs(self, *kinds: Border) -> list[tuple[int, int]]:
        return [k for k, b in self.plane.borders.items() if b in kinds]

    def pair_mask(self, pairs) -> np.ndarray:
        return border_mask(self.lab, pairs, self.wrap_x, self.wrap_y)

    def per_province(self, values) -> np.ndarray:
        """Coarse image of one value (or colour) per province."""
        return np.asarray(values, F)[self.coarse_lab]

    # -- climate -----------------------------------------------------------
    def _named(self, name: str) -> np.ndarray | None:
        f = self.plane.fields.get(name)
        if isinstance(f, Field):
            return f.grid(self.lh, self.lw).astype(F)
        return None

    @cached_property
    def temp(self) -> np.ndarray:
        """Coarse temperature, about -1 frozen to +1 scorching."""
        t = self._named("temperature")
        if t is None:
            y = (np.arange(self.lh, dtype=F) + 0.5) / self.lh
            t = self.theme.temperature + 0.45 * np.cos(2 * np.pi * (y - 0.5))[:, None] \
                + 0.4 * self.coarse_noise("temp", 4, 2)
        nudge = self.per_province([0.5 * p.warmer - 0.5 * p.colder for p in self.provinces])
        return (t + blur(nudge, 0.15 * self.S / self.q, self.modes)).astype(F)

    @cached_property
    def moist(self) -> np.ndarray:
        m = self._named("moisture")
        return m if m is not None else (self.theme.moisture + 0.7 * self.coarse_noise("moist", 3, 3)).astype(F)

    @cached_property
    def temp_full(self) -> np.ndarray:
        return self.up(self.temp)

    # -- shapes --------------------------------------------------------------
    @cached_property
    def coarse_lab(self) -> np.ndarray:
        return self.down(self.lab)

    @cached_property
    def is_sea(self) -> np.ndarray:
        """Per province: open water, or solid rock on a cave plane (whatever land has a shore against)."""
        return np.array([p.terrain is T.CAVE_WALL if self.rocky else p.is_water for p in self.provinces])

    @cached_property
    def shore(self) -> np.ndarray:
        """Signed distance to the shoreline in provinces: positive out at sea, negative inland.

        The province edge is relaxed and roughened, so coasts have bays and
        spits instead of tracing straight cell walls.
        """
        sea = self.is_sea
        if sea.all() or not sea.any():
            return np.full((self.h, self.w), 1.2 if sea.all() else -1.2, F)
        s = self.up(blur(self.down(sea[self.lab]).astype(F), 0.070 * self.S * self.lh / self.h, self.modes)) - F(0.5)
        s += F(0.42) * self.noise("coast", 0.30, 5, gain=0.62)
        if self.realm and self.plane.fields.get("spans"):       # islands: the gulf runs between them, under the bridges
            rifts = [k for k in self.pairs(Border.WALL) if not sea[k[0]] and not sea[k[1]]] + list(self.plane.fields["spans"])
            s += F(1.15) * smooth(self.distance(self.pair_mask(rifts), 0.4), 0.21, 0.09)
        mask = s > 0
        d_in, d_out = self.distance(~mask, 1.2), self.distance(mask, 1.2)
        return np.where(mask, d_in, -d_out)

    @cached_property
    def sea(self) -> np.ndarray:
        """0..1 water coverage with a clean antialiased edge."""
        return np.clip(self.shore * F(self.S) + F(0.5), 0, 1)

    @cached_property
    def biome(self) -> np.ndarray:
        """Terrain code per pixel after the borders between like media have been frayed."""
        j = F(0.14 * self.S)
        dy = self.up(self.coarse_noise("frayy", 0.34, 3, gain=0.65)) * j
        dx = self.up(self.coarse_noise("frayx", 0.34, 3, gain=0.65)) * j
        y = np.arange(self.h)[:, None] + dy.astype(np.int32)
        x = np.arange(self.w)[None, :] + dx.astype(np.int32)
        y = y % self.h if self.wrap_y else np.clip(y, 0, self.h - 1)
        x = x % self.w if self.wrap_x else np.clip(x, 0, self.w - 1)
        return self.lab[y, x]

    @cached_property
    def coarse_biome(self) -> np.ndarray:
        return self.down(self.biome)

    def weight(self, *terrains: T, sigma: float = 0.055) -> np.ndarray:
        """Soft 0..1 full-size mask of the given terrains."""
        key = (terrains, sigma)
        cache = self.__dict__.setdefault("_weights", {})
        if key not in cache:
            hit = np.isin(self.code, [CODE[t] for t in terrains])
            if hit.any():
                # Weigh against the same medium only, so land keeps its character right up to the beach.
                sea = bool(self.is_sea[np.flatnonzero(hit)[0]])
                part = blur(hit[self.coarse_biome].astype(F), sigma * self.S * self.lh / self.h, self.modes)
                same = blur((self.is_sea[self.coarse_biome] == sea).astype(F), sigma * self.S * self.lh / self.h, self.modes)
                cache[key] = self.up(np.clip(part / np.maximum(same, F(0.02)), 0, 1))
            else:
                cache[key] = np.zeros((self.h, self.w), F)
        return cache[key]

    def has(self, *terrains: T) -> bool:
        return bool(np.isin(self.code, [CODE[t] for t in terrains]).any())

    # -- borders -------------------------------------------------------------
    @cached_property
    def edge(self) -> np.ndarray:
        """Distance to the nearest province border that is not a shoreline."""
        L, out = self.lab, np.zeros(self.lab.shape, bool)
        sea = self.is_sea
        for ax, wrap in ((0, self.wrap_y), (1, self.wrap_x)):
            o = np.roll(L, -1, ax)
            hit = (L != o) & (sea[L] == sea[o])
            if self.rocky:
                hit &= ~sea[L]
            if not wrap:
                hit[(-1, slice(None)) if ax == 0 else (slice(None), -1)] = False
            out |= hit
        return self._calm(self.distance(out, 0.2))

    def _calm(self, d: np.ndarray) -> np.ndarray:
        """Take the pixel staircase out of a distance layer."""
        return blur(d, 0.008 * self.S, self.modes)

    @cached_property
    def rivers(self) -> np.ndarray:
        """0..1 river coverage, wider toward the sea."""
        runs = self.plane.fields.get("rivers") or []
        width: dict[tuple[int, int], float] = {}
        half = self.n // 2
        for run in runs:
            for i, k in enumerate(run):
                v = 1.0 - 0.72 * i / max(3, len(run) - 1)
                ks = [k]
                if self.world.config.symmetry == "twin":
                    a, b = (k[0] + half) % self.n, (k[1] + half) % self.n
                    ks.append((min(a, b), max(a, b)))
                for o in ks:
                    width[o] = max(width.get(o, 0), v)
        for k in self.pairs(Border.RIVER, Border.BRIDGE):
            width.setdefault(k, 0.6)
        width = {k: v for k, v in width.items() if self.plane.borders.get(k) in (Border.RIVER, Border.BRIDGE)}
        if not width:
            return np.zeros((self.h, self.w), F)
        # Blurring the course rounds off corners and lets width change smoothly along it.
        steps = {}
        for k, v in width.items():
            steps.setdefault(round(v * 5) / 5, []).append(k)
        line, wide = np.zeros((self.h, self.w), F), np.zeros((self.h, self.w), F)
        for v, ks in steps.items():
            m = self.pair_mask(ks)
            line[m] = 1
            wide[m] = np.maximum(wide[m], F(v))
        sig = 0.026
        f = self.blur(line, sig) / F(2 / (sig * self.S * 2.5066))
        away = F(sig) * np.sqrt(np.maximum(-2 * np.log(np.clip(f, 1e-6, 1)), 0))
        body = self.soft(self.down(self.blur(line, 0.04)), 0.09)
        local = self.soft(self.down(self.blur(wide, 0.04)), 0.09) / np.maximum(body, F(1e-5))
        mouth = 1 + F(1.5) * np.exp(-(np.minimum(self.shore, 0) / F(0.10)) ** 2)
        r = F(0.029) * np.clip(local, 0.2, 1.1) * mouth * (1 + F(0.30) * self.noise("riverwidth", 0.22, 3))
        out = np.clip((r - away) * F(self.S) + F(0.5), 0, 1) * (f > 0.02)
        return out * (1 - self.sea)

    @cached_property
    def river_near(self) -> np.ndarray:
        """Soft halo round rivers, for banks and for keeping trees dry."""
        if not self.rivers.any():
            return self.rivers
        return np.clip(self.soft(self.down(self.blur(self.rivers, 0.01)), 0.035) * F(2.2), 0, 1)

    @cached_property
    def meeting(self) -> dict[tuple[int, int], tuple[float, float]]:
        """Middle of each shared border, (x, y) in pixels, on the border itself."""
        out = {}
        logic = self.plane.fields.get("labels")
        L = logic if logic is not None else self.coarse_lab
        s = self.h / L.shape[0]
        n = self.n
        acc: dict[int, list] = {}
        for ax, wrap in ((0, self.wrap_y), (1, self.wrap_x)):
            o = np.roll(L, -1, ax)
            hit = L != o
            if not wrap:
                hit[(-1, slice(None)) if ax == 0 else (slice(None), -1)] = False
            ys, xs = np.nonzero(hit)
            code = np.minimum(L[ys, xs], o[ys, xs]).astype(np.int64) * n + np.maximum(L[ys, xs], o[ys, xs])
            order = np.argsort(code, kind="stable")
            code, ys, xs = code[order], ys[order] + 0.5 * (ax == 0) + 0.5, xs[order] + 0.5 * (ax == 1) + 0.5
            cuts = np.flatnonzero(np.diff(code)) + 1
            for c, yy, xx in zip(code[np.r_[0, cuts]] if len(code) else [], np.split(ys, cuts), np.split(xs, cuts)):
                acc.setdefault(int(c), []).append((xx * s, yy * s))
        for c, parts in acc.items():
            k = (c // n, c % n)
            if k not in self.plane.borders:
                continue
            x = np.concatenate([p[0] for p in parts])
            y = np.concatenate([p[1] for p in parts])
            x0, y0 = x[0], y[0]
            dx, dy = x - x0, y - y0
            if self.wrap_x:
                dx -= self.w * np.round(dx / self.w)
            if self.wrap_y:
                dy -= self.h * np.round(dy / self.h)
            mx, my = dx.mean(), dy.mean()
            i = int(np.argmin((dx - mx) ** 2 + (dy - my) ** 2))
            out[k] = (float(x[i] % self.w), float(y[i] % self.h))
        return out

    def delta(self, a, b) -> tuple[float, float]:
        dx, dy = b[0] - a[0], b[1] - a[1]
        if self.wrap_x:
            dx -= self.w * round(dx / self.w)
        if self.wrap_y:
            dy -= self.h * round(dy / self.h)
        return dx, dy

    @cached_property
    def roads(self) -> np.ndarray:
        """Distance to the nearest road centreline."""
        from PIL import Image, ImageDraw
        ks = self.pairs(Border.ROAD)
        img = Image.new("1", (self.w, self.h))
        draw = ImageDraw.Draw(img)
        rng = self.rng("roads")
        for k in ks:
            if k not in self.meeting:
                continue
            a, m, b = tuple(self.site[k[0]]), self.meeting[k], tuple(self.site[k[1]])
            am, mb = self.delta(a, m), self.delta(m, b)
            pts = np.array([a, (a[0] + am[0], a[1] + am[1]), (a[0] + am[0] + mb[0], a[1] + am[1] + mb[1])])
            ln = np.hypot(*(pts[2] - pts[0])) + 1e-6
            nrm = np.array([-(pts[2] - pts[0])[1], (pts[2] - pts[0])[0]]) / ln
            t = np.linspace(0, 1, 24)[:, None]
            ctrl = 2 * pts[1] - 0.5 * (pts[0] + pts[2])         # curve passes through the border's middle
            line = (1 - t) ** 2 * pts[0] + 2 * t * (1 - t) * ctrl + t**2 * pts[2]
            line = line + nrm * (np.sin(t * np.pi * 3 + rng.uniform(0, 6)) * np.sin(t * np.pi) * 0.035 * self.S)
            for ox in ((-self.w, 0, self.w) if self.wrap_x else (0,)):
                for oy in ((-self.h, 0, self.h) if self.wrap_y else (0,)):
                    draw.line([(x + ox, y + oy) for x, y in line], fill=1)
        return self._calm(self.distance(np.array(img), 0.25))

    # -- relief ----------------------------------------------------------------
    @cached_property
    def ranges(self) -> tuple[np.ndarray, np.ndarray]:
        """(mountain mass 0..1, wall share 0..1) coarse-shaped but full size.

        Walls and passes swell into chains; passes sag to a notch in the middle
        that a trail can climb through.
        """
        zero = np.zeros((self.h, self.w), F)
        walls, passes = self.pairs(Border.WALL), self.pairs(Border.PASS)
        if self.rocky:
            walls = []
        wob = self.up(self.coarse_noise("rangewob", 0.4, 3)) * F(0.075)
        mass, hard = zero, zero
        if walls:
            d = self.up(self.down(self.distance(self.pair_mask(walls), 0.5)))
            hard = np.clip(1 - (d + wob) / F(0.27), 0, 1)
            mass = hard
        if passes:
            d = self.up(self.down(self.distance(self.pair_mask(passes), 0.5)))
            ridge = np.clip(1 - (d + wob) / F(0.22), 0, 1) * F(0.8)
            notch = np.zeros((self.h, self.w), bool)
            for k in passes:
                if k in self.meeting:
                    x, y = self.meeting[k]
                    notch[int(y) % self.h, int(x) % self.w] = True
            dn = self.up(self.down(self.distance(notch, 0.4)))
            mass = np.maximum(mass, ridge * (1 - F(0.88) * np.exp(-(dn / F(0.105)) ** 2)))
        return mass, hard

    @cached_property
    def massif(self) -> np.ndarray:
        """0..1 bulk of mountain provinces themselves."""
        w = self.weight(T.MOUNTAIN, sigma=0.10)
        if not w.any():
            return w
        lumps = self.up(self.coarse_noise("massif", 0.55, 3))
        away = smooth(self.up(self.down(self.edge)), 0.0, 0.16)
        return np.clip(w * 1.2 - 0.15, 0, 1) * np.clip(F(0.62) + F(0.75) * lumps, 0, 1) * (F(0.55) + F(0.45) * away)

    @cached_property
    def massing(self) -> np.ndarray:
        """Combined mountain bulk, 0..1, before carving."""
        return np.maximum(self.ranges[0], self.massif) * (1 - smooth(self.shore, -0.10, 0.02))

    @cached_property
    def peaks(self) -> np.ndarray:
        """Mountain bulk to sculpt into the ground. Empty for styles that draw their peaks by hand."""
        return self.massing if self.sculpt else np.zeros((self.h, self.w), F)

    @cached_property
    def height(self) -> np.ndarray:
        """Terrain height in pixels, carved by erosion."""
        S = F(self.S)
        roll = self.noise("roll", 0.7, 5, gain=0.45)
        H = roll * F(0.035)
        hills = self.weight(T.HIGHLAND, T.CAVE_HIGHLAND)
        if hills.any():
            domes = smooth(self.noise("knolls", 0.21, 2, gain=0.4), -0.15, 0.55)
            H += hills * domes * F(0.062)
        dunes = self.weight(T.WASTE)
        if dunes.any():
            H += dunes * self.dunes * F(0.0050)
        H *= smooth(-self.shore, 0.0, 0.16) * F(0.85) + F(0.15)
        p = self.peaks
        if p.any():
            spur = self.noise("spurs", 0.30, 4, ridged=True)
            bulk = p ** F(1.25) * (F(0.82) + F(0.40) * spur)
            H += bulk * F(0.25)
            mask = p > 0.02
            carved = gullies(blur(H * S, 0.012 * self.S, self.modes), mask, 0.17 * self.S, 1.5, self.rng("gully"),
                             self.wrap_y, self.wrap_x)
            H += carved * smooth(p, 0.02, 0.55) * F(0.040)
        if hills.any():
            mask = (hills > 0.15) & (p <= 0.02)
            carved = gullies(blur(H * S, 0.015 * self.S, self.modes), mask, 0.13 * self.S, 1.2, self.rng("gully2"),
                             self.wrap_y, self.wrap_x, octaves=3)
            H += carved * hills * F(0.013)
        return H * S

    @cached_property
    def dunes(self) -> np.ndarray:
        """Wind ripples for wasteland, -1..1."""
        warp = self.up(self.coarse_noise("dunewarp", 0.5, 3))
        fy, fx = round(self.h / self.S * 7.5), round(self.w / self.S * 4.5)
        y = (np.arange(self.h, dtype=F) / self.h)[:, None] * F(2 * np.pi * fy)
        x = (np.arange(self.w, dtype=F) / self.w)[None, :] * F(2 * np.pi * fx)
        s = np.sin(y + x + warp * F(9))
        return (1 - np.abs(s)) * F(1.4) - F(0.6)

    @cached_property
    def light(self) -> np.ndarray:
        """Sunlight on the ground: 1 on the flat, up to about 1.6 facing the sun, 0.3 in shadow."""
        gy, gx = slope(self.height, self.wrap_y, self.wrap_x)
        L = np.array([-0.52, -0.58, 0.63], F)
        nz = 1 / np.sqrt(gx * gx + gy * gy + 1)
        lit = (-gx * L[0] - gy * L[1] + L[2]) * nz / L[2]
        lit = np.where(lit < 1, F(0.40) + F(0.60) * np.clip(lit, 0, 1), 1 + (lit - 1) * F(0.85))
        lit *= 1 - F(0.38) * cast_shadow(self.height, self.wrap_y, self.wrap_x, reach=self.S)
        hollow = (self.height - self.blur(self.height, 0.05)) / F(self.S)
        return np.clip(lit * (1 + np.clip(hollow * 5, -0.28, 0.25)), 0.22, 1.55)

    # -- weather -----------------------------------------------------------------
    @cached_property
    def snow(self) -> np.ndarray:
        """0..1 lying snow. Summer keeps it to cold lands; winter spreads it everywhere but the tropics."""
        t = self.temp_full + F(0.10) * self.noise("snowline", 0.35, 4)
        bare = 1 - self.weight(T.WASTE) * F(0.55 if self.winter else 0.9)      # wind keeps wastes clear, so they never pass for snow
        return bare * (smooth(t, 1.0, 0.45) if self.winter else smooth(t, -0.62, -1.05) * F(0.72))

    @cached_property
    def swamp_pools(self) -> np.ndarray:
        w = self.weight(T.SWAMP)
        if not w.any():
            return w
        n = self.noise("pools", 0.17, 3)
        return smooth(n - (1 - w) * F(0.9), 0.02, 0.10)

    @cached_property
    def seabed(self) -> np.ndarray | None:
        """Shading of drowned ridges and trenches seen through the water, or None."""
        g, d = self.weight(T.GORGE, sigma=0.11), self.weight(T.DEEP, sigma=0.11)
        if not (g.any() or d.any()):
            return None
        H = (g * F(0.040) + d * F(0.022)) * self.noise("seabed", 0.42, 4, gain=0.42, ridged=True) * F(self.S)
        H *= smooth(self.shore, 0.03, 0.15)
        gy, gx = slope(H, self.wrap_y, self.wrap_x)
        return np.clip(1 + (gx + gy) * F(0.9), 0.6, 1.5)

    @cached_property
    def cliff(self) -> np.ndarray:
        """Light on the rock mass of a cave plane."""
        H = (smooth(self.shore, -0.01, 0.10) * F(0.10) + F(0.075) * self.noise("crags", 0.42, 4, gain=0.42)) * F(self.S)
        H += gullies(self.blur(H, 0.02), self.shore > -0.02, 0.20 * self.S, 1.6, self.rng("cliffs"), self.wrap_y, self.wrap_x) * F(0.030 * self.S)
        gy, gx = slope(H, self.wrap_y, self.wrap_x)
        return np.clip(1 + (gx + gy) * F(0.85), 0.25, 2.2)

    @cached_property
    def calm(self) -> np.ndarray:
        """0..1 patch round each site where the game writes the name and draws flags and armies."""
        out = np.zeros((self.lh, self.lw), F)
        k, R = self.lh / self.h, self.S * self.lh / self.h
        r = int(0.62 * R) + 1
        o = np.arange(-r, r + 1)
        for p in self.provinces:
            if not p.passable:
                continue
            x, y = self.site[p.index] * k
            cy, cx = int(y) + o, int(x) + o
            ky = np.ones(len(o), bool) if self.wrap_y else (cy >= 0) & (cy < self.lh)
            kx = np.ones(len(o), bool) if self.wrap_x else (cx >= 0) & (cx < self.lw)
            e = ((cx[kx][None] - x) / (0.30 * R)) ** 2 + ((cy[ky][:, None] - y + 0.06 * R) / (0.20 * R)) ** 2
            ix = np.ix_(cy[ky] % self.lh, cx[kx] % self.lw)
            out[ix] = np.maximum(out[ix], np.exp(-e * e * 0.7).astype(F))
        return self.up(out)
