"""Balance metrics. Thresholds are design conventions (docs/map-maker/fairness.md), calibrated
against surveys of our own maps. They are not measured win rates."""
from __future__ import annotations

import numpy as np

from ..world.graph import INF, bfs
from ..world.land_value import nations
from ..world.model import Border, Terrain as T
from ..world.registry import metrics
from .context import GATE, EvalContext
from .report import Metric, cv, ramp, tent

RING, LAND, SIM, THRONE, SHAPE, SPECIAL = ("Capital ring", "Territory", "Opening game", "Thrones", "Topology",
                                           "Water and caves")
# What an ordinary ring is worth per province, by kind of nation: (gold, resources).
RING_NORM = {"land": (0.85, 1.35), "water": (0.86, 1.00), "cave": (0.50, 2.00)}
GUARD = 0.3         # rules the generator should always meet: they catch breakage, not quality
ADVERSE = {T.SWAMP, T.WASTE, T.CAVE_WASTE}
YEAR_ROUND = (Border.OPEN, Border.ROAD, Border.BRIDGE)


def relative(ctx: EvalContext, values, norm=None) -> np.ndarray:
    """Each player's value against peers of the same kind; loners against the norm for their kind."""
    v = np.asarray(values, float)
    out = np.ones(len(v))
    for kind in {q.kind for q in ctx.players}:
        idx = [k for k, q in enumerate(ctx.players) if q.kind == kind]
        base = v[idx].mean() if len(idx) > 1 or norm is None else norm[kind]
        out[idx] = v[idx] / base if base > 0 else 1.0
    return out


def low(ctx: EvalContext, rel: np.ndarray, what: str) -> str:
    if not len(rel):
        return ""
    k = int(np.argmin(rel))
    return f"{ctx.label(k)} has the least {what} ({rel[k]:.0%} of par)."


def nation_of(ctx: EvalContext, k: int) -> dict | None:
    ids = getattr(ctx.config, "nations", None)
    return nations().get(int(ids[ctx.players[k].number])) if ids else None


# -- capital ring ----------------------------------------------------------------
@metrics.register("ring_size", group=RING)
def ring_size(ctx):
    sizes = [len(r) for r in ctx.rings]
    if not sizes:
        return None
    want = ctx.config.cap_ring
    off = [abs(s - (max(4, want - 1) if q.kind == "cave" else want)) for s, q in zip(sizes, ctx.players)]
    for k, s in enumerate(sizes):
        if s < 4:
            ctx.fail(f"{ctx.label(k)}'s capital has only {s} usable neighbours.")
    if sizes and max(sizes) - min(sizes) > 2:
        ctx.fail(f"Capital neighbour counts range from {min(sizes)} to {max(sizes)}.")
    return Metric("ring_size", "Capital neighbours", RING, float(np.mean(sizes)), ramp(np.mean(off), 0.8, 0), GUARD,
                  detail=f"Neighbours per capital: {', '.join(map(str, sizes))}.")


@metrics.register("ring_overlap", group=RING)
def ring_overlap(ctx):
    shared = 0
    for a in range(len(ctx.players)):
        for b in range(a):
            both = ctx.rings[a] & ctx.rings[b]
            if both and ctx.rivals(a, b):
                shared += len(both)
                ctx.fail(f"{ctx.label(b)} and {ctx.label(a)} share {len(both)} capital-ring province(s).")
            elif both:
                ctx.warn(f"Allies {ctx.label(b)} and {ctx.label(a)} share a capital ring.")
    return Metric("ring_overlap", "Shared ring provinces", RING, shared, 1.0 if not shared else 0.0, GUARD,
                  status="fail" if shared else "", detail="No rivals share a ring." if not shared else f"{shared} shared.")


