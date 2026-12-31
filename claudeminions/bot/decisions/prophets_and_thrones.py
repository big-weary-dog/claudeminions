"""Prophets and thrones."""
from __future__ import annotations

from typing import Callable

from ...dominions import game_tables, order_codes
from ..questions import situation
from . import building
from .march_range import Range
from .month import Month
from .swappable_parts import Part

FAITH = Part("faith", "who becomes a prophet, and who claims a throne", keeps=("prophet", "prophet_died", "claimed"), usual="free")
MOURNING = 5                # months from the one in which we first miss our prophet until the game lets us name another


def anybody(m: Month, c) -> bool:
    """In the first months captains have land to win. Only in month 1 most have not: see `first`."""
    return m.f.turn > 5 or game_tables.kind(c.unit.kind).leads < 40


def at_leisure(m: Month, c) -> bool:
    """Neither somebody with an army nor the builder of our forts, who may not build as a prophet."""
    return anybody(m, c) and not m.f.army(c) and c.number not in building.known_masons(m.memory)


def vacant(view, memory: dict) -> bool:
    """Whether we may name a prophet: we have had none, or the last has been dead for long enough. The game itself takes the order sooner, but
    a player is not offered it. Notes in *memory* when we first missed him, so ask every month."""
    last, turn = memory.get("prophet"), view.orders.turn
    if last is None or last in {c.number for c in situation.present(view)}:
        memory.pop("prophet_died", None)
        return last is None
    if memory.get("prophet_died", [None])[0] != last:                   # and not the one before him
        memory["prophet_died"] = [last, turn]
    return turn >= memory["prophet_died"][1] + MOURNING


def ordain(m: Month, fits: Callable) -> None:
    """Whoever *fits* best becomes our prophet, if we may name one."""
    f, v = m.f, m.view
    if not vacant(v, m.memory):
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
        ordain(m, lambda c: c.order == order_codes.DEFEND and c.number not in {*m.taken, *m.apart, *building.known_masons(m.memory)})


@FAITH.version("free")
def faith(m: Month) -> None:
    """Whoever is free becomes a prophet; nobody is called away from an army or from building forts. Whoever can claims the nearest throne."""
    f, v = m.f, m.view
    builders = building.masons(m)                    # asked now, for one hired last month is not yet noted
    ordain(m, lambda c: c.number not in m.moved and c.number not in builders and at_leisure(m, c))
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
        elif ways := [(way[here], n) for n in thrones if here in (way := Range(m).paths(n, [c]))]:
            if m.do({"do": "move", "who": c.number, "to": min(ways)[0][1]}, quiet=True):
                m.moved.add(c.number)
