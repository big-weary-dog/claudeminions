"""The judgement behind the adventure and the scripted rivals: who leads, whom to hire, and which fights look good. Works for any nation.

It only picks what to offer. Everything it proposes is a list of ordinary actions for `brief.apply`,
and it knows only what `View` shows, so it can be wrong.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass

from . import brief, codes, gamedata
from .orders import Commander

UNKNOWN_FOES = 45           # units to expect where nobody has looked
FOE_WORTH = 13              # what one ordinary enemy unit counts for, on the scale of `worth`
FULL_SQUAD = 80
SUMMONS = {1, 21}           # effects of rituals that bring troops, or a commander, to where the caster is


@dataclass
class Target:
    land: int
    foes: int               # units expected there
    odds: float             # our strength for each point of theirs
    holder: int | None
    sure: bool              # whether scouts or a battle told us
    throne: bool = False


def worth(kind: int) -> float:
    """A rough fighting value: health, better for armour and for skill."""
    k = gamedata.kind(kind)
    return k.health * (1 + 0.12 * len(k.armour) + 0.03 * (k.attack + k.defence - 20)) + k.protection


def strength(view, team: list[Commander]) -> float:
    return sum(worth(u.kind) for c in team for u in view.orders.army(c))


def armies(view, least: int = 5) -> list[list[Commander]]:
    """Commanders with troops, together with the others in the same province. Strongest first."""
    groups: dict[int, list[Commander]] = {}
    for c in view.orders.commanders:
        if view.orders.army(c) and c.unit.province > 0:
            groups.setdefault(c.unit.province, []).append(c)
    out = [g for g in groups.values() if sum(len(view.orders.army(c)) for c in g) >= least]
    return sorted(out, key=lambda g: -strength(view, g))


def muster(view) -> list[dict]:
    """Put idle troops under whoever can lead them, in each province."""
    out = []
    for n in sorted(view.mine):
        idle = len(brief.idle_troops(view, n))
        heads = [c for c in view.orders.commanders if c.unit.province == n and gamedata.kind(c.unit.kind).leads
                 and c.name != view.gods.get(view.orders.nation)]
        for c in sorted(heads, key=lambda c: (-len(view.orders.army(c)), -gamedata.kind(c.unit.kind).leads)):
            room = min(gamedata.kind(c.unit.kind).leads, FULL_SQUAD) - len(view.orders.army(c))
            if idle > 0 and room > 0:
                out.append({"do": "gather", "who": c.number})
                idle -= room
    return out


def targets(view, team: list[Commander], remembered: dict[str, float]) -> list[Target]:
    """What this army could attack this month, best odds first."""
    ours, out = strength(view, team), []
    for n in view.near(team[0].unit.province):
        holder, now = view.holders.get(n), view.reports.get(n)
        if n in view.mine or view.treaties.get(holder or 0, 0) < 0:
            continue
        seen = now.scouted if now else None
        units = seen.units if seen else UNKNOWN_FOES
        foes = remembered.get(str(n)) or units * FOE_WORTH
        out.append(Target(n, units, ours / max(foes, 1), holder, bool(seen or str(n) in remembered), bool(now and now.throne)))
    return sorted(out, key=lambda t: -t.odds)


def front(view, start: int) -> int:
    """The first step from *start* through own land towards the nearest border, or 0."""
    first, queue = {start: 0}, deque([start])
    while queue:
        p = queue.popleft()
        if p != start and any(n not in view.mine for n in view.near(p)):
            return first[p]
        for n in view.near(p):
            if n in view.mine and n not in first:
                first[n] = first[p] or n
                queue.append(n)
    return 0


def odds_words(odds: float, sure: bool) -> str:
    words = ("a sure thing" if odds >= 2.2 else "good odds" if odds >= 1.4 else "an even fight" if odds >= 0.9
             else "long odds" if odds >= 0.55 else "folly")
    return words if sure else f"perhaps {words}, but nobody has looked"


# whom to hire

def soldiers(view, province: int) -> list[tuple[int, int]]:
    """Two sorts of troops worth offering: the best value, and the best of all. (type, gold)"""
    can = [(k, price) for k, price in brief.hiring(view, province)["troops"].items() if gamedata.kind(k).map_move]
    if not can:
        return []
    value = max(can, key=lambda x: worth(x[0]) ** 1.6 / (x[1] + 3))         # cheap troops die for nothing
    best = max(can, key=lambda x: (worth(x[0]), -x[1]))
    return [value] if best == value else [value, best]


def leader(view, province: int) -> tuple[int, int] | None:
    can = [(k, price) for k, price in brief.hiring(view, province)["commanders"].items() if gamedata.kind(k).leads >= 40]
    return min(can, key=lambda x: (x[1] / min(gamedata.kind(x[0]).leads, FULL_SQUAD), x[1]), default=None)


def mage(view, province: int, purse: int) -> tuple[int, int] | None:
    can = [(k, price) for k, price in brief.hiring(view, province)["commanders"].items()
           if gamedata.kind(k).mage and price <= purse]
    return max(can, key=lambda x: (sum(n for p, n in gamedata.kind(x[0]).levels.items() if p != "holy"), -x[1]), default=None)


def scout(view, province: int) -> tuple[int, int] | None:
    can = [(k, price) for k, price in brief.hiring(view, province)["commanders"].items() if gamedata.kind(k).stealthy]
    return min(can, key=lambda x: x[1], default=None)


def household(view, wandered: dict[str, int]) -> list[dict]:
    """What everyone does without being asked: mages study, priests preach, scouts look around."""
    out, f = [], view.orders
    for c in f.commanders:
        if f.army(c) or c.order != codes.DEFEND:
            continue
        kind, here = gamedata.kind(c.unit.kind), c.unit.province
        if not f.why_not(c, codes.RESEARCH):
            out.append({"do": "research", "who": c.number})
        elif kind.stealthy and not kind.mage and not gamedata.kind(c.unit.kind).assassin and view.near(here):
            fresh = [n for n in view.near(here) if n not in view.mine]
            if here in view.mine and not fresh:
                fresh = view.near(here)
            if fresh and (here in view.mine or wandered.get(str(here), 0) < f.turn - 1):
                out.append({"do": "sneak", "who": c.number, "to": min(fresh, key=lambda n: (wandered.get(str(n), 0), n))})
            elif here not in view.mine:
                out.append({"do": "hide", "who": c.number})
        elif not f.why_not(c, codes.PREACH) and here in view.mine and c.unit.kind not in view.silent:
            out.append({"do": "preach", "who": c.number})
    return out
