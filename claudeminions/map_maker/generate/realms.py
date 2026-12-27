"""Planes beyond the world: composed afresh for every map from a recipe's ingredients.

A realm that is *held* (hell) has few ways in, all equally far from every capital, and grows richer and
better guarded with depth. A *crossing* (the void) is small and poor, and links places that are far apart
above: the more a path saves, the worse what waits on it.

Fairness comes first here, whatever the recipe says: gates are chosen from measured marching distances.
Guardian strength is an estimate in ordinary heavy infantrymen, checked in wars between computer players
(docs/map-maker/realms.md): with half as many soldiers as points an army nearly always lost, with twice as many it nearly always won.
"""
from __future__ import annotations

import colorsys
from dataclasses import dataclass, field, replace

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import shortest_path

from ..world import land_value, registry
from ..world.graph import bfs, components, dijkstra, walk_back
from ..world.model import Border, Gate, Squad, Terrain as T
from ..world.registry import stages
from . import realm_recipes
from .climate import orbit, pair_mean, plain_adjacency, province_mean
from .context import Context
from .even_starts import Reach
from .provinces import build_with_rings, relax
from .realm_shapes import SHAPES
from .terrain import assign

GATE_STEP = 1.5                 # a march through a gate, in plains steps
FAIR = 1.5                      # most that nations' ways in may differ, in plains steps
GAIN = 2.0                      # least marches a crossing should save each nation, in plains steps
DANGER = {"uneasy": 0.6, "deadly": 1.0, "doomed": 1.7}
DEPTH = {"subtle": (0, 0.15), "rich": (1, 0.6), "wild": (2, 1.0)}      # (twists, how far rolls may stray from the middle)
# Guardian strength by tier: outskirts, way in, deep, heart.
STRENGTH = {"hold": (25, 60, 120, 260), "crossing": (0, 40, 90, 190)}
MOST = 60                       # creatures of one kind in a squad
LONGEST = 35                    # letters of a commander's name the game keeps


@dataclass
class Plan:
    """Everything rolled for one realm on one map."""
    spec: dict
    rng: np.random.Generator
    shape: str
    pattern: str
    twists: list[str]
    danger: str
    stray: float
    palette: dict
    hosts: list[dict]
    aspect: float
    per_player: int = 1
    might: float = 1.0                        # multiplies every guard
    entry: float = 1.0                        # multiplies the guard on the way in
    crown: bool = False
    title: str = ""
    names: set[str] = field(default_factory=set)

    @property
    def hold(self) -> bool:
        return self.spec["role"] == "hold"


@dataclass
class Doors:
    outside: list[int]            # numbered through all everyday planes
    inside: list[int]             # province in the realm
    owner: list[int]              # player row, or -1 when shared


# -- rolling a plan --------------------------------------------------------------

def _pick(rng, table: dict):
    keys, w = list(table), np.array(list(table.values()), float)
    return keys[int(rng.choice(len(keys), p=w / w.sum()))]


def _between(rng, span, stray: float) -> float:
    lo, hi = span
    return (lo + hi) / 2 + (hi - lo) / 2 * stray * float(rng.uniform(-1, 1))


def colours(rng, palettes: list[dict], stray: float) -> dict:
    """One palette, its hues nudged so that no two maps match exactly."""
    base = palettes[_pick(rng, {i: p["weight"] for i, p in enumerate(palettes)})]
    hue, sat, val = rng.uniform(-0.035, 0.035) * stray, 1 + rng.uniform(-0.15, 0.15) * stray, 1 + rng.uniform(-0.08, 0.08) * stray

    def nudge(c):
        h, s, v = colorsys.rgb_to_hsv(*(int(c[i:i + 2], 16) / 255 for i in (0, 2, 4)))
        return "".join(f"{round(255 * x):02x}" for x in colorsys.hsv_to_rgb((h + hue) % 1, min(1, s * sat), min(1, v * val)))

    return {k: v if k in ("name", "weight") else [nudge(c) for c in v] if isinstance(v, list) else nudge(v) for k, v in base.items()}


CLASH = ({"great_gate", "many_doors", "private_pockets"}, {"crown", "hoards"}, {"long_bridge", "shattered"}, {"safe_harbour", "toll_lord"})


