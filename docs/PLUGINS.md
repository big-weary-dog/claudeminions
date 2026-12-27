# Writing plugins

A plugin is a Python file in `plugins/`. Restart the forge and whatever it registers appears in the app and the command line. Files starting with `_` are skipped.

Plugins are ordinary programs with full access to your PC. Only add ones you trust, and read a friend's plugin before you drop it in.

## What you can add

| Registry | You provide | It receives |
|---|---|---|
| `landforms` | the shape of the world | `ctx`, returns a `Field` of elevation |
| `layouts` | where capitals go | `ctx, n`, returns `n` rows of x, y |
| `themes` | terrain mix, climate, names, colours | nothing, it is data |
| `stages` | a step in the forging | `ctx`, changes it in place |
| `metrics` | a way to judge a world | an `EvalContext`, returns a `Metric` or `None` |
| `styles` | a way to paint | see `pforge/render` |
| `realms` | an extra plane | nothing, it is data |

All of them live in `pforge.core.registry`, and built-ins register the same way. Pass `replace=True` to swap a built-in for your own.

## A theme needs no Python

Save a JSON file in `plugins/themes/`. The file name becomes the theme's id.

```json
{
  "label": "Salt and Iron",
  "help": "Bare flats under black hills.",
  "terrain": {"plains": 45, "farm": 8, "forest": 8, "highland": 14, "mountain": 8, "swamp": 5, "waste": 12},
  "temperature": 0.2,
  "moisture": -0.3
}
```

Terrain numbers are relative weights. Temperature and moisture run from -1 to 1. The built-in themes in `pforge/data/themes` show the remaining options.

## A realm needs no Python either

Save a recipe in `plugins/realms/`. [REALMS.md](REALMS.md) has a short example and every entry.

## A landform

```python
import numpy as np
from pforge.core.field import Field
from pforge.core.registry import landforms

@landforms.register("twin_peaks", label="Twin Peaks", water=0.25, help="Two islands, one grudge.")
def twin_peaks(ctx):
    x, y = ctx.xy()
    a = np.exp(-(ctx.dist(x, y, ctx.aspect * 0.25, 0.5) / 0.3) ** 2)
    b = np.exp(-(ctx.dist(x, y, ctx.aspect * 0.75, 0.5) / 0.3) ** 2)
    return Field(np.maximum(a, b) + 0.3 * ctx.noise("shore", 4).data, ctx.aspect)
```

x runs from 0 to `ctx.aspect` and y from 0 to 1, downwards. `ctx.dist` takes the short way round when the map wraps. Only high versus low matters, because the forge picks the sea level that gives the `water` share.

## A stage

Stages run in `order`:

`slots` 5, `elevation` 10, `sites` 20, `sea` 30, `spheres` 35, `climate` 38, `terrain` 40, `borders` 50, `underworld` 70, `thrones` 75, `realms` 84, `names` 90.

- Draw random numbers from `ctx.rng("your_name")`. The same seed then always gives the same world, and your stage does not disturb the others.
- When `ctx.twin` is on, do the same to province `i` and to `(i + n // 2) % n`, or the two halves stop matching.
- Read settings from `ctx.config.options`. People fill that in under Advanced, or with `--options`.
- Leave capitals and the provinces touching them alone unless changing them is the point.

`plugins/fallen_stars.py` is a complete example.

## A metric

```python
from pforge.core.registry import metrics
from pforge.evaluate import Metric

@metrics.register("river_kingdoms", group="Character")
def river_kingdoms(ctx):
    wet = sum(p.fresh_water for _, p in ctx.world.provinces())
    return Metric("river_kingdoms", "Riverlands", "Character", wet, min(1, wet / 20), 0.5,
                  detail=f"{wet} provinces lie on a river.", axis="interest")
```

The score runs from 0 to 1. `axis` is `"balance"` or `"interest"`. Your metric also steers which candidate the forge keeps.
