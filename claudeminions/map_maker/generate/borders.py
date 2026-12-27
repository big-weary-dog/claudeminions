"""Rivers, mountain ranges and roads: what lies *between* provinces.

Rules that always hold:
  * nothing blocks a capital's own borders;
  * land stays connected in summer (rivers shut) and in winter (passes shut);
  * every province keeps at least two year-round exits where it had them.
"""
from __future__ import annotations

import numpy as np

from ..world import registry
from ..world.geometry import corners
from ..world.graph import INF, bfs, components, dijkstra, walk_back
from ..world.model import Border, Terrain as T
from ..world.registry import stages
from .climate import orbit, plain_adjacency
from .context import Context

OPENISH = (Border.OPEN, Border.ROAD, Border.BRIDGE)


def key(a: int, b: int) -> tuple[int, int]:
    return (a, b) if a < b else (b, a)


class Barriers:
    """Applies barriers one at a time and refuses any that would break the rules."""

    def __init__(self, plane, twin: bool):
        self.plane, self.twin = plane, twin
        prov = plane.provinces
        self.n = len(prov)
        self.capital = {p.index for p in prov if p.start is not None}
        self.wet = {p.index for p in prov if p.is_water}
        self.solid = {p.index for p in prov if not p.passable}
        self.full = plain_adjacency(plane)
        self.parts = {m: len(components(self._open(), m)) for m in self._media()}

    def _media(self):
        everyone = set(range(self.n)) - self.solid
        return [frozenset(everyone - self.wet), frozenset(everyone & self.wet)]

    def _open(self) -> list[list[int]]:
        """Adjacency crossable all year round."""
        return [[j for j, b in row if b in OPENISH] for row in self.plane.adjacency()]

    def pair(self, a: int, b: int) -> list[tuple[int, int]]:
        h = self.n // 2
        out = [key(a, b)]
        if self.twin:
            out.append(key((a + h) % self.n, (b + h) % self.n))
        return [k for k in dict.fromkeys(out) if k in self.plane.borders]

    def allowed(self, a: int, b: int) -> bool:
        return (key(a, b) in self.plane.borders and not {a, b} & (self.capital | self.solid)
                and (a in self.wet) == (b in self.wet))

    def set(self, a: int, b: int, kind: Border) -> bool:
        ks = self.pair(a, b)
        if not ks or any(not self.allowed(*k) or self.plane.borders[k] is not Border.OPEN for k in ks):
            return False
        for k in ks:
            self.plane.borders[k] = kind
        if self._healthy({i for k in ks for i in k}):
            return True
        for k in ks:
            self.plane.borders[k] = Border.OPEN
        return False

    def _healthy(self, touched: set[int]) -> bool:
        adj = self._open()
        for i in touched:
            same = sum((j in self.wet) == (i in self.wet) for j in self.full[i])
            if sum((j in self.wet) == (i in self.wet) for j in adj[i]) < min(2, same):
                return False
        return all(len(components(adj, m)) <= k for m, k in self.parts.items())


def ridge_scores(ctx: Context, plane, name: str) -> dict[tuple[int, int], float]:
    """How mountainous each border is, from a ridged noise field and the terrain either side."""
    f = ctx.noise(name, 2.2, 4, ridged=True)
    pos = np.array([(p.x, p.y) for p in plane.provinces])
    hilly = {T.MOUNTAIN: 0.35, T.HIGHLAND: 0.22, T.CAVE_HIGHLAND: 0.2}
    pairs = np.array(list(plane.borders))
    mid = pos[pairs[:, 0]] + 0.5 * plane.partition.delta(pos[pairs[:, 0]], pos[pairs[:, 1]])
    rough = np.array([hilly.get(p.terrain, 0) for p in plane.provinces])
    # Pie slices: walls that run outward from a capital split its expansion into
    # separate directions; walls between rivals make frontiers worth fighting over.
    adj = plain_adjacency(plane)
    hops = bfs(adj, [p.index for p in plane.provinces if p.start is not None])
    score = f.at(mid[:, 0], mid[:, 1]) + rough[pairs].sum(1)
    for k, (a, b) in enumerate(pairs):
        if plane.provinces[a].region == plane.provinces[b].region:
            score[k] += 0.22 if hops[a] == hops[b] >= 2 else 0.0
        else:
            score[k] += 0.12
    return {tuple(k): float(s) for k, s in zip(pairs.tolist(), score)}


