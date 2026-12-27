# Plugins

A plugin is a file in `plugins/`. Restart the map maker and what it registers appears in the app and the command line.
Python files starting with `_` are skipped.

**Plugins are ordinary programs with full access to your PC.** Read a friend's plugin before you add it.

## What you can add

| Registry | You provide | It receives |
|---|---|---|
| `landforms` | the shape of the world | `ctx`, returns a `Field` of elevation |
| `layouts` | where capitals go | `ctx, n`, returns `n` rows of x, y |
| `themes` | terrain mix, climate, names, colours | nothing, it is data |
| `stages` | a step in making the world | `ctx`, changes it in place |
| `metrics` | a way to judge a world | an `EvalContext`, returns a `Metric` or `None` |
| `styles` | a way to paint | see `claudeminions/map_maker/paint` |
| `realms` | an extra plane | nothing, it is data |

They live in `claudeminions.map_maker.world.registry`. Built-ins register the same way. Pass `replace=True` to replace one.

## Themes and realms need no Python

Save a theme as a JSON file in `plugins/themes/`. The file name is its id.

```json
{
  "label": "Salt and Iron",
  "help": "Bare flats under black hills.",
  "terrain": {"plains": 45, "farm": 8, "forest": 8, "highland": 14, "mountain": 8, "swamp": 5, "waste": 12},
  "temperature": 0.2,
  "moisture": -0.3
}
```

Terrain numbers are relative weights. Temperature and moisture run from -1 to 1. The themes in
`claudeminions/map_maker/data/themes` show the other options.

Realm recipes go in `plugins/realms/`. See [Realms](realms.md#your-own-realm).

## A landform

```python
import numpy as np
from claudeminions.map_maker.world.noise import Field
from claudeminions.map_maker.world.registry import landforms

@landforms.register("twin_peaks", label="Twin Peaks", water=0.25, help="Two islands, one grudge.")
def twin_peaks(ctx):
    x, y = ctx.xy()
    a = np.exp(-(ctx.dist(x, y, ctx.aspect * 0.25, 0.5) / 0.3) ** 2)
    b = np.exp(-(ctx.dist(x, y, ctx.aspect * 0.75, 0.5) / 0.3) ** 2)
    return Field(np.maximum(a, b) + 0.3 * ctx.noise("shore", 4).data, ctx.aspect)
```

x runs from 0 to `ctx.aspect` and y from 0 to 1, downwards. `ctx.dist` takes the short way round on a wrapping map.
Only high against low matters: the sea level is chosen to give the `water` share.

## A stage

Stages run by their `order`: `slots` 5, `elevation` 10, `sites` 20, `sea` 30, `coasts` 36, `spheres` 37, `climate` 38,
`terrain` 40, `borders` 50, `underworld` 70, `caverns` 72, `thrones` 75, `fair_shares` 80, `realms` 84, `true_twins` 85,
`names` 90.

- Draw random numbers from `ctx.rng("your_name")`. The same seed then gives the same world, and other stages are not disturbed.
- When `ctx.twin` is on, do to province `(i + n // 2) % n` what you do to `i`.
- Read your settings from `ctx.config.options`, filled in under Advanced or with `--options`.
- Leave capitals and the provinces touching them alone unless changing them is the point.

`plugins/fallen_stars.py` is a complete example.

## A metric

```python
from claudeminions.map_maker.world.registry import metrics
from claudeminions.map_maker.judge import Metric

@metrics.register("river_kingdoms", group="Character")
def river_kingdoms(ctx):
    wet = sum(p.fresh_water for _, p in ctx.world.provinces())
    return Metric("river_kingdoms", "Riverlands", "Character", wet, min(1, wet / 20), 0.5,
                  detail=f"{wet} provinces lie on a river.", axis="interest")
```

The score runs from 0 to 1. `axis` is `"balance"` or `"interest"`. Your metric also steers which candidate is kept.
