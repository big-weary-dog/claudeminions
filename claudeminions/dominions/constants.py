"""Dominions 6 numbers. Each value notes where our confidence comes from.

manual  = Illwinter map manual 6.26
shipped = seen in map files bundled with the game itself (6.40)
game    = seen in a world the game's own generator made (6.40)
"""
from ..map_maker.world.model import Border, Terrain as T

SMALL = 1                 # manual, shipped
LARGE = 2                 # manual, shipped
SEA = 4                   # manual, shipped
FRESH_WATER = 8           # manual
HIGHLAND = 16             # manual (gorge under water)
SWAMP = 32                # manual
WASTE = 64                # manual
FOREST = 128              # manual (kelp under water)
FARM = 256                # manual
NO_START = 512            # manual
MANY_SITES = 1024         # manual
DEEP = 2048               # manual, shipped; only legal together with SEA
CAVE = 4096               # manual
MOUNTAINS = 1 << 23       # manual, game (this was 1 << 22 in Dominions 5)
GOOD_THRONE = 1 << 25     # manual
GOOD_START = 1 << 26      # manual
BAD_THRONE = 1 << 27      # manual, shipped
WARMER = 1 << 30          # manual
COLDER = 1 << 31          # manual
CAVE_WALL = 1 << 36       # manual, game
UNDERGROUND = 1 << 59     # game: set on every province of the cave plane, rock included

TERRAIN_MASK: dict[T, int] = {
    T.PLAINS: 0,
    T.FARM: FARM,
    T.FOREST: FOREST,
    T.HIGHLAND: HIGHLAND,
    T.MOUNTAIN: MOUNTAINS | HIGHLAND,
    T.SWAMP: SWAMP,
    T.WASTE: WASTE,
    T.SEA: SEA,
    T.DEEP: SEA | DEEP,
    T.KELP: SEA | FOREST,
    T.GORGE: SEA | HIGHLAND,
    T.CAVE: CAVE,
    T.CAVE_FOREST: CAVE | FOREST,
    T.CAVE_HIGHLAND: CAVE | HIGHLAND,
    T.CAVE_SWAMP: CAVE | SWAMP,
    T.CAVE_WASTE: CAVE | WASTE,
    T.CAVE_WALL: CAVE_WALL,
}

# #neighbourspec values. All but ROAD were seen in worlds the game generated;
# 32 marks a mountain border, so 33 is a mountain pass and 36 a mountain wall.
BORDER_SPEC: dict[Border, int] = {
    Border.OPEN: 0,
    Border.PASS: 33,
    Border.RIVER: 2,
    Border.WALL: 36,
    Border.ROAD: 8,       # manual
    Border.BRIDGE: 16,
}
MOST_PEOPLE = 50_000       # manual
PLAINS_PEOPLE = 11_900     # game: average population of an ordinary plains province
ROCK_SPEC = 4             # game: any border touching cave wall
DOM_VERSION = 600
MIN_IMAGE = 256           # manual
MAX_PLANES = 8            # manual
SIGNATURE = "-- Made by claudeminions"
