"""How far an army gets in a month: what a step costs it, over which lands it goes, and whether it may attack at the end.

An army goes as far as its worst member: the commander and everyone under them, riders at the pace of their mount, all slowed by what armour
they wear (`Kind.march`). Each step costs points, half for leaving a land and half for entering the next, and a month has as many points as
the slowest member can march. What the ground costs is in the manual of Dominions 6 (chapter 5.1) and was checked in the real game with
scripts/measure_marching.py, which also showed: the first step is always allowed, however dear; an order for a land beyond reach leaves the army where it is; and snow,
passes and rivers go by how cold a land is that month, which is the cold of its dominion and the season together. We know the dominion's
cold in our own lands only and take others for mild.
"""
from __future__ import annotations

import heapq
from collections.abc import Iterable
from dataclasses import dataclass, field

from ...dominions import game_tables
from ...dominions.constants import CAVE, COLDER, FOREST, HIGHLAND, SWAMP, WARMER, WASTE
from ...dominions.month_view import PASS, RIVER, WALL

ROAD = 8                                                    # a kind of border in a map file, as a bit, like those of month_view.py
# which mark of a unit type in the game's table means what
WASTES, FLIES, FORESTS, SWAMPS, MOUNTAIN, STEALTHY, FLOATS, SNOWS = 4, 12, 17, 19, 22, 27, 36, 39
SKILLS = frozenset((WASTES, FLIES, FORESTS, SWAMPS, MOUNTAIN, FLOATS, SNOWS))
WET = frozenset((3, 11, 26, 29))                            # breathes water or swims: rivers are no border
FOREIGN, HIDDEN = 4, 3                                      # more in a land of others; if all of the army is stealthy
HELPED, LEAST = 2, 2                                        # less by road or with the right skill; never below
LIMP = 4                                                    # points that a limping commander loses; a crippled one loses three quarters
SNOW = 1                                                    # more where it is cold
WARM, COLD = (3, 4, 5), (9, 10, 11)                         # the months, counted within a year of twelve, that are a degree warmer or colder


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
    turn: int = 0
    blocked: set[int] = field(default_factory=set)
    cold: dict[int, int] = field(default_factory=dict)      # of the dominion, below 0 where it is warm


def flies(kind: int) -> bool:
    """Whether this unit type flies, by itself or on its mount."""
    k = game_tables.kind(kind)
    return FLIES in (k.rides or k).flags


def around(view, mine: set[int] | None = None) -> Lands:
    """The lands as *view* shows them, or as if we held *mine*."""
    cold = {n: r.scales["cold"] for n, r in view.reports.items() if r.scales}
    return Lands(view.links, view.terrain, view.borders, view.mine if mine is None else mine, view.orders.turn, view.blocked, cold)


def pace(leaders: Iterable[int], troops: Iterable[int] = ()) -> Pace:
    """The pace of an army: the unit types of its commanders, and those of the soldiers. The game lists a mount as a soldier of its own; it
    goes with its rider."""
    heads, rest = [game_tables.kind(k) for k in set(leaders)], [game_tables.kind(k) for k in set(troops)]
    mounts = {k.rides.number for k in heads + rest if k.rides}
    rest = [k for k in rest if k.number not in mounts]
    feet = [k.rides or k for k in heads + rest]
    points = min([k.march(True) for k in heads] + [k.march() for k in rest])
    skills = SKILLS.intersection(*(k.flags for k in feet))
    if all(k.stealthy for k in heads + rest):      # riders hide by their own skill, whatever they sit on
        skills |= {STEALTHY}
    return Pace(points, skills, all(WET & set(k.flags) for k in feet))


def lamed(kind: int, wounds: Iterable[str]) -> int:
    """The points of a commander with these wounds, by the manual (chapter on afflictions). Lame soldiers go as far as others."""
    points = game_tables.kind(kind).march(True) - LIMP * ("limp" in wounds)
    return max(LEAST, points // 4 if "crippled" in wounds else points)


def chill(lands: Lands, land: int) -> int:
    """How cold *land* is this month: from 1 up there is snow and its rivers are frozen, below 0 its passes are open. Caves have no seasons."""
    month = lands.turn % 12
    ground = lands.terrain.get(land, 0)
    season = 0 if ground & CAVE else (month in COLD) - (month in WARM)
    return lands.cold.get(land, 0) + season + bool(ground & COLDER) - bool(ground & WARMER)


def half(lands: Lands, land: int, who: Pace, road: bool) -> int:
    """What leaving or entering *land* costs."""
    ground = lands.terrain.get(land, SWAMP)                 # what we do not know is taken for the worst
    foreign = land not in lands.mine
    if FLIES in who.skills:
        return (5 if ground & CAVE else 3) + foreign
    if ground & CAVE:
        cost, skill = (7, SWAMPS) if ground & SWAMP else (6, FORESTS) if ground & FOREST else (6, WASTES) if ground & WASTE \
            else (6, MOUNTAIN) if ground & HIGHLAND else (4, None)
    else:
        cost, skill = next((c, s) for bit, c, s in ((SWAMP, 7, SWAMPS), (HIGHLAND, 6, MOUNTAIN), (FOREST, 5, FORESTS),
                                                             (WASTE, 5, WASTES), (0, 3, None))
                           if ground & bit or not bit)
    if skill in who.skills:
        cost = max(LEAST, cost - HELPED)
    if road:
        cost = max(LEAST, cost - HELPED)
    return cost + (HIDDEN if STEALTHY in who.skills else FOREIGN) * foreign + SNOW * (SNOWS not in who.skills and chill(lands, land) >= 1)


def crossable(lands: Lands, one: int, other: int, who: Pace) -> bool:
    """Whether the border lets this army through. Closer than `view.passable`, which goes by the month alone."""
    border = lands.borders.get(frozenset((one, other)), 0)
    if border & WALL:
        return False
    if who.skills & {FLIES, FLOATS}:
        return True
    ends = chill(lands, one), chill(lands, other)
    return (not border & PASS or MOUNTAIN in who.skills or max(ends) < 0) and (not border & RIVER or who.wades or min(ends) > 0)


def step(lands: Lands, one: int, other: int, who: Pace) -> int:
    """The points a step costs."""
    road = bool(lands.borders.get(frozenset((one, other)), 0) & ROAD)
    return half(lands, one, who, road) + half(lands, other, who, road)


def reach(lands: Lands, start: int, who: Pace) -> dict[int, tuple[int, int]]:
    """Every land this army can be in next month: land -> (points, the land before it). Land of others may be crossed as well as
    entered; it only costs more."""
    out, seen, queue = {}, {start: 0}, [(0, start)]
    while queue:
        cost, at = heapq.heappop(queue)
        if cost > seen[at]:
            continue
        for n in lands.links.get(at, ()):
            now = cost + step(lands, at, n, who)
            if n in lands.blocked or not crossable(lands, at, n, who) or now >= seen.get(n, 1 << 30) or now > who.points and at != start:
                continue
            seen[n], out[n] = now, (now, at)
            heapq.heappush(queue, (now, n))
    return out
