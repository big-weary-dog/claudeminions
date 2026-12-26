"""What a new fort costs, and when a nation can pay for a second one. No bot asks here yet."""
from __future__ import annotations

import math

from . import gamedata
from .orders import FORT_GOLD

DEARER = 352            # the nation value that says by how many hundredths its forts cost more


def price(nation: int) -> int:
    """1,000 gold, and half as much again for early Pangaea and middle Asphodel, the only two with such a value in the game's tables.
    In recorded games 52 forts of other nations at 1,000 never upset the game's cheat check; both of Asphodel's did, by exactly 500."""
    return FORT_GOLD * (100 + sum(v for k, v in gamedata.nation(nation).values if k == DEARER)) // 100


def month(now: int, gold: float, income: float, army: float, cost: float, soonest: int = 3) -> int | None:
    """The month in which the gold is there if the capital first buys all the soldiers its resources allow, for *army* gold a month.

    A nation that runs out of resources before gold loses nothing by it, so it should build as soon as this says. None: never,
    because the army takes all of it, and the fort has to be weighed against soldiers.
    """
    if gold >= cost:
        return max(now, soonest)
    spare = income - army
    return max(soonest, now + math.ceil((cost - gold) / spare)) if spare > 0 else None
