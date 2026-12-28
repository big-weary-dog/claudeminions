"""What each sort of soldier does in a battle: where they stand, what they wait for and whom they go for.

    role(131)                               # "fly", for a Spire Horn Warrior
    ORDERS["fly"]                           # over the lines, at the commanders

Which orders are best was found out with `scripts/drill_armies.py tactics`. The results are in docs/bot/findings.md.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from functools import lru_cache
from typing import NamedTuple

from ..dominions import game_tables
from . import matchups


class Orders(NamedTuple):
    order: str
    target: str
    formation: str
    x: int                      # towards the foe
    y: int


ORDERS = {
    "line": Orders("hold and attack", "closest", "line", 5, 0),
    "shoot": Orders("fire", "closest", "line", -3, 0),
    "ride": Orders("attack", "rearmost", "box", 3, 9),
    "fly": Orders("fly and attack", "commanders", "box", 5, -9),        # without their leaders the others run
    "trample": Orders("attack", "closest", "line", 14, 0),              # ahead of everybody, for they walk over friends as well
}
# How many of itself one of ours counts for with these orders, next to the plain fight that `matchup` works out
COUNTS = {"fly": 1.9}
FEWEST = {"shoot": 4, "ride": 4, "fly": 8, "trample": 2}                # any fewer cannot stand alone and join the line
# Squads that somebody of that leadership leads without the men losing heart (docs/dominions/battle-rules.md, "Morale and rout")
EASY = {200: 5, 150: 4, 100: 3, 50: 2}
MOST = 3                        # squads for those who go for the commanders: a fourth won no more, in 2 x 222 staged fights
LEAST = 5                       # men in each: as few did well, and four or fewer run sooner
# Independents whose commander stands in front of them, 4 squares forward, where all others stand behind their men: the two sorts of Barbarians.
# Read from the starts of the battles of 120 games; `garrison_lines.post` puts them there on a stage. More squads of fliers find no more commanders there (docs/bot/findings.md, "Flyers in several squads").
LED_FROM_THE_FRONT = frozenset((139, 140))


@lru_cache(None)
def role(kind: int) -> str:
    """The part a sort of troops plays."""
    k = game_tables.kind(kind)
    mount = k.value(game_tables.MOUNT)
    if k.tramples or mount > 0 and game_tables.kind(mount).tramples:
        return "trample"
    if matchups.shoots(kind):
        return "ride" if mount > 0 else "shoot"
    return "fly" if k.flies else "ride" if mount > 0 else "line"


def counts(kind: int) -> float:
    return COUNTS.get(role(kind), 1.0)


def easy(leads: int) -> int:
    return next((n for least, n in EASY.items() if leads >= least), 1)


def shares(men: float, places: int) -> int:
    """Into how many squads those who go for the commanders are best divided, if there are places for so many."""
    return max(1, min(MOST, places, int(men // LEAST)))


def squads(units: list) -> dict[str, list]:
    """An army by the part that each soldier plays, in the order of `ORDERS`."""
    told = {k: part for part, kinds in parts(Counter(u.kind for u in units)).items() for k in kinds}
    out: dict[str, list] = {part: [] for part in ORDERS}
    for u in sorted(units, key=lambda u: list(ORDERS).index(role(u.kind))):
        out[told[u.kind]].append(u)
    return out


def parts(men: Mapping[int, int]) -> dict[str, dict[int, int]]:
    """How many of each type play which part. Those too few to be a squad join the line."""
    out: dict[str, dict[int, int]] = {part: {} for part in ORDERS}
    for k, n in men.items():
        if n:
            out[role(k)][k] = n
    for part, least in FEWEST.items():
        if sum(out[part].values()) < least and out["line"]:
            out["line"] |= out[part]
            out[part] = {}
    return out