def raise_mountains(ctx: Context, plane, bar: Barriers, share_pass: float, share_wall: float, name: str) -> None:
    """Grow ranges as chains: each new barrier prefers to continue an existing one."""
    score = ridge_scores(ctx, plane, name)
    cand = [k for k in score if bar.allowed(*k) and not set(k) & bar.wet]
    want = int(round((share_pass + share_wall) * len(cand)))
    if not want or not cand:
        return
    prov, placed = plane.provinces, []
    load: dict[int, int] = {}
    share: dict[frozenset, int] = {}
    links: dict[tuple[int, int], set[tuple[int, int]]] = {k: set() for k in cand}
    for c in plane.fields["corners"]:
        ks = [key(a, b) for a in c[2] for b in c[2] if a < b]
        for k in ks:
            if k in links:
                links[k].update(o for o in ks if o != k)
    left = set(cand)
    while left and len(placed) < want:
        def rank(k):
            chain = min(2, sum(o in share for o in links[k]))
            crowd = sum(load.get(prov[i].region, 0) for i in k)
            return score[k] + 0.45 * chain - 0.08 * ctx.config.fairness * crowd, k
        k = max(left, key=rank)
        left.discard(k)
        if bar.set(*k, Border.PASS):
            for o in bar.pair(*k):
                share[o] = 1
                placed.append(o)
                left.discard(o)
                for i in o:
                    load[prov[i].region] = load.get(prov[i].region, 0) + 1
    # The highest links of each range become outright walls.
    walls = int(round(share_wall / max(share_pass + share_wall, 1e-9) * len(placed)))
    for k in sorted(placed, key=lambda k: -score[k])[:walls]:
        for o in bar.pair(*k):
            plane.borders[o] = Border.WALL


