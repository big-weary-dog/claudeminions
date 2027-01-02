"""Where an army can be next month, and how many months lie between it and a place. Everybody who sends somebody somewhere asks here.

    go = Range(m)
    go.near(team)               # the lands this army can enter this month; near(team, start) the same if it stood in *start*
    go.paths(goal, team)        # own land -> (months to *goal*, where to go this month), like `view.paths`

How far the enemy gets is not asked here.
"""
from __future__ import annotations

from collections import Counter, deque
from collections.abc import Callable, Iterable
from dataclasses import replace

from ...dominions.constants import SEA
from ...dominions.order_file import Commander
from ..questions import travel
from .month import Month
from .swappable_parts import Part

Team = Iterable[Commander]
Paths = dict[int, tuple[int, int]]


DIVING = Part("diving", "whether armies go under water of whom all can breathe there", usual="who can")


@DIVING.version("never")
def dry(m: Month, who: travel.Pace) -> travel.Pace:
    """The sea is closed to everybody."""
    return replace(who, dives=False, bound=False)


@DIVING.version("who can")
def wet(m: Month, who: travel.Pace) -> travel.Pace:
    """Amphibians and people of the sea."""
    return who


class Range:
    """As far as the slowest of them can go, by questions/travel.py."""

    def __init__(self, m: Month):
        self.m, self.view = m, m.view
        m.view.far = True

    def pace(self, team: Team, more: Counter = Counter()) -> travel.Pace:
        return DIVING(self.m, travel.pace_of(self.m.f, team, more))

    def reach(self, start: int, who: travel.Pace, won: bool = False) -> list[int]:
        """Where an army of this pace, standing in *start*, can be next month. *won*: suppose that *start* is ours by then."""
        known = self.m.reaches
        if (start, who, won) not in known:
            known[start, who, won] = [n for n in self.ways(start, who, won) if (start, n) not in self.m.closed]
        return known[start, who, won]

    def ways(self, start: int, who: travel.Pace, won: bool) -> list[int]:
        """The nearest first."""
        v = self.view
        return list(travel.reach(travel.around(v, v.mine | {start} if won else v.mine), start, who))

    def near(self, team: Team, start: int = 0, more: Counter = Counter()) -> list[int]:
        """Where *team*, with *more* soldiers by type, can be next month."""
        team = list(team)
        here = team[0].unit.province if team else 0
        return self.reach(start or here, self.pace(team, more), start not in (0, here))

    def coast(self, team: Team, more: Counter = Counter()) -> set[int]:
        """Our lands beside the sea of others, if this team can go under water. `View.near` leaves the sea out."""
        v = self.view
        return {n for n in v.mine if any(x not in v.mine and v.terrain.get(x, 0) & SEA for x in v.links.get(n, ()))} if self.pace(team, more).dives else set()

    def span(self, start: int, leader: int, troops: Iterable[int]) -> int:
        """In how many lands an army of these unit types, standing in *start*, can be next month."""
        return len(self.reach(start, travel.pace([leader], troops)))

    def paths(self, goal: int, team: Team, more: Counter = Counter()) -> Paths:
        """Own lands from which *goal* can be reached through own land: land -> (months, where to go this month)."""
        return self.routes(goal, self.pace(team, more))

    def routes(self, goal: int, who: travel.Pace) -> Paths:
        """The same for an army of this pace."""
        known = self.m.reaches
        if ("to", goal, who) not in known:
            known["to", goal, who] = self.walk(goal, who)
        return known["to", goal, who]

    def walk(self, goal: int, who: travel.Pace) -> Paths:
        """Month by month backwards from *goal*."""
        if ("into", who) not in self.m.reaches:
            into: dict[int, list[int]] = {}
            for p in sorted(self.view.mine):
                for n in self.reach(p, who):
                    into.setdefault(n, []).append(p)
            self.m.reaches["into", who] = into
        into = self.m.reaches["into", who]
        out, queue = {goal: (0, goal)}, deque([goal])
        while queue:
            p = queue.popleft()
            for n in into.get(p, ()):
                if n not in out:
                    out[n] = out[p][0] + 1, p
                    queue.append(n)
        return out

    def seek(self, team: list[Commander], good: Callable[[int], bool]) -> int:
        """Where to go this month to be soonest in a place of ours that is *good*, or 0."""
        start = team[0].unit.province
        first, queue = {start: 0}, deque([start])
        while queue:
            p = queue.popleft()
            if p != start and good(p):
                return first[p]
            for n in self.near(team, p):
                if n in self.view.mine and n not in first:
                    first[n] = first[p] or n
                    queue.append(n)
        return 0