@metrics.register("capital_borders", group=RING)
def capital_borders(ctx):
    bad = 0
    for k, q in enumerate(ctx.players):
        plane = ctx.world.planes[q.plane]
        kinds = [b for _, b in plane.adjacency()[q.province.index]]
        # solid rock beside a cave capital is still a closed side
        blocked = sum(b not in YEAR_ROUND for b in kinds)
        bad += blocked
        if len(kinds) - blocked < 4:
            ctx.fail(f"{ctx.label(k)}'s capital has fewer than 4 borders open all year.")
    return Metric("capital_borders", "Blocked capital borders", RING, bad, ramp(bad, 2, 0), GUARD,
                  detail="Every capital border is open all year." if not bad else f"{bad} closed for some or all of the year.")


def ring_rel(ctx, values, which):
    """Ring richness against peers, or against the nation's own usual ring when it is known."""
    v = [float(np.sum(values[sorted(r)])) for r in ctx.rings]
    norm = {k: n[which] * (max(4, ctx.config.cap_ring - 1) if k == "cave" else ctx.config.cap_ring)
            for k, n in RING_NORM.items()}
    return relative(ctx, v, norm)


@metrics.register("ring_gold", group=RING)
def ring_gold(ctx):
    rel = ring_rel(ctx, ctx.gold, 0)
    if not len(rel):
        return None
    if len(rel) and not ctx.config.nations and min(rel) < 0.5:
        ctx.fail(low(ctx, rel, "capital-ring gold"))
    return Metric("ring_gold", "Ring gold evenness", RING, rel.std(), ramp(rel.std(), 0.22, 0.02), 1.5,
                  detail=low(ctx, rel, "ring gold"))


@metrics.register("ring_resources", group=RING)
def ring_resources(ctx):
    rel = ring_rel(ctx, ctx.res, 1)
    if not len(rel):
        return None
    return Metric("ring_resources", "Ring resource evenness", RING, rel.std(), ramp(rel.std(), 0.28, 0.03), 1.0,
                  detail=low(ctx, rel, "ring resources"))


@metrics.register("ring_adversity", group=RING)
def ring_adversity(ctx):
    counts = []
    for k, ring in enumerate(ctx.rings):
        nat = nation_of(ctx, k)
        wanted = [T(t) for t in (nat or {}).get("ring", [])]
        bad = 0
        for i in ring:
            t = ctx.provs[i].terrain
            if t in wanted:
                wanted.remove(t)         # a swamp C'tis asked for is a gift, not a handicap
            elif t in ADVERSE:
                bad += 1
        counts.append(bad)
        if bad >= 3:
            ctx.fail(f"{ctx.label(k)}'s ring has {bad} swamp or waste provinces.")
    worst = max(counts, default=0)
    return Metric("ring_adversity", "Poor land in rings", RING, worst, ramp(worst, 2, 0), 0.5,
                  detail="No unwanted swamp or waste beside a capital." if not worst else
                  f"{ctx.label(int(np.argmax(counts)))} has {worst} swamp or waste neighbours.")


@metrics.register("home_terrain", group=RING)
def home_terrain(ctx):
    """Only judged when nations are chosen: is the terrain they rely on close by?"""
    met, asked, missing = 0.0, 0, []
    for k, q in enumerate(ctx.players):
        nat = nation_of(ctx, k)
        if not nat:
            continue
        ring = [ctx.provs[i].terrain for i in ctx.rings[k]]
        around = {ctx.provs[i].terrain for i in np.nonzero(ctx.hops[k] <= 2)[0]}
        for t in {T(t) for t in nat.get("ring", [])}:
            asked += 1
            if t in ring:
                met += 1
            elif t in around:
                met += 0.6
            else:
                missing.append(f"{ctx.label(k)} lacks {t.value}")
    if not asked:
        return None
    return Metric("home_terrain", "Nations' favoured terrain", RING, met / asked, ramp(met / asked, 0.6, 1.0), 1.5,
                  detail="; ".join(missing) or "Every nation has its favoured terrain within two provinces.")


