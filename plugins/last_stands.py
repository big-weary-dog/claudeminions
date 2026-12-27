"""Metric: does this world have places where a small army could hold off a horde?

A last stand is a province with exactly two ways in or out, both of which matter:
hills, a pass or a bridge you would want to defend. One to two per player is ideal.
"""
from claudeminions.map_maker.judge import Metric
from claudeminions.map_maker.world.model import Border, Terrain
from claudeminions.map_maker.world.registry import metrics

STRONG = {Terrain.HIGHLAND, Terrain.MOUNTAIN, Terrain.FOREST, Terrain.SWAMP, Terrain.CAVE_HIGHLAND}


@metrics.register("last_stands", group="Character")
def last_stands(ctx):
    found = []
    for plane in ctx.world.planes:
        for p, row in zip(plane.provinces, plane.adjacency()):
            ways = [(j, b) for j, b in row if b not in (Border.WALL, Border.RIVER) and plane.provinces[j].passable]
            guarded = p.terrain in STRONG or any(b in (Border.PASS, Border.BRIDGE) for _, b in ways)
            if p.passable and not p.is_water and p.start is None and len(ways) == 2 and guarded:
                found.append(p.name)
    per_player = len(found) / max(1, ctx.world.config.players)
    score = min(1.0, per_player) if per_player <= 2 else max(0.3, 1 - 0.2 * (per_player - 2))
    text = f"Places to hold the line: {', '.join(found[:3])}{' and more' if len(found) > 3 else ''}." if found \
        else "Nowhere for a small army to make a stand."
    return Metric("last_stands", "Last stands", "Character", len(found), score, 0.5, detail=text, axis="interest")