def compose(ctx: Context, spec: dict) -> Plan:
    rng, cfg = ctx.rng("realm", spec["key"]), ctx.config
    count, stray = DEPTH[cfg.realm_depth]
    left, twists = {k: v for k, v in spec["twists"].items() if v}, []
    if ctx.twin:                       # mirrored halves cannot share a single gate
        left.pop("great_gate", None)
    while len(twists) < count and left:
        t = _pick(rng, left)
        twists.append(t)
        bad = {t}.union(*(g for g in CLASH if t in g))
        left = {k: v for k, v in left.items() if k not in bad}
    weights = {i: r["weight"] for i, r in enumerate(spec["rosters"])}
    first = _pick(rng, weights)
    hosts = [first]
    if "civil_war" in twists and len(weights) > 1:
        hosts.append(_pick(rng, {k: v for k, v in weights.items() if k != first}))
    patterns = {k: v for k, v in spec["gates"].items() if v and not (ctx.twin and k == "great")} or {"doors": 1}
    plan = Plan(spec, rng, _pick(rng, spec["shapes"]), "doors" if cfg.realm_depth == "subtle" else _pick(rng, patterns), twists, cfg.realm_danger,
                stray, colours(rng, spec["palettes"], stray), [spec["rosters"][i] for i in hosts], aspect=float(rng.choice([1.0, 1.25, 1.5])))
    plan.might = DANGER[plan.danger] * _between(rng, spec["guard"], stray)
    if not plan.hold:
        plan.pattern = "doors"         # a crossing with shared doors would be somebody's private road
    for t in twists:
        if t == "great_gate":
            plan.pattern, plan.entry = "great", 2.2
        elif t == "many_doors":
            plan.pattern, plan.per_player, plan.entry = "doors", 2, 0.75
        elif t == "private_pockets":
            plan.pattern, plan.shape = "doors", "petals"
        elif t == "second_doors":
            plan.per_player = 2
        elif t in ("long_bridge", "shattered"):
            plan.shape = {"long_bridge": "bridge", "shattered": "shards"}[t]
    plan.crown = "crown" in twists or (plan.hold and "hoards" not in twists and rng.random() < 0.4)
    if plan.crown and cfg.thrones:
        plan.crown = False
        plan.twists = [t for t in twists if t != "crown"]
        ctx.note(f"{spec['label']} has no throne, because the number of thrones was set by hand.")
    words = spec["names"]
    plan.title = str(rng.choice(words["realm"])).format(root=_root(rng, words), adj=str(rng.choice(words["adjectives"])))[:40].strip()
    return plan


# -- distances -------------------------------------------------------------------

def marches(planes, gates=()) -> np.ndarray:
    """Marching cost between all provinces of *planes* for a land army, by the evaluator's rules."""
    base = np.concatenate([[0], np.cumsum([len(p.provinces) for p in planes])]).astype(int).tolist()
    move = [land_value.VALUES[p.terrain][2] for plane in planes for p in plane.provinces]
    wet = [p.is_water for plane in planes for p in plane.provinces]
    a, b, c = [], [], []
    for off, plane in zip(base, planes):
        for (i, j), kind in plane.borders.items():
            if kind is not Border.WALL and plane.provinces[i].passable and plane.provinces[j].passable:
                i, j = i + off, j + off
                x, y = (max(2, m - 2) if kind is Border.ROAD else m for m in (move[i], move[j]))
                wait = 2.0 if kind is Border.RIVER else 0.6 if kind is Border.PASS else 0.0
                a.append(i), b.append(j), c.append(((x + y) / 6 + wait) * (2.6 if wet[i] or wet[j] else 1.0))
    for g in gates:
        a.append(base[g.plane_a] + g.prov_a), b.append(base[g.plane_b] + g.prov_b), c.append(GATE_STEP)
    return shortest_path(csr_matrix((c, (a, b)), (base[-1], base[-1])), directed=False)


# -- the ground --------------------------------------------------------------------