# -- territory ---------------------------------------------------------------------
@metrics.register("territory_value", group=LAND)
def territory_value(ctx):
    v = ctx.share @ ctx.worth
    if len(v) > 1 and v.min() < 0.55 * v.mean():
        ctx.fail(f"{ctx.label(int(v.argmin()))}'s natural territory is worth {v.min() / v.mean():.0%} of the average.")
    return Metric("territory_value", "Territory value evenness", LAND, cv(v), ramp(cv(v), 0.27, 0.05), 2.5,
                  detail=low(ctx, v / max(v.mean(), 1e-9), "territory value") if len(v) else "")


@metrics.register("territory_size", group=LAND)
def territory_size(ctx):
    v = ctx.share.sum(1)
    for k, s in enumerate(v):
        if s < 6:
            ctx.fail(f"{ctx.label(k)} can reach only {s:.0f} provinces before a rival does.")
    return Metric("territory_size", "Territory size evenness", LAND, cv(v), ramp(cv(v), 0.27, 0.05), 1.5,
                  detail=low(ctx, v / max(v.mean(), 1e-9), "territory") if len(v) else "")


@metrics.register("early_reach", group=LAND)
def early_reach(ctx):
    """Worth of what lies within a few turns' march, discounted by distance and shared with rivals."""
    d = np.where(np.isfinite(ctx.dist), ctx.dist, 99)
    v = (np.clip(1.2 - d / 5.0, 0, 1) * ctx.share) @ ctx.worth
    return Metric("early_reach", "Early expansion evenness", LAND, cv(v), ramp(cv(v), 0.27, 0.05), 2.0,
                  detail=low(ctx, v / max(v.mean(), 1e-9), "early room") if len(v) else "")


# -- opening game --------------------------------------------------------------------
@metrics.register("sim_income", group=SIM)
def sim_income(ctx):
    v = ctx.expansion.final_income
    return Metric("sim_income", "Income after 12 turns", SIM, cv(v), ramp(cv(v), 0.24, 0.04), 2.5,
                  detail=low(ctx, v / max(v.mean(), 1e-9), "simulated income") if len(v) else "")


@metrics.register("sim_provinces", group=SIM)
def sim_provinces(ctx):
    v = ctx.expansion.provinces[:, -1]
    return Metric("sim_provinces", "Provinces after 12 turns", SIM, cv(v), ramp(cv(v), 0.27, 0.05), 1.5,
                  detail=f"{v.min():.1f} to {v.max():.1f} provinces by turn 12." if len(v) else "")


@metrics.register("boxed_in", group=SIM)
def boxed_in(ctx):
    v = ctx.expansion.boxed
    w = float(v.max()) if len(v) else 0.0
    if w > 0.5:
        ctx.warn(f"{ctx.label(int(v.argmax()))} runs out of room by mid-opening.")
    return Metric("boxed_in", "Boxed-in turns", SIM, w, ramp(w, 0.5, 0.0), 0.5,
                  detail="Nobody runs out of land to take in the opening." if w == 0 else
                  f"{ctx.label(int(v.argmax()))} has nothing to take for {w:.0%} of the opening.")


# -- thrones ---------------------------------------------------------------------------
@metrics.register("throne_count", group=THRONE)
def throne_count(ctx):
    n, k = len(ctx.players), len(ctx.thrones)
    want = ctx.config.thrones or n
    score = 1.0 if k == want else ramp(abs(k - want) / max(1, want), 0.5, 0)
    near = {ctx.players[a].node: a for a in range(n)}
    for t in ctx.thrones:
        if t in near:
            ctx.fail(f"{ctx.label(near[t])}'s capital is a throne.")
        for a in range(n):
            if t in ctx.rings[a]:
                ctx.fail(f"A throne sits in {ctx.label(a)}'s capital ring.")
    if n and not k:
        ctx.fail("The map has no thrones.")
    return Metric("throne_count", "Throne count", THRONE, k, score, 0.5, detail=f"{k} thrones for {n} players.")


