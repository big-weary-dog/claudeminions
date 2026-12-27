"""Score a finished world: is it fair, and is it worth playing on?

Balance and interest are kept apart on purpose. A single blended score would
drift towards bland symmetric maps.

Add a metric from a plugin with::

    @metrics.register("my_metric", group="Mine")
    def my_metric(ctx):            # an EvalContext
        return Metric("my_metric", "My metric", "Mine", value, score, weight)

Return None when it does not apply. ``ctx.fail(text)`` marks a map unusable.
"""
from __future__ import annotations

import numpy as np

from ..world.model import World
from ..world.registry import metrics
from . import balance as _balance, interest as _interest, realms as _realms  # noqa: F401  (registers the built-ins)
from .context import EvalContext
from .report import Metric, Report

WORST_WEIGHT = 0.30       # how much of the balance score rests on the unluckiest player
HARD_CAP = 40.0           # a map with a hard failure can never look respectable


def _mean(items: list[Metric]) -> float:
    w = sum(m.weight for m in items)
    return sum(m.score * m.weight for m in items) / w if w else 0.0


def player_table(ctx: EvalContext) -> list[dict]:
    """Per-player numbers, with every factor also shown relative to par (1.0)."""
    if not ctx.players:
        return []
    sim = ctx.expansion
    territory = ctx.share @ ctx.worth
    raw = {
        "ring gold": _balance.ring_rel(ctx, ctx.gold, 0),
        "ring resources": _balance.ring_rel(ctx, ctx.res, 1),
        "territory value": territory / max(territory.mean(), 1e-9),
        "opening income": sim.final_income / max(sim.final_income.mean(), 1e-9),
    }
    importance = {"ring gold": 0.8, "ring resources": 0.4, "territory value": 1.2, "opening income": 1.4}
    if ctx.thrones:
        d = _balance.throne_distances(ctx)
        access = np.exp(-d / 3.0).sum(1)
        raw["throne access"] = access / max(access.mean(), 1e-9)
        importance["throne access"] = 0.5
    gaps = _balance.rival_gaps(ctx)
    total = sum(importance.values())
    out = []
    for k, q in enumerate(ctx.players):
        rel = {name: float(v[k]) for name, v in raw.items()}
        standing = sum(importance[n] * min(1.5, v) for n, v in rel.items()) / total
        # Income is an outcome. Name it only when no cause underneath falls as short.
        weak = min((n for n in rel if n != "opening income"), key=lambda n: (rel[n] - 1) * importance[n])
        if rel["opening income"] < rel[weak]:
            weak = "opening income"
        out.append({
            "player": q.number, "kind": q.kind, "team": q.team, "plane": q.plane, "province": q.province.index,
            "ring_size": len(ctx.rings[k]), "territory": float(ctx.share[k].sum()), "territory_value": float(territory[k]),
            "provinces_by_turn": sim.provinces[k].tolist(), "income_by_turn": sim.income[k].tolist(),
            "boxed_in": float(sim.boxed[k]), "thrones_taken": float(sim.thrones[k]),
            "nearest_throne": float(d[k].min()) if ctx.thrones else None,
            "nearest_rival": float(gaps[k]) if np.isfinite(gaps[k]) else None,
            "relative": rel, "standing": standing, "weakness": weak,
        })
    return out


def evaluate(world: World) -> Report:
    ctx = EvalContext(world)
    found: list[Metric] = []
    for name in metrics.names():
        got = metrics.get(name)(ctx)
        found += got if isinstance(got, list) else [got] if got is not None else []
    players = player_table(ctx)
    worst = None
    fair = [m for m in found if m.axis == "balance"]
    score = _mean(fair)
    if players:
        p = min(players, key=lambda q: (q["standing"], q["player"]))
        worst = {"player": p["player"], "standing": p["standing"], "reason":
                 f"Player {p['player'] + 1} has the weakest start overall ({p['standing']:.0%} of par), mostly down to "
                 f"{p['weakness']} at {p['relative'][p['weakness']]:.0%} of par."}
        m = Metric("worst_start", "Unluckiest player", "Overall", p["standing"],
                   min(1.0, max(0.0, (p["standing"] - 0.76) / 0.21)), 0.0, detail=worst["reason"])
        found.append(m)
        score = (1 - WORST_WEIGHT) * score + WORST_WEIGHT * m.score
    else:
        ctx.fail("The map has no capitals.")
        score = 0.0
    bal = 100 * score
    if ctx.hard:
        bal = min(bal, HARD_CAP)
    fun = 100 * _mean([m for m in found if m.axis == "interest"])
    return Report(round(bal, 1), round(fun, 1), ctx.hard, ctx.warnings, found, players, worst)


__all__ = ["evaluate", "Report", "Metric", "EvalContext"]
