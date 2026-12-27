"""Interest metrics: does the map have places, and do they matter?

None of these reward noise. Shuffling terrain at random destroys coherence,
landmarks and regional character, so a scrambled map scores *lower*.
"""
from __future__ import annotations

from collections import Counter

import numpy as np

from ..world.graph import INF, components, dijkstra, walk_back
from ..world.model import Border, Terrain as T
from ..world.registry import metrics
from .context import GATE, EvalContext
from .report import Metric, cv, ramp, tent

TACTICS, NATURE, CHARACTER = "Tactics", "Landscape", "Character"
COMMON = {T.PLAINS, T.SEA, T.CAVE, T.CAVE_WALL}
FAMILY = {T.MOUNTAIN: "peaks", T.HIGHLAND: "peaks", T.CAVE_HIGHLAND: "crystal peaks"}


def fam(t: T) -> str:
    return FAMILY.get(t, t.value)


def M(key, label, group, value, score, weight, detail):
    return Metric(key, label, group, value, score, weight, detail=detail, axis="interest")


@metrics.register("chokepoints", group=TACTICS, axis="interest")
def chokepoints(ctx: EvalContext):
    """Provinces whose loss splits the ground around them (no detour within two steps)."""
    hits = 0
    for i in ctx.usable:
        near = [j for j in ctx.adj[i] if ctx.wet[j] == ctx.wet[i]]
        if len(near) < 2:
            continue
        ball = set(near)
        for j in near:
            ball.update(k for k in ctx.adj[j] if ctx.wet[k] == ctx.wet[i])
        ball.discard(i)
        parts = [c for c in components(ctx.adj, ball) if c & set(near)]
        hits += len(parts) > 1 and len(parts[1]) > 1
    share = hits / max(1, len(ctx.usable))
    return M("chokepoints", "Chokepoints", TACTICS, share, tent(share, 0.02, 0.13, 0.24, 0.50), 1.5,
             f"{hits} provinces command the ground around them.")


@metrics.register("frontiers", group=TACTICS, axis="interest")
def frontiers(ctx: EvalContext):
    """Some borders between rivals should be wide open and others narrow doors."""
    widths = [sum(k is not Border.RIVER for _, _, k in e) for e in ctx.frontiers.values()]
    if len(widths) < 2:
        return None
    kinds = Counter("sealed" if w == 0 else "door" if w <= 2 else "front" if w <= 5 else "open plain" for w in widths)
    p = np.array(list(kinds.values())) / len(widths)
    variety = float(np.exp(-(p * np.log(p)).sum()))
    return M("frontiers", "Frontier variety", TACTICS, variety, ramp(variety, 1.0, 3.0), 1.0,
             ", ".join(f"{v} {k}" for k, v in kinds.most_common()) + ".")


@metrics.register("barriers", group=TACTICS, axis="interest")
def barriers(ctx: EvalContext):
    """How much of the land is shaped by rivers, ranges, roads and shores."""
    kinds: Counter = Counter()
    total = 0
    for plane in ctx.world.planes:
        for (a, b), k in plane.borders.items():
            if not plane.provinces[a].passable or not plane.provinces[b].passable:
                continue
            total += 1
            shore = plane.provinces[a].is_water != plane.provinces[b].is_water
            kinds["shore" if shore else k.value] += 1
    share = 1 - (kinds["open"] + kinds["shore"]) / max(1, total)
    types = sum(v >= 2 for k, v in kinds.items() if k not in ("open", "shore"))
    return M("barriers", "Natural barriers", TACTICS, share,
             tent(share, 0.02, 0.12, 0.30, 0.50) * (0.4 + 0.6 * ramp(types, 0, 4)), 0.5,
             ", ".join(f"{v} {k}" for k, v in kinds.most_common()) + ".")


