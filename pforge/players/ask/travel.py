"""How far an army gets in a month: what a step costs it, over which lands it goes, and whether it may attack at the end.

An army goes as far as its worst member: the commander and everyone under them, riders at the pace of their mount. Each step costs points,
half for leaving a land and half for entering the next, and a month has as many points as the slowest member's map move. The numbers
come from the players' wiki and were then checked in the real game with scripts/travel.py. The game showed two things more: the first step
is always allowed, however dear, and an order for a land beyond reach leaves the army where it is. Snow makes a march dearer, but the turn
file does not say where it lies, so marches on foot of two steps and more keep some points spare for it: see `spare`.
"""
from __future__ import annotations

import heapq
from collections.abc import Iterable
from dataclasses import dataclass, field

from ...dominions.constants import CAVE, FOREST, HIGHLAND, SWAMP, WASTE
from .. import gamedata
from ..view import FROZEN, PASS, RIVER, WALL, passable

ROAD = 8                                                    # a kind of border in a map file, as a bit, like those of view.py
# which mark of a unit type in the game's table means what
WASTES, FLIES, FORESTS, SWAMPS, MOUNTAIN = 4, 12, 17, 19, 22
SKILLS = frozenset((WASTES, FLIES, FORESTS, SWAMPS, MOUNTAIN))
WET = frozenset((3, 11, 26, 29))                            # breathes water or swims: rivers are no border
FOREIGN, HELPED, LEAST = 4, 2, 2                            # more in a land of others; less by road or with the right skill; never below


@dataclass(frozen=True)
class Pace:
    """What an army can do as a whole."""
    points: int
    skills: frozenset[int]
    wades: bool


@dataclass
class Lands:
    """What travel depends on, as far as a player knows it."""
    links: dict[int, list[int]]
    terrain: dict[int, int]
    borders: dict[frozenset, int]
    mine: set[int]
    turn: int = 0                                           # rivers and passes open by the month
    blocked: set[int] = field(default_factory=set)


def pace(kinds: Iterable[int]) -> Pace:
    """The pace of an army of these unit types, its commander among them."""
    feet = [k.rides or k for k in map(gamedata.kind, set(kinds))]
    return Pace(min(k.map_move for k in feet), SKILLS.intersection(*(k.flags for k in feet)), all(WET & set(k.flags) for k in feet))


def half(lands: Lands, land: int, who: Pace, road: bool) -> int:
    """What leaving or entering *land* costs."""
    ground = lands.terrain.get(land, SWAMP)                 # what we do not know is taken for the worst
    foreign = land not in lands.mine
    if FLIES in who.skills:
        return (5 if ground & CAVE else 3) + foreign
    if ground & CAVE:
        cost, skill = (7, SWAMPS) if ground & SWAMP else (6, FORESTS) if ground & FOREST else (6, WASTES) if ground & WASTE else (4, None)
    else:
        cost, skill = next((c, s) for bit, c, s in ((SWAMP, 7, SWAMPS), (HIGHLAND, 6, MOUNTAIN), (FOREST, 5, FORESTS),
                                                             (WASTE, 5, WASTES), (0, 3, None))
                           if ground & bit or not bit)
    if skill in who.skills:
        cost = max(LEAST, cost - HELPED)
    if road:
        cost = max(LEAST, cost - HELPED)
    return cost + FOREIGN * foreign


def crossable(lands: Lands, one: int, other: int, who: Pace) -> bool:
    """Whether the border lets this army through. By month, like `view.passable`, but some need not wait for it."""
    border = lands.borders.get(frozenset((one, other)), 0)
    if border & WALL:
        return False
    if FLIES in who.skills:
        return True
    return passable(border & ~(PASS * (MOUNTAIN in who.skills) | RIVER * who.wades), lands.turn)


def spare(lands: Lands, who: Pace) -> int:
    """Points to keep for snow on each step of a long march: a point for every half step in the cold months, for every other one in the rest
    of the year. That is where the recorded marches begin to arrive, those of Jotuns too: see docs/PLAYERS.md."""
    return 0 if FLIES in who.skills else 2 if lands.turn % 12 in FROZEN else 1


def step(lands: Lands, one: int, other: int, who: Pace) -> int:
    """The points a step costs."""
    road = bool(lands.borders.get(frozenset((one, other)), 0) & ROAD)
    return half(lands, one, who, road) + half(lands, other, who, road)


def reach(lands: Lands, start: int, who: Pace) -> dict[int, tuple[int, int]]:
    """Every land this army can count on being in next month: land -> (points, the land before it), what is kept for snow among the points.
    It crosses its own land only, but may attack at the end."""
    out, seen, queue, snow = {}, {start: 0}, [(0, start)], spare(lands, who)
    while queue:
        cost, at = heapq.heappop(queue)
        if cost > seen[at] or at != start and at not in lands.mine:
            continue
        for n in lands.links.get(at, ()):
            now = cost + step(lands, at, n, who) + snow
            if n in lands.blocked or not crossable(lands, at, n, who) or now >= seen.get(n, 1 << 30) or now > who.points and at != start:
                continue
            seen[n], out[n] = now, (now, at)
            heapq.heappush(queue, (now, n))
    return out
