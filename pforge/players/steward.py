"""The judgement behind the adventure and the scripted rivals: who leads, whom to hire, and which fights look good. Works for any nation.

It only picks what to offer. Everything it proposes is a list of ordinary actions for `brief.apply`,
and it knows only what `View` shows, so it can be wrong.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from functools import lru_cache
from typing import Callable

from . import brief, codes, gamedata
from .orders import Commander

UNKNOWN_FOES = 48           # units to expect where nobody has looked: the average of 138 garrisons
UNSEEN = 1.2                # scouts miss some: the real garrison for each unit they report
FOE_WORTH = 23              # what one ordinary enemy unit counts for, on the scale of `worth`
PER_HEALTH = 2.3            # the same for each point of health, which is what a lost battle tells us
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


@lru_cache(None)
def worth(kind: int) -> float:
    """A rough fighting value: what it can take times what it can deal. An archer or a militiaman is about 20.

    Checked against 138 battles of our own test games. Attacks at odds below 1.2 won 22 of 80, and those above won 36 of 49.
    """
    k = gamedata.kind(kind)
    (armour, shield), (strikes, shot) = k.cover, k.blows
    return ((k.health * (1 + armour / 10) * (1 + max(0, k.defence + 2 * shield) / 30)) * ((strikes + shot / 2) * (1 + max(0, k.attack) / 20))) ** 0.5


def strength(view, team: list[Commander]) -> float:
    return sum(worth(u.kind) for c in team for u in view.orders.army(c)) + sum(worth(c.unit.kind) for c in team)


def armies(view, least: int = 5) -> list[list[Commander]]:
    """Commanders with troops, together with the others in the same province. Strongest first."""
    groups: dict[int, list[Commander]] = {}
    for c in view.orders.commanders:
        if view.orders.army(c) and c.unit.province > 0:
            groups.setdefault(c.unit.province, []).append(c)
    out = [g for g in groups.values() if sum(len(view.orders.army(c)) for c in g) >= least]
    return sorted(out, key=lambda g: -strength(view, g))


def muster(view, god: bool = False) -> list[dict]:
    """Put idle troops under whoever can lead them, in each province. With *god*, that includes the god."""
    out = []
    for n in sorted(view.mine):
        idle = len(brief.idle_troops(view, n))
        heads = [c for c in view.orders.commanders if c.unit.province == n and gamedata.kind(c.unit.kind).leads
                 and (god or c.name != view.gods.get(view.orders.nation))]
        for c in sorted(heads, key=lambda c: (-len(view.orders.army(c)), -gamedata.kind(c.unit.kind).leads)):
            room = min(gamedata.kind(c.unit.kind).leads, FULL_SQUAD) - len(view.orders.army(c))
            if idle > 0 and room > 0:
                out.append({"do": "gather", "who": c.number})
                idle -= room
    return out


def targets(view, team: list[Commander], remembered: dict[str, float], start: int = 0) -> list[Target]:
    """What this army could attack this month, or could if it stood in *start*. Best odds first."""
    ours, out = strength(view, team), []
    for n in view.near(start or team[0].unit.province):
        holder, now = view.holders.get(n), view.reports.get(n)
        if n in view.mine or view.treaties.get(holder or 0, 0) < 0:
            continue
        seen = now.scouted if now else None
        units = seen.units if seen else UNKNOWN_FOES
        sorts = [worth(k) for k in seen.kinds] if seen else []
        foes = remembered.get(str(n), 0) * PER_HEALTH or units * (UNSEEN if seen else 1) * (sum(sorts) / len(sorts) if sorts else FOE_WORTH)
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


def seek(view, start: int, good: Callable[[int], bool]) -> int:
    """The first step from *start* through own land to the nearest place that is *good*, or 0."""
    first, queue = {start: 0}, deque([start])
    while queue:
        p = queue.popleft()
        if p != start and good(p):
            return first[p]
        for n in view.near(p):
            if n in view.mine and n not in first:
                first[n] = first[p] or n
                queue.append(n)
    return 0


def odds_words(odds: float, sure: bool) -> str:
    words = ("a sure thing" if odds >= 2.4 else "good odds" if odds >= 1.5 else "an even fight" if odds >= 1.15
             else "long odds" if odds >= 0.7 else "folly")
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


ARMED = 1.6                 # resources to spend for each one a province shows: 1.3 to 1.8 were used up in our measurements


def room_for(view, province: int) -> tuple[float, int]:
    """What this month can still arm behind those already queued: resources, and sacred troops."""
    now, queue = view.reports[province], [gamedata.kind(k) for k, _ in view.orders.provinces[province].troops]
    holy = sum(k.sacred for k in queue)
    return ARMED * (now.resources or 0) - sum(k.arms for k in queue), max(1, now.strength or 0) - holy


def levy(view, province: int, purse: int, taste: float = 0.0) -> dict[int, int]:
    """The best mixed lot of troops this province can really arm this month: {type: number}.

    Soldiers who hold the line get two thirds of the resources and those who shoot get the rest. *taste*, from
    0 to 1, shifts it towards few and good. Gold spent beyond this only waits in the queue.
    """
    arms, holy = room_for(view, province)
    can = [(gamedata.kind(k), price) for k, price in brief.hiring(view, province)["troops"].items() if gamedata.kind(k).map_move]
    out: dict[int, int] = {}

    def take(kinds: list, share: float, most: int = 40) -> None:
        nonlocal purse, arms
        best, count = None, 0.0
        for k, price in kinds:
            limit = k.value(gamedata.LIMIT)
            n = int(min(share // k.arms, purse // max(1, price), most, limit if limit > 0 else most))
            if n > 0 and (value := n * worth(k.number) ** (1.6 + 0.8 * taste)) > count:
                best, count = (k, price, n), value
        if best:
            k, price, n = best
            out[k.number] = out.get(k.number, 0) + n
            purse, arms = purse - n * price, arms - n * k.arms

    plain = [x for x in can if not x[0].sacred]
    fair = lambda k: worth(k.number) ** 1.6 / (k.arms + 3)                                          # noqa: E731
    usual = max((fair(k) for k, _ in plain), default=0)
    take([x for x in can if x[0].sacred and fair(x[0]) >= 0.6 * usual], arms, holy)     # few may come, so only if they are worth the iron
    shooters = [x for x in plain if x[0].blows[1] > x[0].blows[0] / 3 and not x[0].value(gamedata.MOUNT)]
    line = [x for x in plain if x not in shooters]
    take(line, arms * (0.66 if shooters else 1))
    take(shooters or line, arms)
    return out


def clear_queue(view, province: int) -> int:
    """Take back troops who would wait for more than another month. Returns the gold."""
    f, now, back = view.orders, view.reports[province], 0
    most, used, late = 2 * ARMED * (now.resources or 0), 0, []
    for k, _ in f.provinces[province].troops:
        used += gamedata.kind(k).arms
        if used > most:
            late.append(k)
    return f.unhire(province, troops=late) if late else back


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
