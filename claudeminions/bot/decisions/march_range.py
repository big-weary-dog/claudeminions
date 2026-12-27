"""Where an army can be next month, and how many months lie between it and a place. Everybody who sends somebody somewhere asks here.

    go = MARCHING(m)
    go.near(team)               # the lands this army can enter this month; near(team, start) the same if it stood in *start*
    go.paths(goal, team)        # own land -> (months to *goal*, where to go this month), like `view.paths`

The answer is for the troops that the team leads in this *m*: share_out_soldiers.py asks with others. How far the enemy gets is not asked here.
"""
from __future__ import annotations

from collections import Counter, deque
from collections.abc import Callable, Iterable
from dataclasses import replace

from ...dominions.order_file import Commander
from ..questions import travel
from .month import Month
from .swappable_parts import Part

MARCHING = Part("marching", "how far an army gets in a month", scores="Orders")

Team = Iterable[Commander]
Paths = dict[int, tuple[int, int]]


@MARCHING.version("step")
class Step:
    """One land a month, whoever marches."""

    def __init__(self, m: Month):
        self.m, self.view = m, m.view

    def near(self, team: Team, start: int = 0, more: Counter = Counter()) -> list[int]:
        """Where *team*, with *more* soldiers by type, can be next month."""
        return self.view.near(start or next(iter(team)).unit.province)

    def span(self, start: int, leader: int, troops: Iterable[int]) -> int:
        """In how many lands an army of these unit types, standing in *start*, can be next month."""
        return len(self.view.near(start))

    def paths(self, goal: int, team: Team, more: Counter = Counter()) -> Paths:
        """Own lands from which *goal* can be reached through own land: land -> (months, where to go this month)."""
        known = self.m.reaches
        if goal not in known:
            known[goal] = self.view.paths(goal)
        return known[goal]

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


@MARCHING.version("full")
class Full(Step):
    """As far as the slowest of them can go, by questions/travel.py."""

    def __init__(self, m: Month):
        super().__init__(m)
        m.view.far = True

    def pace(self, team: Team, more: Counter = Counter()) -> travel.Pace:
        team = list(team)
        heads = {c.number for c in team}                    # each is in a squad of their own army as well
        who = travel.pace([c.unit.kind for c in team], [*(u.kind for c in team for u in self.m.f.army(c) if u.number not in heads), *more])
        return replace(who, points=min([who.points, *(travel.lamed(c.unit.kind, self.m.f.afflictions(c.unit)) for c in team)]))

    def reach(self, start: int, who: travel.Pace, won: bool = False) -> list[int]:
        """The nearest first. *won*: suppose that *start* is ours by then."""
        v, known = self.view, self.m.reaches
        if (start, who, won) not in known:
            known[start, who, won] = list(travel.reach(travel.around(v, v.mine | {start} if won else v.mine), start, who))
        return known[start, who, won]

    def near(self, team: Team, start: int = 0, more: Counter = Counter()) -> list[int]:
        team = list(team)
        here = team[0].unit.province if team else 0
        return self.reach(start or here, self.pace(team, more), start not in (0, here))

    def span(self, start: int, leader: int, troops: Iterable[int]) -> int:
        return len(self.reach(start, travel.pace([leader], troops)))

    def paths(self, goal: int, team: Team, more: Counter = Counter()) -> Paths:
        who, known = self.pace(team, more), self.m.reaches
        if ("to", goal, who) not in known:
            known["to", goal, who] = self.walk(goal, who)
        return known["to", goal, who]

    def walk(self, goal: int, who: travel.Pace) -> Paths:
        """Month by month backwards from *goal*."""
        into: dict[int, list[int]] = {}
        for p in sorted(self.view.mine):
            for n in self.reach(p, who):
                into.setdefault(n, []).append(p)
        out, queue = {goal: (0, goal)}, deque([goal])
        while queue:
            p = queue.popleft()
            for n in into.get(p, ()):
                if n not in out:
                    out[n] = out[p][0] + 1, p
                    queue.append(n)
        return out
