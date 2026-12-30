"""How far an army gets in a month: what a step costs it, over which lands it goes, and whether it may attack at the end.

An army goes as far as its worst member: the commander and everyone under them, riders at the pace of their mount, all slowed by what armour
they wear (`Kind.march`). Each step costs points, half for leaving a land and half for entering the next, and a month has as many points as
the slowest member can march. What the ground costs is in the manual of Dominions 6 (chapter 5.1) and was checked in the real game with
scripts/measure_marching.py, which also showed: the first step is always allowed, however dear, except to who has no march at all; an order for a land beyond reach leaves the army where it is; and snow,
passes and rivers go by how cold a land is that month, which is the cold of its dominion and the season together. We know the
dominion's cold in our own lands, in those next to them or to our people, and under our own faith (`Report.cold`), and take the rest for mild.
"""
from __future__ import annotations

import heapq
from collections.abc import Iterable
from dataclasses import dataclass, field, replace

from ...dominions import game_tables, month_view
from ...dominions.constants import CAVE, CAVE_WALL, FOREST, HIGHLAND, SEA, SWAMP, WASTE
from ...dominions.month_view import PASS, RIVER, WALL

ROAD = 8                                                    # a kind of border in a map file, as a bit, like those of month_view.py
# which mark of a unit type in the game's table means what
WASTES, FLIES, FORESTS, SWAMPS, MOUNTAIN, STEALTHY = 4, 12, 17, 19, 22, 27
SKILLS = frozenset((WASTES, FLIES, FORESTS, SWAMPS, MOUNTAIN))
WET = frozenset((3, 11, 26, 29))                            # breathes water or swims: rivers are no border
DIVES, AQUATIC = frozenset((3, 11, 26)), 11                 # lives under water too; only there
BREATH = frozenset((251, 325, 327, 351))                      # items: Robe of the Sea, Amulet of Breathing, Ring and Pills of Water Breathing
WATER = 5                                                   # half a step in the sea, whatever grows there
FOREIGN, HIDDEN = 4, 3                                      # more in a land of others; if all of the army is stealthy
HELPED, LEAST = 2, 2                                        # less by road or with the right skill; never below
SNOW = 1                                                    # more where it is cold


@dataclass(frozen=True)
class Pace:
    """What an army can do as a whole."""
    points: int
    skills: frozenset[int]
    wades: bool
    dives: bool = False                                     # all of them can go under water
    bound: bool = False                                     # one of them cannot leave it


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


def dives(kind: int) -> bool:
    """Whether this unit type can go under water, with its mount if it has one."""
    k = game_tables.kind(kind)
    return all(DIVES & set(x.flags) for x in (k, k.rides or k))


def breathes(orders, who) -> bool:
    """Whether this very commander can go under water, by birth or by what he wears."""
    return dives(who.unit.kind) or bool(BREATH & set(orders.worn(who).values()))


def around(view, mine: set[int] | None = None) -> Lands:
    """The lands as *view* shows them, or as if we held *mine*."""
    cold = {n: r.cold for n, r in view.reports.items() if r.cold is not None}
    return Lands(view.links, view.terrain, view.borders, view.mine if mine is None else mine, view.orders.turn, view.blocked, cold)


def pace(leaders: Iterable[int], troops: Iterable[int] = (), most: int = 1000) -> Pace:
    """The pace of an army: the unit types of its commanders, and those of the soldiers. The game lists a mount as a soldier of its own; it
    goes with its rider. *most*: no more points than this."""
    heads, rest = [game_tables.kind(k) for k in set(leaders)], [game_tables.kind(k) for k in set(troops)]
    mounts = {k.rides.number for k in heads + rest if k.rides}
    rest = [k for k in rest if k.number not in mounts]
    feet = [k.rides or k for k in heads + rest]
    points = min([most] + [k.march(True) for k in heads] + [k.march() for k in rest])
    skills = SKILLS.intersection(*(k.flags for k in feet))
    if all(k.stealthy for k in heads + rest):      # riders hide by their own skill, whatever they sit on
        skills |= {STEALTHY}
    bodies = heads + rest + feet               # a rider can drown whose mount cannot
    return Pace(points, skills, all(WET & set(k.flags) for k in feet), all(DIVES & set(k.flags) for k in bodies), any(AQUATIC in k.flags for k in bodies))


