"""What a new fort costs, and what each kind of fort does for its land."""
from __future__ import annotations

import struct
from dataclasses import dataclass
from functools import lru_cache

from . import gamedata

FORT_GOLD = 1000
DEARER = 352            # the nation value that says by how many hundredths its forts cost more

ROW, FIRST = 40, struct.pack("<6h", 5, 1000, 1, 50, 15, 200)       # a palisade: months, gold, places, more recruits, share drawn, defence
KINDS = 39                                                          # we have hired in the first 32, and the rest are like the last of those


@dataclass(frozen=True)
class Fort:
    months: int             # to build it, from the kind before it
    gold: int
    places: int             # what its commanders of one month may take together: see Kind.place
    recruits: float         # what it makes of the recruitment points of its land
    draws: float            # the share of the resources next door that it draws in


OPEN = Fort(0, 0, 1, 1.0, 0.0)


@lru_cache(None)
def kind(number: int) -> Fort:
    """The fort of that number on the map, from the game's own table. 0 is open land."""
    if not number:
        return OPEN
    d = gamedata._exe()
    start = d.find(FIRST)
    if start < 0 or not 0 < number <= KINDS:
        raise gamedata.DataError(f"There is no fort {number}, or the game's table of forts was not found.")
    months, gold, places, more, share = struct.unpack_from("<5h", d, start + (number - 1) * ROW)
    return Fort(months, gold, places, 1 + more / 100, share / 100)


def price(nation: int) -> int:
    """1,000 gold, and half as much again for early Pangaea and middle Asphodel, the only two with such a value in the game's tables.
    In recorded games 52 forts of other nations at 1,000 never upset the game's cheat check; both of Asphodel's did, by exactly 500."""
    return FORT_GOLD * (100 + sum(v for k, v in gamedata.nation(nation).values if k == DEARER)) // 100
