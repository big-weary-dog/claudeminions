"""What a player knows and owns in one month, as plain data for the report of a game. Nothing in here is hidden from that player.

    sight(view, far)    # {"mine": {...}, "near": {...}, "rivals": {...}, "income": ..., "research": {...}, ...}

`soldier_trace.Watch` keeps it for every month of a traced game, and bot_lab/game_report.py draws it.
"""
from __future__ import annotations

from collections.abc import Iterable

from ..bot.questions import land_production
from ..dominions import game_tables


def sight(view, far: Iterable[int] = ()) -> dict:
    """"near" has the lands beside ours, and those *far* ones that somebody could reach this month."""
    f, mine, near = view.orders, {}, {}
    for n in sorted(view.mine):
        now = view.reports[n]
        mine[str(n)] = {k: v for k, v in (("fort", now.fort), ("building", now.building and (now.months or 1)), ("lab", now.lab), ("temple", now.temple), ("throne", now.throne)) if v}
    for n in sorted({m for own in view.mine for m in view.near(own)}.union(far) - view.mine):
        now = view.reports[n]
        seen = now.scouted
        near[str(n)] = {"holder": view.holders.get(n), "seen": seen.units if seen else None, "kinds": [game_tables.kind(k).name for k in seen.kinds] if seen else [],
                        "guess": round(view.averages.get(n, 0)), "throne": bool(now.throne), "fort": bool(now.fort)}
    return {"mine": mine, "near": near, "rivals": {str(n): who for n, who in view.holders.items() if (who or 0) > 4 and n not in view.mine},
            "income": land_production.income(view), "research": {k: v for k, v in f.research.items() if v}, "studying": f.studying, "gems": {k: v for k, v in f.gems.items() if v}}