@metrics.register("route_choice", group=TACTICS, axis="interest")
def route_choice(ctx: EvalContext):
    """Between neighbouring rivals there should be a second road worth considering."""
    pairs = sorted(ctx.frontiers)[:40]
    if not pairs:
        return None
    good = 0
    for a, b in pairs:
        cost = ctx.cost_for(ctx.players[a].kind == "water")
        dist, prev = dijkstra(ctx.adj, [ctx.caps[a]], cost)
        goal = ctx.caps[b]
        if dist[goal] == INF:
            continue
        block = set(walk_back(prev, goal)[1:-1]) - ctx.rings[a] - ctx.rings[b]
        alt = dijkstra(ctx.adj, [ctx.caps[a]], lambda i, j: INF if j in block else cost(i, j))[0][goal]
        r = alt / dist[goal]
        good += 1.0 if 1.03 <= r <= 1.6 else 0.6 if r < 1.03 else 0.2 if r < INF else 0.0
    v = good / len(pairs)
    return M("route_choice", "Choice of routes", TACTICS, v, ramp(v, 0.55, 1.0), 1.0,
             f"{v:.0%} of rival pairs have a real alternative route.")


@metrics.register("throne_contest", group=TACTICS, axis="interest")
def throne_contest(ctx: EvalContext):
    if not ctx.thrones or len(ctx.players) < 2:
        return None
    d = np.sort(np.where(np.isfinite(ctx.dist[:, ctx.thrones]), ctx.dist[:, ctx.thrones], 30), axis=0)
    gap = d[1] - d[0]
    v = float(np.mean(np.clip(1 - (gap - 0.8) / 2.4, 0, 1)))
    return M("throne_contest", "Contested thrones", TACTICS, v, ramp(v, 0.25, 0.9), 1.5,
             f"{int((gap <= 1.5).sum())} of {len(gap)} thrones are a near-even race.")


@metrics.register("coherence", group=NATURE, axis="interest")
def coherence(ctx: EvalContext):
    """Like terrain adjoining like, against what a random shuffle would give."""
    same = expect = 0.0
    for plane in ctx.world.planes:
        for wet in (False, True):
            prov = [p for p in plane.provinces if p.passable and p.is_water == wet]
            if len(prov) < 6:
                continue
            c = Counter(fam(p.terrain) for p in prov if p.terrain not in COMMON)
            n = len(prov)
            chance = sum(k * (k - 1) for k in c.values()) / (n * (n - 1))
            for a, b in plane.borders:
                pa, pb = plane.provinces[a], plane.provinces[b]
                if pa.passable and pb.passable and pa.is_water == wet == pb.is_water:
                    expect += chance
                    same += pa.terrain not in COMMON and fam(pa.terrain) == fam(pb.terrain)
    if expect < 1.5:
        return None
    r = same / expect
    return M("coherence", "Regions, not confetti", NATURE, r, tent(r, 1.0, 2.1, 3.4, 5.5), 2.0,
             f"Like terrain meets like {r:.1f} times as often as chance.")


@metrics.register("biomes", group=NATURE, axis="interest")
def biomes(ctx: EvalContext):
    c = Counter(fam(p.terrain) for p in ctx.provs if p.passable)
    p = np.array(list(c.values())) / sum(c.values())
    v = float(np.exp(-(p * np.log(p)).sum()))
    return M("biomes", "Biome diversity", NATURE, v, ramp(v, 3.0, 8.5), 0.75,
             f"Feels like {v:.1f} equally common terrains.")


