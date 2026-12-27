# Link to the real game

Checked against Dominions 6 version 6.40 on Windows, December 2026.

## What it does

| Call | Purpose |
|---|---|
| `export(world, folder, render)` | Write a map folder the game can load |
| `lint(folder)` | Read it back from disk and list mistakes |
| `find_install()`, `install_map(folder)` | Find the Steam copy, copy a map into its maps folder |
| `check_in_game(folder, turns=3)` | Have the real game create a game on the map and host AI turns |
| `game.economy(log)` | Read each province's real population and resources from a check's log |

`check_in_game` runs the game's own text-only mode. No window opens. It works in a throwaway
folder with its own settings, saves and maps, and only stops processes it started.

It needs two things from you, once:

1. Start the game from Steam at least once, so it has its licence.
2. Make and save one pretender in the game's menu. The check plays a copy of it.

Run both checks: they catch different mistakes. The game refuses broken `#pb` lines, missing
images and cut-short images, but quietly accepts a missing or wrong `#mapsize`, unknown commands and
gates on provinces that do not exist. The linter reports all of those.

## Confirmed by the game

- Border codes, from worlds the game generated: river 2, bridge 16, mountain pass 33,
  mountain wall 36, border of solid rock 4.
- Terrain bits for size, sea, deep, fresh water, forest, farm, swamp, waste, highland, mountain and
  cave, by their effect on 3,286 measured provinces (below).
- Every province of the game's own cave plane carries bit 59; solid rock also carries bit 36.
- The game numbers its own provinces by row, then left to right, and stores rows bottom first.
- Extra planes load from `_plane2.map`, and are numbered after the surface.
- `#gate` pairs join up. Provinces flagged as throne sites got the thrones.
- `#wraparound` and `#hwraparound` work on the surface.
- All 103 nation ids, eras and names.

## Still assumed

- White pixels in a TGA map are numbered bottom row first, and `#pb` rows count from the bottom. Other
  map tools do this and it matches how the game treats its own files, but text mode cannot show it.
  Look at one map in the game: province names should sit on the right provinces.
- `#neighbourspec` 8 for roads comes from the manual.
- `#specstart` and `#teamstart` are written as the manual says and have not been tried in play.
- The winter image is found by its `_winter.tga` name, which appears in the game's program file.

## Worth knowing

- The game's log lists extra planes as not wrapping, even with `#wraparound` in their file. Links across
  the seam still work, but the view probably does not scroll round.
- With default settings the game adds more thrones than a map flags. Set the throne count when you
  create the game.

## Measured land values

Plains are 1.00 (about 11,900 people and 92 resources). Normal-size provinces, middle era.

| Terrain | Population | Resources |
|---|---|---|
| Farm | 1.40 | 0.52 |
| Forest | 0.81 | 1.62 |
| Highland | 0.78 | 1.44 |
| Highland with mountains | 0.70 | 1.86 |
| Swamp | 0.61 | 0.99 |
| Waste | 0.41 | 1.01 |
| Sea | 0.71 | 0.97 |
| Deep sea | 0.52 | 1.22 |
| Kelp | 1.07 | 0.99 |
| Gorge | 0.70 | 1.43 |
| Cave | 0.60 | 0.98 |
| Cave forest | 1.24 | 1.01 |
| Cave highland | 0.39 | 1.96 |
| Drip cave (cave and swamp) | 0.79 | 1.56 |
| Crystal cave (cave and waste) | 0.60 | 0.98 |

Small halves both, large gives 1.5 times both, and fresh water adds about 25% population.
The population shown assumes the log counts in tens.

## Nations

`pforge/data/nations.json` takes ids, eras and names from the game itself. Terrain profiles follow the
homeland preferences in DreamAtlas (MIT licence, https://github.com/DreamTlaloc/DreamAtlas) and
temperature follows illwiki. Capital terrain and ring come from our own rule for each profile.
