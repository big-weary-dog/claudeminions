"""Prophets and thrones."""
from __future__ import annotations

from typing import Callable

from ...dominions import game_tables, order_codes
from .march_range import MARCHING
from .month import Month
from .swappable_parts import Part

FAITH = Part("faith", "who becomes a prophet, and who claims a throne", keeps=("prophet", "claimed"), usual="free")


def anybody(m: Month, c) -> bool:
    """In the first months captains have land to win. Only in month 1 most have not: see `first`."""
    return m.f.turn > 5 or game_tables.kind(c.unit.kind).leads < 40


def at_leisure(m: Month, c) -> bool:
    """Neither somebody with an army nor the builder of our forts, who may not build as a prophet."""
    return anybody(m, c) and not m.f.army(c) and c.number != m.memory.get("mason")


def ordain(m: Month, fits: Callable) -> None:
    """Whoever *fits* best becomes our prophet, if we have none."""
    f, v = m.f, m.view
    if m.memory.get("prophet") in {c.number for c in f.commanders}:
        return
    fit = [c for c in f.commanders if c.unit.province in v.mine and c.name != v.gods.get(f.nation) and not game_tables.kind(c.unit.kind).mage
           and not game_tables.kind(c.unit.kind).stealthy and fits(c)]
    # A spy would only hide. A priest gains little by it, and an army should not wait for the ceremony.
    fit.sort(key=lambda c: (len(f.army(c)), bool(f.levels(c).get("holy")), c.number))
    if fit and m.do({"do": "become prophet", "who": fit[0].number}):
        m.memory["prophet"] = fit[0].number
        m.moved.add(fit[0].number)


def first(m: Month) -> None:
    """In month 1 whoever is not sent out has nothing better to do, even the leader of an army: he marches as a prophet the month after.
    Asked once the war plan stands, so that it costs no attack. Its armies that wait may still have a prophet made of their leader, but nobody
    whom a person has ordered, nor the builder of our forts."""
    if m.f.turn == 1:
        ordain(m, lambda c: c.order == order_codes.DEFEND and c.number not in {*m.taken, *m.apart, m.memory.get("mason")})


@FAITH.version("free")
def free(m: Month) -> None:
    """Like "nearest", but nobody is called away from an army or from building forts."""
    faith(m, at_leisure)


@FAITH.version("nearest")
def faith(m: Month, fits: Callable = anybody) -> None:
    """The first commander at hand becomes a prophet. Whoever can claims the nearest throne."""
    f, v = m.f, m.view
    ordain(m, lambda c: c.number not in m.moved and fits(m, c))
    claimed = m.memory.setdefault("claimed", [])
    thrones = [n for n in v.mine if v.reports[n].throne and n not in claimed]
    for c in f.commanders:
        if not thrones or f.levels(c).get("holy", 0) < 3 or c.number in m.moved or c.unit.province not in v.mine:
            continue
        here = c.unit.province
        if here in thrones:
            if m.do({"do": "claim throne", "who": c.number}):
                claimed.append(here)
                m.moved.add(c.number)
        elif ways := [(way[here], n) for n in thrones if here in (way := MARCHING(m).paths(n, [c]))]:
            if m.do({"do": "move", "who": c.number, "to": min(ways)[0][1]}, quiet=True):
                m.moved.add(c.number)