def landmarks(ctx: EvalContext) -> list[tuple[str, int]]:
    """Named-on-the-map features: big single-terrain regions, long ranges, long rivers, inland seas."""
    out = []
    for pi, plane in enumerate(ctx.world.planes):
        prov, adj = plane.provinces, [[j for j, _ in r] for r in plane.adjacency()]
        for kind in sorted({fam(p.terrain) for p in prov if p.terrain not in COMMON}):
            for c in components(adj, [p.index for p in prov if p.passable and fam(p.terrain) == kind]):
                if len(c) >= 4:
                    out.append((kind, len(c)))
        water = [p.index for p in prov if p.is_water]
        seas = [c for c in components(adj, water) if 2 <= len(c) <= max(3, len(prov) // 8)]
        out += [("inland sea", len(c)) for c in seas]
        for name, want in (("range", (Border.WALL, Border.PASS)), ("river", (Border.RIVER, Border.BRIDGE))):
            es = [k for k, b in plane.borders.items() if b in want and all(prov[i].passable for i in k)]
            touch = [[y for y, f in enumerate(es) if y != x and _linked(plane, e, f)] for x, e in enumerate(es)]
            out += [(name, len(c)) for c in components(touch, range(len(es))) if len(c) >= 4]
    return out


def _linked(plane, e, f) -> bool:
    """Two borders meet at a corner: they share a province and their other sides touch."""
    s = set(e) & set(f)
    if len(s) != 1:
        return False
    a, b = (set(e) | set(f)) - s
    return (min(a, b), max(a, b)) in plane.borders


@metrics.register("landmarks", group=NATURE, axis="interest")
def landmark_metric(ctx: EvalContext):
    marks = landmarks(ctx)
    kinds = Counter(k for k, _ in marks)
    per = len(marks) / max(1, len(ctx.usable)) * 100
    score = 0.5 * ramp(per, 1, 11) + 0.5 * ramp(len(kinds), 1, 6)
    top = ", ".join(f"{k} of {s}" for k, s in sorted(marks, key=lambda m: -m[1])[:4])
    return M("landmarks", "Landmark regions", NATURE, len(marks), score, 1.5,
             f"{len(marks)} landmarks: {top}." if marks else "No region stands out.")


@metrics.register("coast", group=NATURE, axis="interest")
def coast(ctx: EvalContext):
    plane = ctx.world.planes[0]
    wet = sum(p.is_water for p in plane.provinces)
    n = len(plane.provinces)
    small = min(wet, n - wet)
    if small < 4:
        return None
    shore = sum(plane.provinces[a].is_water != plane.provinces[b].is_water for a, b in plane.borders)
    v = shore / (small * 3.0)            # about 1.0 when most sea provinces touch land on half their sides
    return M("coast", "Coastline", NATURE, v, tent(v, 0.35, 0.85, 1.2, 1.8), 0.5,
             f"{shore} shoreline borders round {wet} sea provinces.")


@metrics.register("personality", group=CHARACTER, axis="interest")
def personality(ctx: EvalContext):
    """Homelands that differ in kind but not in worth. Mirrored or blended maps score low."""
    n = len(ctx.players)
    if n < 2:
        return None
    kinds = sorted({fam(p.terrain) for p in ctx.provs if p.passable})
    mix = np.zeros((n, len(kinds)))
    for i in ctx.usable:
        mix[:, kinds.index(fam(ctx.provs[i].terrain))] += ctx.share[:, i]
    mix /= np.maximum(mix.sum(1, keepdims=True), 1e-9)
    diff = np.abs(mix[:, None] - mix[None]).sum(-1) / 2
    np.fill_diagonal(diff, np.inf)
    spread = float(np.mean(diff.min(1)))          # how unlike your nearest lookalike are you?
    fair = ramp(cv(ctx.share @ ctx.worth), 0.35, 0.10)
    return M("personality", "Distinct homelands", CHARACTER, spread, ramp(spread, 0.06, 0.32) * fair, 1.5,
             f"Each homeland differs from its closest lookalike by {spread:.0%} of its terrain.")


@metrics.register("throne_settings", group=CHARACTER, axis="interest")
def throne_settings(ctx: EvalContext):
    if len(ctx.thrones) < 2:
        return None
    looks = set()
    for t in ctx.thrones:
        guarded = any(k in (Border.PASS, Border.RIVER, GATE) for _, k in ctx.links[t]) or len(ctx.links[t]) <= 4
        looks.add((fam(ctx.provs[t].terrain), guarded))
    v = len(looks) / min(len(ctx.thrones), 8)
    return M("throne_settings", "Throne settings", CHARACTER, v, ramp(v, 0.2, 0.85), 0.75,
             f"{len(looks)} different kinds of setting across {len(ctx.thrones)} thrones.")
