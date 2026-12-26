"""Prophets and thrones."""
from __future__ import annotations

from .. import gamedata
from .month import Month
from .parts import Part

FAITH = Part("faith", "who becomes a prophet, and who claims a throne", keeps=("prophet", "claimed"))


@FAITH.version("nearest")
def faith(m: Month) -> None:
    """The first commander at hand becomes a prophet. Whoever can claims the nearest throne."""
    f, v = m.f, m.view
    god = v.gods.get(f.nation)
    if m.memory.get("prophet") not in {c.number for c in f.commanders}:
        fit = [c for c in f.commanders if c.number not in m.moved and c.unit.province in v.mine and c.name != god and not gamedata.kind(c.unit.kind).mage
               and not gamedata.kind(c.unit.kind).stealthy and (f.turn > 5 or gamedata.kind(c.unit.kind).leads < 40)]
        # A spy would only hide, and in the first months captains have land to win. A priest gains little by it, and an army should not wait for the ceremony.
        fit.sort(key=lambda c: (len(f.army(c)), bool(f.levels(c).get("holy")), c.number))
        if fit and m.do({"do": "become prophet", "who": fit[0].number}):
            m.memory["prophet"] = fit[0].number
            m.moved.add(fit[0].number)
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
        elif ways := [(way[here], n) for n in thrones if here in (way := v.paths(n))]:
            if m.do({"do": "move", "who": c.number, "to": min(ways)[0][1]}, quiet=True):
                m.moved.add(c.number)