def ground(ctx: Context, plan: Plan, doors: int):
    """Partition the plane, keep the provinces the outline favours, and settle the hearts."""
    spec, rng = plan.spec, plan.rng
    want = _between(rng, spec["size"], plan.stray) * len(ctx.surface.provinces)
    open_n = int(np.clip(round(want), max(9, round(2.4 * doors + 4 if plan.hold else 1.9 * doors + 4)), 90))
    total = int(np.ceil(open_n / (rng.uniform(0.44, 0.52) if plan.hold else rng.uniform(0.34, 0.42))))
    total += total % 2
    below = replace(ctx, config=ctx.config.replace(wrap="none"), aspect=plan.aspect, fields={}, data={}, notes=[])
    pts = relax(below, np.zeros((0, 2)), total, name=f"realm-{spec['key']}")
    plane = build_with_rings(below, plan.title, pts, np.zeros(len(pts)), f"realm-{spec['key']}", [], {})
    n, adj = len(plane.provinces), plain_adjacency(plane)
    u = np.array([2 * p.x / plan.aspect - 1 for p in plane.provinces])
    v = np.array([2 * p.y - 1 for p in plane.provinces])
    score, hearts = SHAPES[plan.shape](rng, u, v, doors)
    rim = 1 - 1.5 / np.sqrt(total)                         # keep a ring of gulf all the way round
    score = pair_mean(below, score + 0.045 * rng.normal(size=n) - 3.0 * (np.maximum(np.abs(u), np.abs(v)) > rim))
    opened: set[int] = set()
    for i in np.argsort(-score, kind="stable"):
        if len(opened) >= open_n:
            break
        opened.update(orbit(below, int(i), n))
    for _ in range(n):                                     # join what is apart by the shortest spans
        comps = components(adj, opened)
        if len(comps) < 2:
            break
        dist, prev = dijkstra(adj, comps[0], lambda i, j: 0.01 if j in opened else 1.5 - 0.3 * float(np.clip(score[j], -1, 1)))
        for i in walk_back(prev, min((i for c in comps[1:] for i in c), key=lambda i: (dist[i], i))):
            opened.update(orbit(below, i, n))
    for p in plane.provinces:
        p.no_start = True
        if p.index not in opened:
            p.terrain = T.CAVE_WALL
    for k in plane.borders:
        plane.borders[k] = Border.OPEN if k[0] in opened and k[1] in opened else Border.WALL
    if not plan.hold:
        islands(ctx, plan, plane, opened, adj)
    for key, freq in (("elevation", 3), ("temperature", 2), ("moisture", 3)):
        f = below.noise(f"realm-{spec['key']}-{key}", freq, 3)
        plane.fields[key] = f
        below.data["province_elevation" if key == "elevation" else key] = pair_mean(below, province_mean(plane, f))
    mix = {k: w for k, w in ((k, _between(rng, s, plan.stray)) for k, s in spec["terrain"].items()) if w > 0.05}
    assign(below, plane, sorted(opened), mix or {"waste": 1.0}, "land")
    size = rng.choice([-1, 0, 0, 1], n)
    for p in plane.provinces:
        p.size = int(size[p.index % (n // 2) if ctx.twin else p.index]) if p.passable else 0

    if "hoards" in plan.twists and len(hearts) < 3:
        turn = rng.uniform(0, 2 * np.pi)
        hearts = [(0.55 * np.cos(turn + k * 2.094), 0.55 * np.sin(turn + k * 2.094)) for k in range(3)]
    seats: list[int] = []
    for hu, hv in hearts[:1] if plan.crown else hearts:
        free = [i for i in sorted(opened) if i not in seats and not any(j in adj[i] for j in seats)] or sorted(opened - set(seats))
        best = min(free, key=lambda i: (np.hypot(u[i] - hu, v[i] - hv) - 0.05 * sum(j in opened for j in adj[i]), i))
        seats += [i for i in orbit(below, best, n) if i not in seats]
    return plane, sorted(opened), seats


def islands(ctx: Context, plan: Plan, plane, opened: set[int], adj) -> None:
    """Break a crossing into islands. Gulf parts them, and only the bridges lead over it."""
    rng, n = plan.rng, len(plane.provinces)
    mirror = (lambda i: (i + n // 2) % n) if ctx.twin else (lambda i: i)
    todo = sorted(opened)
    heads: list[int] = []
    while len(heads) < max(3, round(len(todo) / rng.uniform(2.0, 3.4))):       # far apart first
        away = bfs(adj, heads) if heads else np.zeros(n)
        i = max(todo, key=lambda i: (away[i] + rng.uniform(0, 1.2), i))
        heads += [j for j in dict.fromkeys((i, mirror(i))) if j not in heads]
    dist = {h: dijkstra(adj, [h], lambda i, j: 1.0 if j in opened else 50.0)[0] for h in heads}
    part: dict[int, int] = {}
    for i in todo:
        if i not in part:
            h = min(heads, key=lambda h: (dist[h][i], h))
            part[i] = h
            part.setdefault(mirror(i), mirror(h))
    group = {i: k for k, comp in enumerate(components([[j for j in adj[i] if j in part and part[j] == part[i]] if i in part else [] for i in range(n)], opened))
             for i in comp}
    gaps = [k for k in sorted(plane.borders) if k[0] in opened and k[1] in opened and group[k[0]] != group[k[1]]]
    for k in gaps:
        plane.borders[k] = Border.WALL
    joined, linked, spans = {g: g for g in group.values()}, set(), []

    def root(g):
        while joined[g] != g:
            g = joined[g]
        return g

    order = [gaps[int(i)] for i in rng.permutation(len(gaps))]
    for extra in (False, True):                             # first enough to walk everywhere, then other roads round
        for a, b in order:
            pair = frozenset((group[a], group[b]))
            if pair in linked or (root(group[a]) == root(group[b]) and not (extra and rng.random() < 0.6)):
                continue
            if extra and {a, b} & {i for k in spans for i in k}:            # bridges side by side would cross
                continue
            for a, b in {tuple(sorted(k)) for k in ((a, b), (mirror(a), mirror(b)))}:
                plane.borders[a, b] = Border.OPEN
                spans.append((a, b))
                linked.add(frozenset((group[a], group[b])))
                joined[root(group[a])] = root(group[b])
    plane.fields["spans"] = sorted(spans)


# -- the ways in ---------------------------------------------------------------------

def candidates(ctx: Context) -> list[int]:
    """Everyday provinces a gate may stand in: clear of capitals, their rings, thrones and other gates."""
    used = {(g.plane_a, g.prov_a) for g in ctx.gates} | {(g.plane_b, g.prov_b) for g in ctx.gates}
    out, off = [], 0
    for pi, plane in enumerate(ctx.planes):
        if plane.realm:
            continue
        hops = bfs(plain_adjacency(plane), [p.index for p in plane.provinces if p.start is not None])
        out += [off + p.index for p in plane.provinces if p.passable and not p.throne and hops[p.index] >= 2 and (pi, p.index) not in used]
        off += len(plane.provinces)
    return out


def twin_table(ctx: Context) -> list[int]:
    """The mirrored number of every everyday province (itself, without twin symmetry)."""
    out, off = [], 0
    for plane in ctx.planes:
        if not plane.realm:
            n = len(plane.provinces)
            out += [off + ((i + n // 2) % n if ctx.twin else i) for i in range(n)]
            off += n
    return out


def outside_doors(ctx: Context, plan: Plan, D: np.ndarray, cands: list[int]) -> tuple[list[int], list[int]] | None:
    """Where the gates stand in the everyday world: (provinces, owners). Mirrored gates come in the second half."""
    rng, players, twin = plan.rng, len(D), twin_table(ctx)
    C = np.array(cands, int)
    if not len(C):
        return None
    d = D[:, C]                                                       # players x candidates
    home = {int(np.argmin(D[r])): r for r in range(players)}
    mate = [home.get(twin[int(np.argmin(D[r]))], r) for r in range(players)]
    if plan.pattern == "doors":
        lead = [r for r in range(players) if not ctx.twin or r < mate[r]]
        best, best_rank = None, np.inf
        for near in np.arange(2.0, 5.7, 0.3):
            picks, owners, taken = [], [], np.zeros(len(C), bool)
            for k in range(plan.per_player):
                for p in lead:
                    rival = np.min(np.delete(d, p, 0), axis=0) if players > 1 else np.full(len(C), 99.0)
                    cost = np.abs(d[p] - near - 1.8 * k) + 0.7 * np.clip(1.2 - (rival - d[p]), 0, None)
                    cost[taken] = np.inf
                    if ctx.twin:
                        cost[[twin[c] == c for c in cands]] = np.inf
                    i = int(np.argmin(cost))
                    if not np.isfinite(cost[i]):
                        return None
                    picks.append(cands[i]), owners.append(p)
                    taken |= (C == cands[i]) | (C == twin[cands[i]])
            own = np.array([D[o, g] for g, o in zip(picks, owners)])[: len(lead)]
            rank = float(np.ptp(own)) + 0.15 * abs(near - 3.0) + 0.2 * abs(float(own.mean()) - near)
            if rank < best_rank:
                best, best_rank = (picks, owners), rank
        picks, owners = best
        if ctx.twin:
            owners = owners + [mate[o] for o in owners]
    else:
        count = 1 if plan.pattern == "great" else max(2, int(np.ceil(players / 2)))
        count = max(1, count // 2) if ctx.twin else count
        if len(C) < 2 * count:
            return None

        def energy(idx) -> float:
            at = [int(c) for c in C[idx]]
            at += [twin[c] for c in at] if ctx.twin else []
            if len(set(at)) < len(at):
                return np.inf
            full = D[:, at]
            near, pull = full.min(1), np.exp(-full / 3).sum(1)
            return float(np.ptp(near) + 0.4 * near.std() + 0.10 * abs(near.mean() - 4.0) + 0.25 * pull.std() / max(pull.mean(), 1e-6))

        best, best_e = None, np.inf
        for _ in range(6):
            cur = rng.choice(len(C), count, replace=False)
            e = energy(cur)
            for _ in range(260):
                new = cur.copy()
                new[int(rng.integers(count))] = int(rng.integers(len(C)))
                e2 = energy(new)
                if e2 < e:
                    cur, e = new, e2
            if e < best_e:
                best, best_e = cur, e
        if best is None:
            return None
        picks, owners = [cands[i] for i in best], [-1] * (count * (2 if ctx.twin else 1))
    return picks + ([twin[c] for c in picks] if ctx.twin else []), owners


def inside_doors(ctx: Context, plan: Plan, plane, opened, seats, inner: np.ndarray, count: int) -> list[int]:
    """Landing places: all equally deep, and well apart."""
    rng, n = plan.rng, len(plane.provinces)
    free = [i for i in opened if i not in seats]
    deep = inner[:, seats].min(1)
    if ctx.twin:
        free, count = [i for i in free if i < n // 2], count // 2
    scale = max(float(np.max(inner[np.ix_(opened, opened)])), 1e-6)

    def energy(idx) -> float:
        full = idx + [(i + n // 2) % n for i in idx] if ctx.twin else idx
        gap = inner[np.ix_(full, full)] + 99 * np.eye(len(full))
        apart = np.sort(np.minimum(gap.min(1), scale))
        if not plan.hold:        # a shortcut must be short: near one another, but never next door
            far = gap[~np.eye(len(full), dtype=bool)]
            return 3.0 * float(np.clip(2.2 - apart, 0, None).mean()) + 0.5 * float(far.mean()) + 0.2 * float(far.max())
        held = 2.5 * float(np.ptp(deep[full])) - 0.5 * float(deep[full].mean())
        return held - 1.2 * float(apart[0]) - 0.6 * float(apart.mean())

    best, best_e = None, np.inf
    for _ in range(4):
        cur = [int(i) for i in rng.choice(free, count, replace=False)]
        e = energy(cur)
        for _ in range(420):
            new = list(cur)
            new[int(rng.integers(count))] = free[int(rng.integers(len(free)))]
            if len(set(new)) < count:
                continue
            e2 = energy(new)
            if e2 < e:
                cur, e = new, e2
        if e < best_e:
            best, best_e = cur, e
    return best + [(i + n // 2) % n for i in best] if ctx.twin else best


def savings(doors: Doors, outside: np.ndarray, inner: np.ndarray) -> np.ndarray:
    """Marches saved between every two gates by going through the realm."""
    walk = outside[np.ix_(doors.outside, doors.outside)]
    through = inner[np.ix_(doors.inside, doors.inside)] + 2 * GATE_STEP
    return np.where(np.isfinite(walk), walk, 30.0) - through


def match_doors(ctx: Context, plan: Plan, doors: Doors, D, outside, inner, seats) -> None:
    """Decide which gate leads where: even depth for a realm to hold, long shortcuts for all in a crossing."""
    rng, g = plan.rng, len(doors.inside)
    owner, half, players = np.array(doors.owner), g // 2, len(D)
    deep = inner[:, seats].min(1)

    def energy() -> float:
        if plan.hold:
            total = (D[:, doors.outside] + GATE_STEP + deep[doors.inside]).min(1)
            return float(np.ptp(total) + total.std())
        s = savings(doors, outside, inner)
        s[owner[:, None] == owner[None]] = -9
        best = np.array([s[owner == p].max() for p in range(players)])
        return float(-best.mean() - 0.9 * best.min() + 0.8 * best.std())

    e = energy()
    for _ in range(min(120 * g, 1600) if g > 1 else 0):
        a, b = (int(x) for x in rng.integers(0, half if ctx.twin else g, 2))
        if a == b:
            continue
        pairs = [(a, b), (a + half, b + half)] if ctx.twin else [(a, b)]
        for i, j in pairs:
            doors.inside[i], doors.inside[j] = doors.inside[j], doors.inside[i]
        e2 = energy()
        if e2 < e - 1e-9:
            e = e2
            continue
        for i, j in pairs:
            doors.inside[i], doors.inside[j] = doors.inside[j], doors.inside[i]


# -- who and what waits there -----------------------------------------------------------

def muster(host: dict, tier: int, strength: float, rng) -> list[Squad]:
    """A leader and one to three kinds of creature worth about *strength* heavy infantrymen."""
    pool = realm_recipes.ingredients()["units"]
    if strength < 4:
        return []
    leaders, units = host["leaders"], host["units"]
    at = min(len(leaders) - 1, max(0, tier - 1))
    while pool[leaders[at]]["power"] > 0.5 * strength and at:
        at -= 1
    lead = leaders[at]
    budget = max(2.0, strength - pool[lead]["power"])
    # Small fry on the outskirts, the worst at the heart; nothing so big that one alone overshoots.
    odds = np.array([np.exp(-0.9 * abs(3 * i / max(1, len(units) - 1) - tier)) * (pool[u]["power"] < 0.7 * budget) for i, u in enumerate(units)])
    odds = odds if odds.any() else np.eye(len(units))[0]
    kinds = min(int(rng.integers(1, 3)) + (tier >= 2), int((odds > 0).sum()))
    chosen = rng.choice(len(units), kinds, replace=False, p=odds / odds.sum())
    rows = [(units[i], int(np.clip(round(s * budget / pool[units[i]]["power"]), 1, MOST)))
            for i, s in sorted(zip(chosen.tolist(), rng.dirichlet(np.full(kinds, 3.0)).tolist()), reverse=True)]
    # Full squads leave some strength over: call up whatever else this host has, worst first.
    short = budget - sum(pool[u]["power"] * c for u, c in rows)
    for u in reversed(units):
        if short < 0.15 * budget:
            break
        if u not in [r[0] for r in rows] and pool[u]["power"] <= 1.2 * short:
            c = int(np.clip(round(short / pool[u]["power"]), 1, MOST))
            rows.append((u, c))
            short -= c * pool[u]["power"]
    return [Squad(pool[lead]["id"], lead, "", [(pool[u]["id"], u, c) for u, c in rows],
                  round(pool[lead]["power"] + sum(pool[u]["power"] * c for u, c in rows), 1))]


def _root(rng, words) -> str:
    w = str(rng.choice(words["start"])) + (str(rng.choice(words["middle"])) if rng.random() < 0.4 else "")
    end = str(rng.choice(words["end"]))
    return w + (end[1:] if w[-1] == end[0] else end)


def _title(plan: Plan, kind: str) -> str:
    rng, w = plan.rng, plan.spec["names"]
    for _ in range(80):
        noun, adj, root = str(rng.choice(w[kind])), str(rng.choice(w["adjectives"])), _root(rng, w)
        name = [f"The {adj} {noun}", f"{root}'s {noun}", f"{noun} of {root}", f"{root} {noun}"][int(rng.choice(4, p=[.42, .2, .23, .15]))]
        if name not in plan.names and len(name) <= 28:
            break
    else:
        name = f"{root[:20]} {len(plan.names)}"
    plan.names.add(name)
    return name


def tiers(ctx: Context, plan: Plan, plane, opened, seats, doors: Doors, inner, outside) -> dict[int, float]:
    """How bad each province is, 0 to 3. Ways in are all alike."""
    entry = set(doors.inside)
    out: dict[int, float] = {}
    if plan.hold:
        a, b = inner[:, doors.inside].min(1), inner[:, seats].min(1)
        for i in opened:
            t = a[i] / max(a[i] + b[i], 1e-9)
            out[i] = 3 if i in seats else 1 if i in entry else 2 if t > 0.5 else 1 if t > 0.25 else 0
        return out
    # Follow the traffic: every worthwhile shortcut loads the provinces it runs through.
    s = savings(doors, outside, inner)
    adj = [[j for j, k in row if k is not Border.WALL] for row in plane.adjacency()]
    load = np.zeros(len(plane.provinces))
    for x, e in enumerate(doors.inside):
        _, prev = dijkstra(adj, [e], lambda i, j: inner[i, j])
        for y, f in enumerate(doors.inside):
            if x != y and s[x, y] > 0.5:
                for i in walk_back(prev, f):
                    load[i] += s[x, y] ** 1.5
    load = pair_mean(ctx, load)
    rest = sorted((i for i in opened if i not in entry), key=lambda i: (-round(float(load[i]), 6), i))
    for r, i in enumerate(rest):
        q = r / max(1, len(rest))
        out[i] = 0 if load[i] <= 0 else 3 if q < 0.12 else 2 if q < 0.45 else 1
    out.update(dict.fromkeys(entry, 1))
    return out


def furnish(ctx: Context, plan: Plan, plane, opened, seats, doors: Doors, tier: dict[int, float]) -> None:
    """Guardians, sites, wealth, a throne perhaps, and names."""
    rng, spec, prov, twin = plan.rng, plan.spec, plane.provinces, ctx.twin
    table = realm_recipes.ingredients()["sites"]
    entry, half = set(doors.inside), len(prov) // 2
    if "safe_harbour" in plan.twists:
        tier.update(dict.fromkeys(seats, -1))
    if "toll_lord" in plan.twists:
        tier.update(dict.fromkeys(seats, 3.4))
    base, mult = STRENGTH[spec["role"]], plan.might
    todo = [i for i in opened if not twin or i < half]
    side = dict.fromkeys(todo, plan.hosts[0])
    if len(plan.hosts) > 1:
        angle = rng.uniform(0, 2 * np.pi)
        for i in todo:
            if np.cos(angle) * (prov[i].x - plan.aspect / 2) + np.sin(angle) * (prov[i].y - 0.5) > 0:
                side[i] = plan.hosts[1]

    # Whoever knocks first meets the same guard, whichever door it was.
    guard = muster(plan.hosts[0], 1, base[1] * mult * plan.entry, rng)
    for i in todo:
        p, t = prov[i], tier[i]
        if i in entry:
            p.garrison = [replace(s) for s in guard]
        elif t >= 0:
            want = float(np.interp(t, (0, 1, 2, 3, 4), (*base, base[3] * 1.6))) * mult * rng.uniform(0.85, 1.15)
            p.garrison = muster(side[i], int(min(t, 3)), want, rng)
        for s in p.garrison:
            s.name = _root(rng, spec["names"])
            if t >= 3:
                full = f"{s.name}, {'Lord' if rng.random() < 0.5 else 'Warden'} of the {str(rng.choice(spec['names']['adjectives']))}"
                s.name = full if len(full) <= LONGEST else s.name

    def give(i: int, names: list[str], k: int = 1) -> None:
        have = {s[1] for s in prov[i].sites}
        pool = [x for x in names if x not in have]
        for x in rng.permutation(pool)[:k] if pool else []:
            prov[i].sites.append((table[str(x)]["id"], str(x), table[str(x)]["gives"]))

    lists = spec["sites"]
    for i in seats:
        if i in todo:
            give(i, lists["heart"], 2 if len(seats) == 1 else 1)
            if "barracks" not in plan.twists and (plan.hold or rng.random() < 0.5):
                give(i, lists["recruit"])
    if "barracks" in plan.twists and lists["recruit"]:
        one = [str(rng.choice(lists["recruit"]))]                # the same hall behind every door
        for i in sorted(entry & set(todo)):
            give(i, one)
    for i in todo:
        if i not in seats and i not in entry and rng.random() < (0.10, 0.25, 0.60, 0.80)[int(tier[i])]:
            give(i, lists["inner"] if tier[i] >= 2 else lists["outer"])

    rich = _between(rng, spec["wealth"], plan.stray)
    for i in todo:
        p = prov[i]
        p.wealth = round(float(np.clip(rich * (1 + 0.35 * max(0, tier[i]) * plan.hold) * rng.uniform(0.85, 1.15), 0.05, 2.5)), 2)
        p.many_sites = tier[i] >= 2
    for i in seats if plan.crown else ():
        prov[i].throne = True
    if twin:
        for i in todo:
            p, q = prov[i], prov[i + half]
            q.garrison = [replace(s, name=_root(rng, spec["names"])) for s in p.garrison]
            q.sites, q.wealth, q.many_sites = list(p.sites), p.wealth, p.many_sites
    for i in opened:
        prov[i].name = _title(plan, "gate" if i in entry else "heart" if i in seats else "land")
    for p in prov:
        if not p.passable:
            p.name = f"{plan.title[:20]} {p.index + 1}"       # never shown: nobody can stand there


# -- the stage ------------------------------------------------------------------------------

def build(ctx: Context, spec: dict) -> None:
    plan = compose(ctx, spec)
    everyday = [p for p in ctx.planes if not p.realm]
    ordinary = [g for g in ctx.gates if g.plane_a < len(everyday) and g.plane_b < len(everyday)]
    D, outside, cands = Reach(everyday, ordinary).distances(), marches(everyday, ordinary), candidates(ctx)

    def attempt() -> tuple | None:
        found = outside_doors(ctx, plan, D, cands)
        if not found:
            return None
        plane, opened, seats = ground(ctx, plan, len(found[0]))
        inner = marches([plane])
        doors = Doors(list(found[0]), inside_doors(ctx, plan, plane, opened, seats, inner, len(found[0])), found[1])
        match_doors(ctx, plan, doors, D, outside, inner, seats)
        reach = (D[:, doors.outside] + GATE_STEP + (inner[:, seats].min(1)[doors.inside] if plan.hold else 0)).min(1)
        gap = lack = float(np.ptp(reach))
        if not plan.hold and len(D) > 1:             # a crossing must be worth something to everyone
            own, s = D[:, doors.outside].argmin(1), savings(doors, outside, inner)
            np.fill_diagonal(s, -9)
            lack += 2 * max(0.0, GAIN - float(s[own].max(1).min()))
        return lack, gap, plane, opened, seats, inner, doors

    got = attempt()
    if plan.pattern != "doors" and (got is None or got[0] > FAIR):      # sharing would not be fair here
        plan.pattern, plan.entry = "doors", 1.0
        plan.twists = [t for t in plan.twists if t != "great_gate"]
        got = attempt()
    for _ in range(3 if plan.hold else 7):
        if got is None or got[0] <= FAIR:
            break
        again = attempt()
        got = again if again and again[0] < got[0] else got
    if got is None or got[1] > 2 * FAIR:
        ctx.note(f"There was no room for fair gates to {spec['label']}, so this world goes without it.")
        return
    _, _, plane, opened, seats, inner, doors = got
    tier = tiers(ctx, plan, plane, opened, seats, doors, inner, outside)
    furnish(ctx, plan, plane, opened, seats, doors, tier)

    where = [(pi, i) for pi, p in enumerate(everyday) for i in range(len(p.provinces))]
    ctx.gates += [Gate(*where[a], len(ctx.planes), b) for a, b in zip(doors.outside, doors.inside)]
    hosts = " and ".join(h["name"] for h in plan.hosts)
    text = str(plan.rng.choice(spec["story"])).format(name=plan.title, host=hosts, Host=hosts[0].upper() + hosts[1:])
    plane.realm = {
        "key": spec["key"], "label": spec["label"], "role": spec["role"], "gulf": spec["gulf"], "colours": plan.palette, "shape": plan.shape,
        "pattern": plan.pattern, "twists": plan.twists, "hosts": [h["name"] for h in plan.hosts], "danger": plan.danger, "hearts": list(seats),
        "tiers": {int(i): float(t) for i, t in tier.items()}, "story": " ".join([text, *(realm_recipes.TWISTS[t][1] for t in plan.twists)])}
    ctx.planes.append(plane)


@stages.register("realms", order=84, help="Compose the realms beyond: ground, gates, guardians and treasure.")
def realms(ctx: Context) -> None:
    for key in dict.fromkeys(ctx.config.realms):
        build(ctx, registry.realms.get(key))
    if ctx.config.realm_recipe:
        build(ctx, realm_recipes.check(ctx.config.realm_recipe, "custom"))