def trace_rivers(ctx: Context, plane, bar: Barriers, share: float) -> None:
    """Rivers run along province borders, downhill from the hills to the nearest sea."""
    pts = plane.fields["corners"]
    want = int(round(share * sum(bar.allowed(*k) and not set(k) & bar.wet for k in plane.borders)))
    if not pts or want <= 0:
        return
    laid = 0
    h = plane.fields["labels"].shape[0]
    e = ctx.data["province_elevation"]
    prov = plane.provinces
    by_pair: dict[tuple[int, int], list[int]] = {}
    for ci, (_, _, who) in enumerate(pts):
        for a in who:
            for b in who:
                if a < b:
                    by_pair.setdefault((a, b), []).append(ci)
    adj: list[list[int]] = [[] for _ in pts]
    via: dict[tuple[int, int], tuple[int, int]] = {}
    for k, cs in by_pair.items():
        if len(cs) == 2 and k in plane.borders:
            a, b = cs
            adj[a].append(b)
            adj[b].append(a)
            via[(a, b)] = via[(b, a)] = k
    height = [float(np.mean([e[i] for i in who])) for _, _, who in pts]
    lo, hi = min(height), max(height)
    mouths = [i for i, (_, _, who) in enumerate(pts) if who & bar.wet and who - bar.wet]
    if not mouths:      # landlocked worlds drain into their lowest basins
        mouths = sorted(range(len(pts)), key=lambda i: height[i])[: max(2, len(pts) // 40)]

    def cost(i, j):
        k = via[(i, j)]
        if set(k) & bar.wet or not bar.allowed(*k) or plane.borders[k] is not Border.OPEN:
            return INF
        return (0.6 + 1.4 * (height[j] - lo) / (hi - lo + 1e-9))

    dist, prev = dijkstra(adj, mouths, cost)
    rng = ctx.rng("rivers")
    pool = [i for i, d in enumerate(dist) if 2.0 <= d < INF]
    if not pool:
        return
    where = np.array([(c / h, r / h) for r, c, _ in pts])
    gap = np.full(len(pts), 0.5)
    jitter = rng.random(len(pts))
    rivers = []
    while pool and laid < want:
        def rank(i):
            return 0.6 * (height[i] - lo) / (hi - lo + 1e-9) + 1.6 * gap[i] + 0.3 * jitter[i], -i
        src = max(pool, key=rank)
        pool.remove(src)
        gap = np.minimum(gap, plane.partition.distance(where, where[src]))      # spread the springs out
        path = walk_back(prev, src)[:9]
        run = []
        for a, b in reversed(list(zip(path, path[1:]))):      # from the mouth up, so rivers always reach the sea
            k = via[(a, b)]
            if plane.borders[k] is Border.RIVER:
                run.append(k)
                continue
            if not bar.set(*k, Border.RIVER):
                break
            run.append(k)
            laid += len(bar.pair(*k))
        if run:
            rivers.append(run)
    plane.fields["rivers"] = rivers
    for k, b in plane.borders.items():
        if b is Border.RIVER:
            for i in k:
                prov[i].fresh_water = True


def lay_roads(ctx: Context, plane, share: float) -> None:
    """Old trade roads joining neighbouring spheres, never touching a capital."""
    if share <= 0:
        return
    prov, adj = plane.provinces, plane.adjacency()
    caps = [p for p in prov if p.start is not None and not p.is_water]
    seen: set[tuple[int, int]] = set()
    rng = ctx.rng("roads")
    links = sorted({key(prov[a].region, prov[b].region) for a, b in plane.borders if prov[a].region != prov[b].region})
    by_player = {p.start: p.index for p in caps}
    links = [l for l in links if l[0] in by_player and l[1] in by_player]
    slow = {T.SWAMP: 2.0, T.MOUNTAIN: 2.0, T.HIGHLAND: 1.5, T.FOREST: 1.4, T.WASTE: 1.3}
    cap_set = {p.index for p in caps}
    for li in rng.permutation(len(links))[: int(round(share * len(links)))]:
        a, b = (by_player[x] for x in links[li])

        def cost(i, j):
            if prov[j].is_water or plane.border(i, j) not in OPENISH or (j in cap_set and j != b):
                return INF
            return slow.get(prov[j].terrain, 1.0) * (0.6 if key(i, j) in seen else 1.0)

        _, prev = dijkstra([[j for j, _ in r] for r in adj], [a], cost)
        path = walk_back(prev, b)
        if path[-1] == a:
            seen.update(key(i, j) for i, j in zip(path, path[1:]) if not {i, j} & cap_set)
    n = len(prov)
    for k in seen:
        for o in ([k] if not ctx.twin else [k, key((k[0] + n // 2) % n, (k[1] + n // 2) % n)]):
            if plane.borders.get(o) is Border.OPEN:
                plane.borders[o] = Border.ROAD


def bridge_rivers(ctx: Context, plane) -> None:
    """Long rivers get a crossing or two, so they shape movement without sealing it."""
    rng = ctx.rng("bridges")
    n = len(plane.provinces)
    for run in plane.fields.get("rivers", []):
        if len(run) >= 3:
            k = run[int(rng.integers(1, len(run)))]
            for o in ([k] if not ctx.twin else [k, key((k[0] + n // 2) % n, (k[1] + n // 2) % n)]):
                if plane.borders.get(o) is Border.RIVER:
                    plane.borders[o] = Border.BRIDGE


@stages.register("borders", order=50, help="Mountain ranges, rivers, bridges and roads.")
def borders(ctx: Context) -> None:
    cfg, plane = ctx.config, ctx.surface
    plane.fields["corners"] = corners(plane.fields["labels"], ctx.wrap_x, ctx.wrap_y)
    bar = Barriers(plane, ctx.twin)
    boost = ctx.data.get("mountain_boost", registry.landforms.info(cfg.landform).get("mountains", 1.0)) \
        * ctx.theme.palette.get("mountains", 1.0)
    m = cfg.mountains * boost
    raise_mountains(ctx, plane, bar, 0.09 * m, 0.07 * m, "ridges")
    trace_rivers(ctx, plane, bar, 0.16 * cfg.rivers * ctx.theme.palette.get("rivers", 1.0))
    bridge_rivers(ctx, plane)
    lay_roads(ctx, plane, cfg.roads)
    tag_mountains(plane)


def tag_mountains(plane) -> None:
    """The game marks provinces beside passes and mountain walls as mountainous."""
    for p in plane.provinces:
        p.tags.discard("mountainous")
    for (a, b), kind in plane.borders.items():
        if kind in (Border.PASS, Border.WALL):
            for i in (a, b):
                if plane.provinces[i].terrain is not T.CAVE_WALL and not plane.is_cave:
                    plane.provinces[i].tags.add("mountainous")


__all__ = ["Barriers", "orbit"]
