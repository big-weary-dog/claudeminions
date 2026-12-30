"""Armies with nothing to attack do not all stand in one land: more than it feeds goes hungry, falls ill and dies."""
from __future__ import annotations

from ...dominions import order_codes
from ...dominions.order_file import Commander
from ..questions import food
from .march_range import Range
from .month import Month
from .swappable_parts import Part

FEED = Part("feeding", "whether armies without a task spread over lands that can feed them")


def goal(c: Commander) -> int:
    return c.target if c.order == order_codes.MOVE else c.unit.province


@FEED.version("spread")
def spread(m: Month, idle: list[Commander]) -> None:
    """In every land of ours where more will eat than it feeds, those of the *idle* who go or stay there and find no room any more go to the
    nearest land of ours that has some, seen from there. The biggest companies stay. Who finds no room anywhere goes on as he was told."""
    v, go = m.view, Range(m)
    room = food.supplies(v)
    for n, eaten in food.hunger(v).items():
        if n in room:
            room[n] -= eaten
    need = {c.number: food.needs(v, food.company(v, c)) for c in idle}
    for land in sorted((n for n in room if room[n] < 0), key=lambda n: (room[n], n)):
        away = distances(v, land)
        for c in sorted((c for c in idle if goal(c) == land and need[c.number] > 0), key=lambda c: (need[c.number], c.number)):
            if room[land] >= 0:
                break
            can = [n for n in {c.unit.province, *go.near([c])} if n != land and room.get(n, -1) >= need[c.number]]
            if can:
                there = min(can, key=lambda n: (away.get(n, 99), -room[n], n))
                m.all([c], "defend") if there == c.unit.province else m.all([c], "move", to=there)
                if goal(c) == there:
                    room[land] += need[c.number]
                    room[there] -= need[c.number]


@FEED.version("crowd")
def crowd(m: Month, idle: list[Commander]) -> None:
    """Everybody goes where they would, fed or not."""


def distances(view, land: int) -> dict[int, int]:
    """How many of our lands lie between *land* and each of the others."""
    far, edge = {land: 0}, [land]
    while edge:
        edge = [x for n in edge for x in view.near(n) if x in view.mine and x not in far and not far.update({x: far[n] + 1})]
    return far