def throne_distances(ctx) -> np.ndarray:
    d = ctx.dist[:, ctx.thrones]
    return np.where(np.isfinite(d), d, 30.0)


@metrics.register("nearest_throne", group=THRONE)
def nearest_throne(ctx):
    if not ctx.thrones or not ctx.players:
        return None
    near = throne_distances(ctx).min(1)
    gap = float(near.max() - near.min())
    return Metric("nearest_throne", "Distance to nearest throne", THRONE, gap, ramp(gap, 4.0, 0.6), 1.5,
                  detail=f"{near.min():.1f} to {near.max():.1f} marches; {ctx.label(int(near.argmax()))} is furthest.")


@metrics.register("throne_access", group=THRONE)
def throne_access(ctx):
    if not ctx.thrones or not ctx.players:
        return None
    a = np.exp(-throne_distances(ctx) / 3.0).sum(1)
    return Metric("throne_access", "Throne access evenness", THRONE, cv(a), ramp(cv(a), 0.45, 0.06), 1.5,
                  detail=low(ctx, a / max(a.mean(), 1e-9), "throne access"))


@metrics.register("throne_monopoly", group=THRONE)
def throne_monopoly(ctx):
    n = len(ctx.players)
    if not ctx.thrones or n < 2:
        return None
    held = ctx.share[:, ctx.thrones].sum(1)
    need = len(ctx.thrones) // 2 + 1
    top = float(held.max() / need)
    if held.max() >= need and need > 1:
        ctx.fail(f"{ctx.label(int(held.argmax()))} starts with enough thrones nearby to win.")
    even = 1.0 / need
    return Metric("throne_monopoly", "Biggest throne haul", THRONE, top, ramp(top, max(0.8, 2.6 * even), 1.15 * even), 1.0,
                  detail=f"{ctx.label(int(held.argmax()))} has {held.max():.1f} of the {need} thrones needed in its own area.")


# -- topology ----------------------------------------------------------------------------
def rival_gaps(ctx) -> np.ndarray:
    n = len(ctx.players)
    out = np.full(n, INF)
    for a in range(n):
        for b in range(n):
            if a != b and ctx.rivals(a, b):
                out[a] = min(out[a], ctx.hops[a][ctx.caps[b]])
    return out


@metrics.register("capital_spacing", group=SHAPE)
def capital_spacing(ctx):
    g = rival_gaps(ctx)
    g = g[np.isfinite(g)]
    if not len(g):
        return None
    if g.min() < 3:
        ctx.fail(f"Two rival capitals are only {int(g.min())} provinces apart.")
    fair = ramp(g.max() - g.min(), 3, 0)
    return Metric("capital_spacing", "Distance to nearest rival", SHAPE, float(g.min()),
                  0.5 * ramp(g.min(), 2, 4) + 0.5 * fair, 1.5,
                  detail=f"Nearest rival is {int(g.min())} to {int(g.max())} provinces away.")


@metrics.register("rival_count", group=SHAPE)
def rival_count(ctx):
    n = len(ctx.players)
    if n < 3:
        return None
    c = [0] * n
    for (a, b), edges in ctx.frontiers.items():
        if len(edges) >= 2:
            c[a] += 1
            c[b] += 1
    if min(c) == 0:
        ctx.warn(f"{ctx.label(int(np.argmin(c)))} borders no rival.")
    spread = max(c) - min(c)
    return Metric("rival_count", "Rivals bordering each player", SHAPE, float(np.mean(c)),
                  ramp(np.std(c), 1.6, 0.3) * (0.4 if min(c) == 0 else 1.0), 1.0,
                  detail=f"Between {min(c)} and {max(c)} bordering rivals (spread {spread}).")


