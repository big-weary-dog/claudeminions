# Game files

Checked against Dominions 6 version 6.40 on Windows.

## Running the game without a window

The game has a text-only mode. `claudeminions/dominions/run_game.py` runs it in a throwaway folder with its own settings,
saves and maps, and only stops processes it started. On Linux the game also ends when the program that runs it is killed. Your real game folder is only read.

It needs two things from you, once:

1. Start the game from Steam, so it has its licence.
2. Make and save one pretender in the game's menu. Checks play a copy of it.

| Call | Purpose |
|---|---|
| `export(world, folder, render)` | Write a map folder the game can load |
| `lint(folder)` | Read it back and list mistakes |
| `find_install()`, `install_map(folder)` | Find the Steam copy, copy a map into its maps folder |
| `check_in_game(folder, turns=3)` | Have the game create a game on the map and host AI turns |

All are in `claudeminions.dominions`. Run both checks, as they catch different mistakes. The game refuses broken `#pb`
lines and missing or cut-short images. It accepts a missing or wrong `#mapsize`, unknown commands and gates on provinces
that do not exist; `lint` reports those.

## Map format

The official references are the [map manual](https://www.illwinter.com/dom6/dom6mapman.pdf) and
[file formats](https://www.illwinter.com/dom6/dom6fileformats.pdf).

- A map is a folder with a `.map` text file and an image of the same base name. [manual]
- Each province is one pure white pixel (255,255,255). [manual]
- Terrain is a bit mask that differs from Dominions 5: mountains 2^23, good throne 2^25, good start 2^26, cave wall 2^36. [manual]
- Borders: 0 normal, 1 pass, 2 river, 4 impassable, 8 road. [manual]
- Extra planes are files ending `_plane2` and so on, joined by matching `#gate` numbers. [manual]
- Deep without sea, and sea with a river, are invalid since 6.18. [patch notes; we read "river" as the fresh water bit]

## Confirmed by the game

- Border codes in worlds the game generated: river 2, bridge 16, mountain pass 33, mountain wall 36, solid rock 4.
- Terrain bits for size, sea, deep, fresh water, forest, farm, swamp, waste, highland, mountain and cave, by their effect on
  3,286 measured provinces.
- Every province of the game's cave plane has bit 59; solid rock also has bit 36.
- The game numbers its own provinces by row, then left to right, and stores rows bottom first.
- Extra planes load from `_plane2.map` and are numbered after the surface.
- `#specstart` fixes who starts where.
- `#gate` pairs join. Provinces flagged as throne sites got the thrones.
- `#wraparound` and `#hwraparound` work on the surface.
- All 103 nation ids, eras and names.

## Still assumed

- White pixels in a TGA map are numbered bottom row first, and `#pb` rows count from the bottom. Other map tools do this and
  it matches the game's own files, but text mode cannot show it. In one map seen on screen, province names should sit on
  the right provinces.
- `#neighbourspec` 8 for roads comes from the manual.
- `#teamstart` is written as the manual says and has not been tried in play.
- The winter image is found by its `_winter.tga` name, which appears in the game's program file.

## Worth knowing

- The game's log lists extra planes as not wrapping, even with `#wraparound`. Links across the seam still work, but the view
  probably does not scroll round.
- By default the game adds more thrones than a map flags. Set the throne count when you create the game.

## Land values

Plains are 1.00, about 11,900 people and 92 resources. Normal-size provinces, middle era.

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

Small halves both, large gives 1.5 times both, and fresh water adds about 25% population. The population figures assume the
game's log counts in tens.

## Nations

`claudeminions/map_maker/data/nations.json` takes ids, eras and names from the game. Terrain profiles follow the homeland
preferences in [DreamAtlas](https://github.com/DreamTlaloc/DreamAtlas) (MIT licence), and temperature follows illwiki.
Capital terrain and ring come from our own rule for each profile.
