"""Theme and stage: a night when the stars came down.

The theme works like any other. The stage drops meteors that turn a province
into a magic-rich crater. It runs for the Starfall theme, or for any theme when
the plugin options contain {"meteors": 3}.
"""
from claudeminions.map_maker.world.graph import bfs
from claudeminions.map_maker.world.model import Terrain, Theme
from claudeminions.map_maker.world.registry import stages, themes

STARFALL = Theme.from_dict({
    "name": "starfall", "label": "Starfall",
    "help": "Quiet moors and black pines, pocked with craters where the magic still hums.",
    "terrain": {"plains": 36, "farm": 9, "forest": 24, "highland": 13, "mountain": 5, "swamp": 5, "waste": 8},
    "temperature": -0.2, "moisture": 0.1, "clustering": 1.1, "many_sites": 0.05,
    "names": "dread", "palette": {"mood": "gloom"},
})
themes.add("starfall", STARFALL, label=STARFALL.label, help=STARFALL.help)


@stages.register("fallen_stars", order=80, help="Meteor craters, each about equally far from its two nearest capitals.")
def fallen_stars(ctx):
    default = max(1, ctx.config.players // 2) if ctx.theme.name == "starfall" else 0
    try:
        count = max(0, min(40, int(ctx.config.options.get("meteors", default))))
    except (TypeError, ValueError):
        ctx.note("The 'meteors' option should be a whole number, so no stars fell.")
        return
    prov, n = ctx.surface.provinces, len(ctx.surface.provinces)
    caps = [p.index for p in prov if p.start is not None]
    if not count or not caps:
        return
    adj = [[j for j, _ in row] for row in ctx.surface.adjacency()]
    away = [bfs(adj, [c]) for c in caps]
    rng = ctx.rng("meteors")
    luck = rng.random(n)

    def unfairness(i):
        d = sorted(a[i] for a in away)
        return (d[1] - d[0] if len(d) > 1 else 0) + luck[i]

    struck = []
    order = sorted((p.index for p in prov if not p.is_water and not p.throne and min(a[p.index] for a in away) >= 2), key=unfairness)
    for i in order:
        if len(struck) >= count:
            break
        if any(bfs(adj, [s])[i] < 3 for s in struck):
            continue
        for j in ([i, (i + n // 2) % n] if ctx.twin else [i]):
            prov[j].terrain, prov[j].many_sites = Terrain.WASTE, True
            prov[j].tags.add("meteor")
            struck.append(j)
    if struck:
        ctx.note(f"{len(struck)} stars fell. Their craters are poor land, rich in magic sites.")


@stages.register("name_craters", order=95, help="Give every crater a name to remember.")
def name_craters(ctx):
    titles = ["Starfall Crater", "The Smoking Pit", "Heavens Wound", "The Glass Bowl", "Wormwood", "The Ninth Star",
              "Embergrave", "The Humming Stone", "Cinder Cradle", "Anvil of the Sky"]
    used = {p.name for p in ctx.surface.provinces}
    for p in ctx.surface.provinces:
        if "meteor" in p.tags:
            free = next((t for t in titles if t not in used), None)
            if free:
                p.name = free
                used.add(free)
