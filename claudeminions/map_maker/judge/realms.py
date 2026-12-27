"""Are the realms beyond fair to reach, and do their shortcuts really save marching?

Everything here is measured on the finished map with the evaluator's own movement costs, in plains steps.
Guardians are only described: how strong they truly are is something the arena has to tell.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..world import land_value
from ..world.graph import dijkstra
from ..world.model import Border, Plane
from ..world.registry import metrics
from .context import GATE_EXTRA, PLAINS_STEP, EvalContext
from .report import Metric, ramp

GROUP = "Realms"
FAR = 30.0                   # stands for "cannot be walked at all"


@dataclass
class RealmView:
    plane: Plane
    gates: list[tuple[int, int]]       # (everyday node, province in the realm)
    reach: np.ndarray                  # per player: capital to the prize (the nearest heart, or for a crossing the nearest gate)
    walk: np.ndarray                   # gate to gate through the everyday world
    through: np.ndarray                # gate to gate through the realm
    saved: np.ndarray                  # per player: most marches saved from their own nearest gate


def _view(ctx: EvalContext, pi: int, plane: Plane) -> RealmView:
    gates = [(ctx.offsets[a] + p, q) for g in ctx.full.gates for a, p, b, q in
             ((g.plane_a, g.prov_a, g.plane_b, g.prov_b), (g.plane_b, g.prov_b, g.plane_a, g.prov_a)) if b == pi and a < len(ctx.offsets)]
    if not gates:
        return RealmView(plane, [], np.full(len(ctx.players), np.inf), np.zeros((0, 0)), np.zeros((0, 0)), np.zeros(len(ctx.players)))
    adj: list[list[int]] = [[] for _ in plane.provinces]
    for (a, b), kind in plane.borders.items():
        if kind is not Border.WALL and plane.provinces[a].passable and plane.provinces[b].passable:
            adj[a].append(b), adj[b].append(a)
    half = [land_value.VALUES[p.terrain][2] for p in plane.provinces]
    outer, ends = [o for o, _ in gates], [q for _, q in gates]
    inside = np.array([dijkstra(adj, [q], lambda i, j: (half[i] + half[j]) / PLAINS_STEP)[0] for q in ends])
    knock = np.array([(land_value.VALUES[ctx.provs[o].terrain][2] + half[q]) / PLAINS_STEP + GATE_EXTRA for o, q in gates])
    walk = np.minimum(np.array([dijkstra(ctx.adj, [o], ctx.cost_for(False))[0] for o in outer])[:, outer], FAR)
    through = inside[:, ends] + knock[:, None] + knock[None]
    d = ctx.dist[:, outer]
    goal = inside[:, plane.realm["hearts"]].min(1) if plane.realm["role"] == "hold" else np.zeros(len(gates))
    gain = np.where(np.eye(len(gates), dtype=bool), 0.0, walk - through)
    return RealmView(plane, gates, (d + knock + goal).min(1), walk, through, np.maximum(gain[d.argmin(1)].max(1), 0))


def views(ctx: EvalContext) -> list[RealmView]:
    if not hasattr(ctx, "_realm_views"):
        ctx._realm_views = [_view(ctx, pi, plane) for pi, plane in enumerate(ctx.full.planes) if plane.realm]
    return ctx._realm_views


def strength(plane: Plane) -> dict[str, float]:
    """Estimated guards per province, in ordinary heavy infantrymen."""
    each = [sum(s.power for s in p.garrison) for p in plane.provinces if p.passable]
    return {"least": min(each), "most": max(each), "total": float(sum(each))}


@metrics.register("realm_access", group=GROUP)
def realm_access(ctx):
    out = []
    for v in views(ctx):
        realm = v.plane.realm
        if not np.isfinite(v.reach).all():
            ctx.fail(f"{v.plane.name} cannot be reached by every nation.")
            continue
        gap = float(np.ptp(v.reach))
        far, near = ctx.label(int(v.reach.argmax())), ctx.label(int(v.reach.argmin()))
        goal = f"The heart of {v.plane.name}" if realm["role"] == "hold" else f"The nearest gate to {v.plane.name}"
        out.append(Metric(f"realm_access_{realm['key']}", f"Way into {realm['label']}", GROUP, gap, 1 - ramp(gap, 0.8, 5.0), 0.6,
                          detail=f"{goal} is {v.reach.mean():.1f} marches from a capital on average. {far} walks {gap:.1f} further than {near}."))
    asked = len(set(ctx.config.realms)) + bool(ctx.config.realm_recipe)
    if len(views(ctx)) < asked:             # so that a candidate which found room for all of them wins
        out.append(Metric("realms_missing", "Realms left out", GROUP, asked - len(views(ctx)), 0.0, 0.8,
                          detail="There was no fair place for every gate. More provinces per player will help."))
    return out or None


@metrics.register("realm_shortcut", group=GROUP, axis="interest")
def realm_shortcut(ctx):
    out = []
    for v in views(ctx):
        realm = v.plane.realm
        if realm["role"] != "crossing" or len(v.gates) < 2:
            continue
        a, b = np.unravel_index(np.argmax(v.walk - v.through), v.walk.shape)
        mean = float(v.saved.mean())
        road = f"{v.walk[a, b]:.1f}" if v.walk[a, b] < FAR else "far longer, or cannot go at all"
        out.append(Metric(f"realm_shortcut_{realm['key']}", f"Shortcuts through {realm['label']}", GROUP, mean, ramp(mean, 0.5, 4.0), 0.8, axis="interest",
                          detail=f"The best crossing takes {v.through[a, b]:.1f} marches where the road takes {road}. "
                                 f"From their own nearest gate, nations save up to {v.saved.min():.1f} to {v.saved.max():.1f}."))
    return out or None


@metrics.register("realm_prize", group=GROUP, axis="interest")
def realm_prize(ctx):
    """A realm is worth a war when it holds things the surface does not."""
    out = []
    for v in views(ctx):
        realm, op, s = v.plane.realm, [p for p in v.plane.provinces if p.passable], strength(v.plane)
        kinds, n = {x[0] for p in op for x in p.sites}, sum(len(p.sites) for p in op)
        text = (f"{n} known magic sites of {len(kinds)} kinds{', and a throne' if any(p.throne for p in op) else ''}. "
                f"Guards run from about {s['least']:.0f} to {s['most']:.0f} heavy infantrymen per province, which is an estimate.")
        out.append(Metric(f"realm_prize_{realm['key']}", f"Prizes of {realm['label']}", GROUP, len(kinds), ramp(len(kinds), 0.0, 6.0), 0.4,
                          axis="interest", detail=text))
    return out or None