def pace_of(orders, team: Iterable, more: Iterable[int] = ()) -> Pace:
    """The pace of these very commanders, whom age and wounds may slow, with everyone under them and *more* soldiers by type."""
    team = list(team)
    heads = {c.number for c in team}                        # each is in a squad of their own army as well
    troops = [u.kind for c in team for u in orders.army(c) if u.number not in heads]
    out = pace([c.unit.kind for c in team], [*troops, *more], min((orders.march(c) for c in team), default=1000))
    able = out.dives or all(map(dives, {*troops, *more})) and bool(team) and all(breathes(orders, c) for c in team)
    return out if able == out.dives else replace(out, dives=able)


def keeps_up(captain: int, men: Iterable[int], most: int = 1000) -> bool:
    """Whether soldiers of these types get as far under this captain as they would alone: he marches as fast, and flies if all of them do.
    `march` alone does not say it, for only flyers cross mountains and rivers, and at a lower cost.
    *most*: how far this very captain goes, whom age or wounds may slow; without it, as far as his type."""
    if not (men := set(men)):
        return True
    alone, led = pace((), men), pace((captain,), men, most)
    return led.points >= alone.points and (FLIES in led.skills or FLIES not in alone.skills)


def chill(lands: Lands, land: int) -> int:
    return month_view.chill(lands.cold.get(land, 0), lands.terrain.get(land, 0), lands.turn)


def half(lands: Lands, land: int, who: Pace, road: bool) -> int:
    """What leaving or entering *land* costs."""
    ground = lands.terrain.get(land, SWAMP)                 # what we do not know is taken for the worst
    foreign = land not in lands.mine
    if ground & SEA:
        return WATER + (HIDDEN if STEALTHY in who.skills else FOREIGN) * foreign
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
    return cost + (HIDDEN if STEALTHY in who.skills else FOREIGN) * foreign + SNOW * (chill(lands, land) >= 1)


def crossable(lands: Lands, one: int, other: int, who: Pace) -> bool:
    """Whether the border lets this army through. `View.open` is the same for an ordinary army."""
    border, ground = lands.borders.get(frozenset((one, other)), 0), lands.terrain.get(other, 0)
    wet = bool(ground & SEA)
    if border & WALL or ground & CAVE_WALL or other in lands.blocked and not wet or (not who.dives if wet else who.bound):
        return False
    if FLIES in who.skills:
        return True
    ends = chill(lands, one), chill(lands, other)
    return (not border & PASS or MOUNTAIN in who.skills or max(ends) < 0) and (not border & RIVER or who.wades or min(ends) > 0)


def beside(lands: Lands, start: int, who: Pace) -> list[int]:
    """The neighbours this army can enter. Unlike `View.near`, which is for an ordinary one, it knows who swims, flies or climbs."""
    return [n for n in lands.links.get(start, ()) if crossable(lands, start, n, who)]


def step(lands: Lands, one: int, other: int, who: Pace) -> int:
    """The points a step costs."""
    road = bool(lands.borders.get(frozenset((one, other)), 0) & ROAD)
    return half(lands, one, who, road) + half(lands, other, who, road)


def reach(lands: Lands, start: int, who: Pace) -> dict[int, tuple[int, int]]:
    """Every land this army can be in next month: land -> (points, the land before it). Land of others may be crossed as well as
    entered; it only costs more. Who cannot march at all, like a statue, stays."""
    out, seen, queue = {}, {start: 0}, [(0, start)] if who.points else []
    while queue:
        cost, at = heapq.heappop(queue)
        if cost > seen[at]:
            continue
        for n in lands.links.get(at, ()):
            now = cost + step(lands, at, n, who)
            if not crossable(lands, at, n, who) or now >= seen.get(n, 1 << 30) or now > who.points and at != start:
                continue
            seen[n], out[n] = now, (now, at)
            heapq.heappush(queue, (now, n))
    return out
