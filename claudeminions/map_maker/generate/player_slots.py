"""Which player numbers start on land, underwater and underground."""
from __future__ import annotations

from ..world.config import MapConfig
from ..world.land_value import nations
from ..world.registry import stages
from .context import Context


def nation_home(nation_id: int, underworld: bool) -> str:
    home = nations().get(int(nation_id), {}).get("home", "land")
    if home == "water":
        return "water"
    return "cave" if home == "cave" and underworld else "land"


def resolve(config: MapConfig) -> MapConfig:
    """When nations are named, they decide how many water and cave starts there are."""
    if not config.nations:
        return config
    homes = [nation_home(n, config.underworld) for n in config.nations]
    return config.replace(water_players=homes.count("water"), cave_players=homes.count("cave"))


@stages.register("slots", order=5, help="Decide which players start on land, in the sea and underground.")
def slots(ctx: Context) -> None:
    cfg = ctx.config
    everyone = list(range(cfg.players))
    if cfg.nations:
        homes = [nation_home(n, cfg.underworld) for n in cfg.nations]
        ctx.data["slots"] = {k: [p for p in everyone if homes[p] == k] for k in ("land", "water", "cave")}
        return
    cave = everyone[cfg.players - cfg.cave_players:]
    # Surface water players are matched to the lowest-lying capitals later on, so
    # the split between land and water here only holds until the sea stage.
    surface = everyone[: cfg.players - cfg.cave_players]
    ctx.data["slots"] = {"land": surface[cfg.water_players:], "water": surface[: cfg.water_players], "cave": cave}


@stages.register("true_twins", order=85, help="Under twin symmetry, re-copy one half onto the other.")
def true_twins(ctx: Context) -> None:
    """Stages, plugins included, may forget the other half. This makes the promise hold anyway."""
    if not ctx.twin:
        return
    for plane in ctx.planes:
        half = len(plane.provinces) // 2
        for p in plane.provinces[:half]:
            q = plane.provinces[p.index + half]
            for key in ("terrain", "size", "fresh_water", "warmer", "colder", "many_sites", "throne", "no_start"):
                setattr(q, key, getattr(p, key))
            q.tags = set(p.tags)
        for (a, b), kind in list(plane.borders.items()):
            k = tuple(sorted(((a + half) % (2 * half), (b + half) % (2 * half))))
            if (a, b) < k:
                plane.borders[k] = kind


def seat_players(ctx: Context) -> None:
    """Match player numbers to surface capitals once we know which ones are underwater."""
    s = ctx.data["slots"]
    rows = range(len(ctx.capitals))
    if ctx.config.nations:
        land, water = iter(s["land"]), iter(s["water"])
        ctx.cap_players = [next(water) if r in ctx.water_caps else next(land) for r in rows]
    else:       # keep numbering in map order, so neighbours have consecutive numbers
        ctx.cap_players = list(rows)
        s["water"] = [r for r in rows if r in ctx.water_caps]
        s["land"] = [r for r in rows if r not in ctx.water_caps]
    for row, i in enumerate(ctx.data["cap_index"]):
        ctx.surface.provinces[i].start = ctx.cap_players[row]
