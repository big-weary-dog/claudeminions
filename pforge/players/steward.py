"""The judgement behind the adventure and the scripted rivals: who leads, whom to hire, and which fights look good. Works for any nation.

It only picks what to offer. Everything it proposes is a list of ordinary actions for `brief.apply`,
and it knows only what `View` shows, so it can be wrong.
"""
from __future__ import annotations

from collections import Counter, deque
from dataclasses import dataclass
from typing import Callable

from . import brief, codes, gamedata, lineup, matchup
from .brain import strength

MOST_A_MONTH = 120          # soldiers from one province
SUMMONS = {1, 21}           # effects of rituals that bring troops, or a commander, to where the caster is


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


# whom to hire

PEOPLE = ((5000, 100), (10000, 200), (20000, 300), (40000, 400), (10 ** 9, 500))        # up to so many, one point for each so many
HOME_FORT, BUILT_FORT = 2.0, 1.5        # what a fort makes of the points: 1.75 to 2.25 in the capitals we measured, 1.5 for palisades
DRAWN = 0.3                             # the share of a neighbour's resources that a fort draws in


@dataclass
class Means:
    """What a province can spend on soldiers in one month. All three run out separately, and gold is shared by the whole realm."""
    arms: float                 # resources
    points: float               # recruitment points
    holy: int                   # sacred soldiers


def means(view, province: int) -> Means:
    """The month's resources and recruitment points, by the rules we could confirm by hosting."""
    now = view.reports[province]
    scale = lambda n, key: ((view.reports[n].scales or {}).get(key, 0))                             # noqa: E731
    def iron(n: int) -> float:
        return ((view.reports[n].resources or 0) * (1 - 0.15 * scale(n, "sloth")) * (1 - 0.03 * scale(n, "turmoil"))
                * 100 / (100 + (view.reports[n].unrest or 0)))
    people, points, low = now.population or 0, 20.0, 0
    for top, each in PEOPLE:
        points += max(0, min(people, top) - low) / each
        low = top
    points *= 1 - 0.1 * scale(province, "turmoil")
    arms = iron(province)
    if now.fort:
        points *= HOME_FORT if province == view.home else BUILT_FORT
        arms += DRAWN * sum(iron(n) for n in view.links.get(province, []) if n in view.mine and not view.reports[n].fort)
    else:
        arms /= 2
    if (now.unrest or 0) >= 100:
        arms = points = 0
    return Means(arms, points, max(1, now.strength or 0))


def left(view, province: int, have: Means) -> Means:
    """The same after everyone who already waits in the queue."""
    queue = [gamedata.kind(k) for k, _ in view.orders.provinces[province].troops]
    return Means(have.arms - sum(k.arms for k in queue), have.points - sum(k.points for k in queue), have.holy - sum(k.sacred for k in queue))


def levy(view, province: int, purse: int, taste: float = 0.0, have: Means | None = None,
         foes: matchup.Army | None = None, tailor: float = 1.0) -> dict[int, int]:
    """The strongest lot of troops this province can really raise this month: {type: number}.

    Gold, resources and recruitment points all limit it. So soldiers are picked one by one, each time whoever adds the most
    strength for the share of what is left that they use up: when one of the three runs short, those who need little of it win.
    Gold spent beyond this only waits in the queue.
    *taste*, from 0 to 1, shifts it towards few and good. *foes* are who they will meet: against archers a shield is worth
    its price, against giants a pike is. *tailor* says how much that counts, from 0 to 1. No more than half of them shoot, because somebody has to stand in front.
    """
    now = left(view, province, have or means(view, province))
    can = [(gamedata.kind(k), price) for k, price in brief.hiring(view, province)["troops"].items()
           if gamedata.kind(k).map_move and "poisoncloud" not in gamedata.kind(k).abilities]        # a hydra poisons whoever stands beside it
    limit = {k.number: k.value(gamedata.LIMIT) for k, _ in can}
    tailor *= bool(foes)
    good = {k.number: strength.worth(k.number) ** (1 - tailor) * ((lineup.counts(k.number) * matchup.merit(k.number, foes)) ** tailor if tailor else 1) for k, _ in can}
    best = max(good.values(), default=0)
    can = [x for x in can if good[x[0].number] > 0.06 * best]           # who only gets in the way
    out: dict[int, int] = {}
    while sum(out.values()) < MOST_A_MONTH:
        fit = [(k, price) for k, price in can if price <= purse and k.arms <= now.arms and k.points <= now.points
               and (not k.sacred or now.holy > 0) and not 0 < limit[k.number] <= out.get(k.number, 0)]
        if not fit:
            break
        if 2 * sum(n for k, n in out.items() if matchup.shoots(k)) >= sum(out.values()):
            fit = [x for x in fit if not matchup.shoots(x[0].number)] or fit
        k, price = max(fit, key=lambda x: good[x[0].number] ** (1 + 0.4 * taste)
                       / (x[1] / max(1, purse) + x[0].arms / max(1, now.arms) + x[0].points / max(1, now.points)))
        out[k.number] = out.get(k.number, 0) + 1
        purse, now.arms, now.points, now.holy = purse - price, now.arms - k.arms, now.points - k.points, now.holy - k.sacred
    return out


def late(view, province: int, have: Means | None = None) -> Counter:
    """Troops in the queue who would wait for more than another month."""
    f, have = view.orders, have or means(view, province)
    arms = points = 0
    out: Counter = Counter()
    for k, _ in f.provinces[province].troops:
        arms, points = arms + gamedata.kind(k).arms, points + gamedata.kind(k).points
        if arms > 2 * have.arms or points > 2 * have.points:
            out[k] += 1
    return out


def scout(view, province: int, plain: bool = False) -> tuple[int, int] | None:
    """The cheapest who can hide. *plain* asks for real scouts, who lead nobody and cast nothing."""
    can = [(k, price) for k, price in brief.hiring(view, province)["commanders"].items()
           if gamedata.kind(k).stealthy and not (plain and (gamedata.kind(k).leads or gamedata.kind(k).mage or gamedata.kind(k).assassin))]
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
