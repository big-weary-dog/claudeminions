"""What each sort of soldier does in a battle: where they stand, what they wait for and whom they go for.

    role(131)                               # "fly", for a Spire Horn Warrior
    ORDERS["fly"]                           # over the lines, at the commanders

Which orders are best was found out with `scripts/drill.py tactics`. The results are in docs/PLAYERS.md.
"""
from __future__ import annotations

from functools import lru_cache
from typing import NamedTuple

from . import gamedata, matchup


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


@lru_cache(None)
def role(kind: int) -> str:
    """The part a sort of troops plays."""
    k = gamedata.kind(kind)
    mount = k.value(gamedata.MOUNT)
    if k.tramples or mount > 0 and gamedata.kind(mount).tramples:
        return "trample"
    if matchup.shoots(kind):
        return "ride" if mount > 0 else "shoot"
    return "fly" if k.flies else "ride" if mount > 0 else "line"


def counts(kind: int) -> float:
    return COUNTS.get(role(kind), 1.0)


def squads(units: list) -> dict[str, list]:
    """An army by the part that each soldier plays, in the order of `ORDERS`. A squad too small to stand alone joins the line."""
    out: dict[str, list] = {part: [] for part in ORDERS}
    for u in units:
        out[role(u.kind)].append(u)
    for part, least in FEWEST.items():
        if len(out[part]) < least and out["line"]:
            out["line"] += out[part]
            out[part] = []
    return out
