"""The morale a squad fights with: the M of the game's own checks.

    morale({40: 16}, leader=34)                         # 10: Heavy Infantry under a Commander
    morale({173: 16}, leader=169, squads=2)             # 10: Runners, 8 each, under a Taskmaster

The rules, and which of them were measured, are in docs/dominions/battle-rules.md, "Morale and rout".
"""
from __future__ import annotations

from collections.abc import Mapping

from ..dominions import game_tables

LOOSE = ("sparse line", "skirmish")
TIERS = {200: 3, 150: 2, 100: 1, 50: 0}             # what a leader gives to each squad; below that -1
SPARE = 2                                           # so many squads more than that he leads without strain
ANIMAL, DEMON = 2, 20                               # flags of a type


def tier(leader: int) -> int:
    rank = game_tables.kind(leader).rank
    return next((more for least, more in TIERS.items() if rank >= least), -1)


def led(leader: int, squads: int = 1) -> int:
    """What a leader gives to every one of his squads, whoever stands in them."""
    more = tier(leader)
    return more - max(0, squads - more - SPARE) + game_tables.kind(leader).abilities.get("inspirational", 0)


def members(kind: int) -> list[game_tables.Kind]:
    """Everybody of that type whose morale counts: the mount and the others on its back are members of the squad like the rider."""
    k = game_tables.kind(kind)
    return [k, *k.crew, *([k.rides] if k.rides else [])]


def average(men: Mapping[int, float], leader: int | None = None, guarding: bool = False) -> float:
    """The mean morale of all members, with what a leader or an order gives to some of them only."""
    chief = game_tables.kind(leader).abilities if leader is not None else {}
    total = many = 0.0
    for kind, n in men.items():
        rider = game_tables.kind(kind)
        for one in members(kind):
            has = one.abilities
            brave = one.morale + has.get("bodyguard", 0) * guarding + chief.get("taskmaster", 0) * ("slave" in has)
            brave += chief.get("beastmaster", 0) * (ANIMAL in one.flags) + rider.abilities.get("skilledrider", 0) * (one is rider.rides)
            total, many = total + n * brave, many + n
    return total / many


def shared(men: Mapping[int, float], formation: str = "line") -> int:
    """What standing together does to the whole squad."""
    kinds = [game_tables.kind(k) for k in men]
    loose = formation in LOOSE and not all("skirmisher" in k.abilities for k in kinds)
    uneasy = len({(k.undead, DEMON in k.flags) for k in kinds}) > 1             # the living beside the undead, or anybody beside demons
    return max(k.abilities.get("standard", 0) for k in kinds) - loose - uneasy


def morale(men: Mapping[int, float], leader: int | None = None, squads: int = 1, formation: str = "line", guarding: bool = False,
           ground: int = 0) -> int:
    """The morale of a squad, {type: how many}, whose *leader* has so many *squads*. A commander himself is a squad of one without a leader.
    *ground* is 1 in the province of the squad's own nation (independents too), 1 more in friendly dominion and 1 less in a foe's."""
    return int(average(men, leader, guarding) + (led(leader, squads) if leader is not None else 0) + shared(men, formation) + ground + 0.5)
