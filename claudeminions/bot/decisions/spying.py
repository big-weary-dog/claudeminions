"""Who looks around far from home, and what we remember of the forts seen there.

Lands beside ours are reported without a scout, so scouts are for whatever lies behind them: where rivals have their forts, and what comes from there.
"""
from __future__ import annotations

from collections import deque
from collections.abc import Callable, Iterable

from ...dominions import game_tables
from ..questions import commander_skills
from .month import Month
from .swappable_parts import Part

NATION = 4                      # a holder with a higher number is a nation
STALE = 12                      # months after which a land is worth another look
FAR = 2                         # lands from ours where scouts are needed: what is nearer gets reported anyway
RIVALS = 2                      # a rival's land is worth so many looks at one of independents or of nobody we know

SPYING = Part("spying", "how many scouts there are, where they go, and which forts of rivals we remember", scores="Scouting", keeps=("looked", "forts"))


@SPYING.version("next door")
def next_door(m: Month) -> None:
    """A few scouts by temperament, who wander from land to land: see `idle_commanders.household`."""


@SPYING.version("none")
def none(m: Month) -> None:
    """Nobody is hired to look around."""
    m.spies = 0


@SPYING.version("far")
def far(m: Month) -> None:
    """As many scouts as it takes to see every land behind the border once in `STALE` months, each on the way to a land of its own."""
    note(m)
    away = steps(m.view.links.get, m.view.mine)
    aims = [n for n, off in away.items() if off >= FAR]
    m.spies = min(-(-len(aims) // STALE), len(m.view.mine) // 2)
    send(m, aims)


def note(m: Month) -> None:
    """When each land was last seen, and which rival's forts we know: {land: holder}, until somebody sees that it is no longer so."""
    looked, forts = m.memory.setdefault("looked", {}), m.memory.setdefault("forts", {})
    for n, now in m.view.reports.items():
        holder = m.view.holders.get(n)
        if n in m.view.mine or now.scouted:
            looked[str(n)] = m.f.turn
        if now.fort and (now.fort_holder or holder or 0) > NATION and now.fort_holder != m.f.nation:
            forts[str(n)] = now.fort_holder or holder
        elif n in m.view.mine or now.scouted:
            forts.pop(str(n), None)


def steps(near: Callable[[int], Iterable[int] | None], start: Iterable[int]) -> dict[int, int]:
    """How many lands away from *start* each land is."""
    out = dict.fromkeys(start, 0)
    queue = deque(out)
    while queue:
        here = queue.popleft()
        for n in near(here) or ():
            if n not in out:
                out[n] = out[here] + 1
                queue.append(n)
    return out


def send(m: Month, aims: list[int]) -> None:
    """Each scout goes to the land that is most worth a look for the way there, and nobody where another is going. They never wait: a scout has seen a
    land in the month he comes there."""
    v, looked = m.view, m.memory["looked"]
    ready = {c.number: c.unit.province for c in m.f.commanders if c.number not in m.moved and not m.f.army(c)
             and commander_skills.scouting(game_tables.kind(c.unit.kind)) and v.near(c.unit.province)}
    worth = {n: min(STALE, m.f.turn - looked.get(str(n), -STALE)) * (RIVALS if (v.holders.get(n) or 0) > NATION else 1) for n in aims}
    ways = {who: steps(v.near, [here]) for who, here in ready.items()}
    offers = sorted((-worth[n] / way[n], n, who) for who, way in ways.items() for n in aims if way.get(n) and worth[n] > 0)
    going: set[int] = set()
    for _, n, who in offers:
        if who in m.moved or n in going:
            continue
        back = steps(v.near, [n])
        step = min((x for x in v.near(ready[who]) if x in back), key=lambda x: (back[x], looked.get(str(x), 0), x))
        if m.do({"do": "sneak", "who": who, "to": step}, quiet=True):
            m.moved.add(who)
            going.add(n)
