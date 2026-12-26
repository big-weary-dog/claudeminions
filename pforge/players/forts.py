"""What a new fort costs."""
from __future__ import annotations

from . import gamedata

FORT_GOLD = 1000
DEARER = 352            # the nation value that says by how many hundredths its forts cost more


def price(nation: int) -> int:
    """1,000 gold, and half as much again for early Pangaea and middle Asphodel, the only two with such a value in the game's tables.
    In recorded games 52 forts of other nations at 1,000 never upset the game's cheat check; both of Asphodel's did, by exactly 500."""
    return FORT_GOLD * (100 + sum(v for k, v in gamedata.nation(nation).values if k == DEARER)) // 100