@metrics.register("seasonal_lock", group=SHAPE)
def seasonal_lock(ctx):
    reach = [bfs(ctx.winter, [c]) for c in ctx.caps]
    for a in range(len(ctx.caps)):
        room = sum(d < INF for d in reach[a])
        if room < 8:
            ctx.fail(f"{ctx.label(a)} is sealed in when rivers and passes close.")
        elif reach[0][ctx.caps[a]] == INF:
            ctx.fail(f"{ctx.label(a)} cannot be reached when rivers and passes close.")
    stuck = sum(1 for i in ctx.usable if ctx.links[i] and not ctx.winter[i])
    share = stuck / max(1, len(ctx.usable))
    return Metric("seasonal_lock", "Provinces cut off by season", SHAPE, share, ramp(share, 0.05, 0), GUARD,
                  detail="Nothing is stranded when passes and rivers close." if not stuck else f"{stuck} stranded for part of the year.")


@metrics.register("connectivity", group=SHAPE)
def connectivity(ctx):
    deg = [len(ctx.links[i]) for i in ctx.usable]
    m = float(np.mean(deg)) if deg else 0.0
    dead = sum(d <= 1 for d in deg) / max(1, len(deg))
    if any(d == 0 for d in deg):
        ctx.fail("A usable province has no way in.")
    return Metric("connectivity", "Average neighbours", SHAPE, m, tent(m, 3.0, 4.4, 5.9, 7.2) * ramp(dead, 0.12, 0.02), 0.5,
                  detail=f"{m:.1f} usable neighbours on average, {dead:.0%} dead ends.")


# -- water and caves -----------------------------------------------------------------------
@metrics.register("home_medium", group=SPECIAL)
def home_medium(ctx):
    """Sea and cave nations need room of their own, but not a private world."""
    ppp = ctx.config.provinces_per_player
    odd = [k for k, q in enumerate(ctx.players) if q.kind != "land"]
    if not odd:
        return None
    scores, texts = [], []
    for k in odd:
        q = ctx.players[k]
        mine = [i for i in np.nonzero(ctx.owner == k)[0]
                if (ctx.wet[i] if q.kind == "water" else ctx.plane_of[i] == q.plane)]
        r = len(mine) / ppp
        if len(mine) < 6:
            ctx.fail(f"{ctx.label(k)} has only {len(mine)} {'sea' if q.kind == 'water' else 'cave'} provinces to itself.")
        scores.append(tent(r, 0.3, 0.5, 0.85, 1.4))
        texts.append(f"{ctx.label(k)}: {len(mine)} {q.kind} provinces")
    return Metric("home_medium", "Home sea and cave size", SPECIAL, len(odd), float(np.mean(scores)), 1.5,
                  detail="; ".join(texts) + ".")


@metrics.register("way_out", group=SPECIAL)
def way_out(ctx):
    """Coasts for sea nations, separate exits for cave nations: contact both ways."""
    odd = [k for k, q in enumerate(ctx.players) if q.kind != "land"]
    if not odd:
        return None
    scores, texts = [], []
    for k in odd:
        q = ctx.players[k]
        if q.kind == "water":
            met = {ctx.owner[j] for i in np.nonzero(ctx.owner == k)[0] if ctx.wet[i] for j in ctx.adj[i]
                   if not ctx.wet[j] and ctx.owner[j] not in (-1, k)}
            texts.append(f"{ctx.label(k)}'s sea touches {len(met)} rival coasts")
            scores.append(ramp(len(met), 0, 2))
        else:
            exits = [i for i in ctx.usable if ctx.plane_of[i] == q.plane and ctx.dist[k][i] < 8
                     and any(kind == GATE for _, kind in ctx.links[i])]
            if not exits:
                ctx.fail(f"{ctx.label(k)} has no way out of the underworld nearby.")
            texts.append(f"{ctx.label(k)} has {len(exits)} nearby exits")
            scores.append(ramp(len(exits), 0, 2))
    return Metric("way_out", "Contact with the wider world", SPECIAL, float(np.mean(scores)), float(np.mean(scores)), 1.0,
                  detail="; ".join(texts) + ".")
