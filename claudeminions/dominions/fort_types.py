"""What forts, laboratories and temples cost, and what each kind of fort does for its land."""
from __future__ import annotations

import struct
from dataclasses import dataclass
from functools import lru_cache

from . import game_tables

FORT_GOLD, HOUSE_GOLD = 1000, 600                   # a new fort, and a laboratory or a temple, for most nations
DEARER = 352                                        # the nation value that says by how many hundredths its forts cost more
HEIGHT = 351                                        # and how often they can be raised, where that is not the usual for the era
MASON = 594                                         # the value of commanders who can raise a fort once more than others
OWN = {"lab": (134, 387), "temple": (133, 388)}     # and those with its own price of a laboratory or temple: anywhere, and in forests

ROW, FIRST = 40, struct.pack("<6h", 5, 1000, 1, 50, 15, 200)       # a palisade: months, gold, places, more recruits, share drawn, defence
KINDS = 39                                                          # we have hired in the first 32, and the rest are like the last of those


@dataclass(frozen=True)
class Fort:
    months: int             # to build it, from the kind before it
    gold: int
    places: int             # what its commanders of one month may take together: see Kind.place
    recruits: float         # what it makes of the recruitment points of its land
    draws: float            # the share of the resources next door that it draws in
    grows: int = 0          # the kind that it can be raised to, 0 if none
    walls: int = 0          # what a siege has to take off them before it can be stormed
    guards: int = 0         # how strong the fort's own men are, 10 for a palisade to 40 for a citadel
    ice: bool = False       # it draws a tenth more or less of its share for each degree above or below a cold of 3


# What scouts call each kind. The order is that of the names in the Linux program; 1, 2, 3, 10, 13, 15, 16 and 17 were also seen in our games.
NAMES = {"Palisades": 1, "Fortress": 2, "Castle": 3, "Citadel": 4} | {name: 10 + n for n, name in enumerate((
    "Bramble Fort", "City Palisades", "Walled City", "Fortified City", "Great Walled City", "Giant Palisades", "Giant Fortress", "Giant Castle", "Giant Citadel",
    "Grand Citadel", "Ice Walls", "Ice Fortress", "Ice Castle", "Ice Citadel"))}

OPEN = Fort(0, 0, 1, 1.0, 0.0)


@lru_cache(1)
def _table() -> int:
    """Where the game's table of forts starts, below zero if it was not found."""
    return game_tables._exe().find(FIRST)


@lru_cache(None)
def kind(number: int) -> Fort:
    """The fort of that number on the map, from the game's own table. 0 is open land."""
    if not number:
        return OPEN
    d, start = game_tables._exe(), _table()
    if start < 0 or not 0 < number <= KINDS:
        raise game_tables.DataError(f"There is no fort {number}, or the game's table of forts was not found.")
    months, gold, places, more, share, walls, _, guards, grows = struct.unpack_from("<9h", d, start + (number - 1) * ROW)
    ice = d[start + (number - 1) * ROW + 22] & 8 > 0
    return Fort(months, gold, places, 1 + more / 100, share / 100, grows, walls, guards, ice)


@lru_cache(None)
def _raised(number: int) -> int:
    """How often a palisade was raised to get this kind of fort."""
    below = next((n for n in range(1, KINDS + 1) if n != number and kind(n).grows == number), 0)
    return 1 + _raised(below) if below else 0


def after(nation: int, standing: int, builder: int = 0) -> int:
    """The kind of fort that comes next where *standing* is, 0 if the nation can build no higher. A fortress is as high as most go in the early
    era, a castle in the middle one, a citadel in the late one. In games staged for it, the game refused the step above. That a mason as
    *builder* gets one step further is from the manual only."""
    if not standing:
        return 1
    who = game_tables.nation(nation)
    height = next((v for k, v in who.values if k == HEIGHT), who.era) + (game_tables.kind(builder).value(MASON) > 0 if builder else 0)
    return kind(standing).grows if _raised(standing) < height else 0


def price(nation: int, standing: int = 0) -> int:
    """The gold for a new fort, or for the next step of the kind that stands. Half as much again for early Pangaea and middle Asphodel, the
    only two with such a value. In games staged for it the program charged exactly this."""
    return kind(kind(standing).grows if standing else 1).gold * (100 + sum(v for k, v in game_tables.nation(nation).values if k == DEARER)) // 100


def house(nation: int, what: str, forest: bool = False) -> int:
    """The gold for a "lab" or a "temple". Arcoscephale has cheap laboratories, Man cheap temples, Pangaea cheap temples in forests, and so on."""
    own, anywhere = dict(game_tables.nation(nation).values), OWN[what]
    return min([own[k] for k in anywhere[:1 + forest] if k in own], default=HOUSE_GOLD)
