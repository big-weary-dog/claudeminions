"""What every army does next, chosen for what it gains the realm altogether.

    best(PLAN(m, parties, worth))           # who goes where, with whom, and when

A `Play` is a land, the parties that take it together, the place next to it where they meet, and how many months that takes. Its worth is
in gold: the land if we win, less the soldiers we expect to lose, for each month it keeps them busy. There is no smallest army. A party too
weak for anything alone is worth most beside another, and next month's recruits count as a party that has not left yet.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from itertools import combinations
from typing import Callable

from ...dominions import game_tables, order_codes
from ...dominions.order_file import Commander
from ..questions import commander_skills, land_production, unit_strength
from . import army_moves, choose_soldiers, land_worth, win_chances
from .march_range import MARCHING
from .month import Month
from .swappable_parts import Part

SURE = 0.7                      # chance to win of an attack that we call likely
CLOSE = 6                       # of so many parties near a place every pair and trio is considered
WIDTH = 40                      # how many half-made plans are kept while looking for the best


@dataclass(frozen=True)
class Party:
    """Those who move as one. Next month's recruits have no commanders yet."""
    team: tuple[Commander, ...]
    land: int
    recruits: Counter = field(default_factory=Counter, hash=False, compare=False)

    @property
    def late(self) -> int:
        return int(not self.team)


@dataclass(frozen=True)
class Play:
    land: int
    meet: int
    party: frozenset[int]       # which of the parties
    months: int                 # until they can attack, 0 is now
    odds: float
    worth: float                # gold for each month
    win: float = 0              # the chance to win
    prize: float = 0            # gold for the land itself, 0 if we must not touch it
    then: tuple[tuple[int, float], ...] = ()        # the lands they could take after it, and the gold each adds: see look_ahead.py
    helped: tuple[tuple[int, float], ...] = ()      # the same if the coming recruits join them on the way
    late: bool = False          # they wait for the recruits
    again: Callable[[Play, Play, bool], dict[int, float]] | None = field(default=None, compare=False, repr=False)   # and if two armies meet again

    @property
    def total(self) -> float:
        return self.worth + max(sum(gold for _, gold in way) for way in (self.then, self.helped))


def dared(m: Month, t: win_chances.Target) -> float:
    """The odds as we count them: less for the cautious, and where nobody has looked."""
    return t.odds / m.caution / win_chances.care(m, t)


def price(view, party: Party) -> float:
    """What they cost in gold, which is what we stand to lose."""
    return sum(game_tables.gold(c.unit.kind, True) + sum(game_tables.gold(u.kind) for u in view.orders.army(c)) for c in party.team) + sum(
        game_tables.gold(k) * n for k, n in party.recruits.items())


def recalled(m: Month, team: list[Commander], more: Counter, start: int, forecasts: Callable[[], object]):
    """What *forecasts* gives for this army from *start*. While share_out_soldiers.py compares plans, the same people are not forecast twice."""
    if (kept := getattr(m, "recall", None)) is None:
        return forecasts()
    who = frozenset(c.number for c in team), frozenset(u.number for c in team for u in m.view.orders.army(c)), frozenset(more.items()), start
    if who not in kept:
        kept[who] = forecasts()
    return kept[who]


GROUPS = Part("groups", "which parties may attack together: sets of those near enough to meet, nearest first", scores="Choosing moves", usual="nearest")


@GROUPS.version("nearest")
def nearest(m: Month, near: list[int]) -> set[tuple[int, ...]]:
    """Each alone, or the nearest two, three and so on."""
    return {tuple(near[:n]) for n in range(1, len(near) + 1)} | {(i,) for i in near}


@GROUPS.version("choosy")
def choosy(m: Month, near: list[int]) -> set[tuple[int, ...]]:
    """Any two or three of the nearest too, and each crowd without one of its members, who may then win another land. In recorded games two
    of three armies that were half as large again as they had to be were made of several parties, and nearly all could have spared one."""
    close = near[:CLOSE]
    crowds = nearest(m, near)
    return crowds | {some for n in (2, 3) for some in combinations(close, n)} | {
        tuple(x for x in crowd if x != i) for crowd in crowds if 3 < len(crowd) <= CLOSE for i in crowd}


def led(go, team: list[Commander], more: Counter, meet: int, fetch: int) -> int:
    """Months until the recruits of next month in *fetch* are at *meet*: they go no faster than the leaders who wait for them there."""
    heads = [c for c in team if c.unit.province == fetch]
    return go.paths(meet, heads, more).get(fetch, (99,))[0] + 1


PLAN = Part("plan", "what the armies could do: the lands each party can take alone or with others, now or later, and what that is worth",
            scores="Choosing moves", usual="ahead")


@PLAN.version("together")
def plays(m: Month, parties: list[Party], worth_of: Callable[[win_chances.Target], float]) -> list[Play]:
    """Everything worth doing. *worth_of* says what a land is worth in gold, 0 for one we must not touch."""
    view, dials, go, out = m.view, m.dials, MARCHING(m), {}
    prices = [price(view, p) for p in parties]
    might = [unit_strength.army(view, list(p.team)) for p in parties]
    soldiers = [unit_strength.men(view, p.team, p.recruits) for p in parties]
    meets = {n for n in view.mine if any(b not in view.mine for b in view.near(n))} | {p.land for p in parties}
    for meet in sorted(meets):
        steps = [go.paths(meet, p.team, p.recruits).get(p.land, (0 if p.land == meet else 99,))[0] + p.late for p in parties]
        near = sorted((i for i in range(len(parties)) if steps[i] <= dials.gather or steps[i] == 0), key=lambda i: (steps[i], -might[i]))
        groups = GROUPS(m, near)
        for group in sorted(groups):
            team = [c for i in group for c in parties[i].team]
            fetch = next((parties[i].land for i in group if parties[i].late), 0)
            if not team or fetch and meet != fetch and all(c.unit.province != fetch for c in team):
                continue                                        # nobody would lead the recruits there
            more = sum((parties[i].recruits for i in group), Counter())
            men = sum(soldiers[i] for i in group)
            months, cost = max(steps[i] for i in group), sum(prices[i] for i in group)
            if fetch and (months := max(months, led(go, team, more, meet, fetch))) > dials.gather:
                continue
            for t in recalled(m, team, more, meet, lambda: win_chances.targets(m, team, meet, more)):              # noqa: B023
                land, nation = worth_of(t), (t.holder or 0) > 4
                odds = dared(m, t)
                worth = t.curve.gain(odds, men, land, cost, dials.blood, nation) / (months + 1)
                key = t.land, frozenset(group)
                m.tried.append(play := Play(t.land, meet, key[1], months, t.odds, worth, t.curve.chance(odds, nation, men), land))
                if land and worth > 0 and (key not in out or worth > out[key].worth):
                    out[key] = play
    return sorted(out.values(), key=lambda p: (-p.worth, p.land, sorted(p.party)))


@PLAN.version("alone")
def alone(m: Month, parties: list[Party], worth_of: Callable[[win_chances.Target], float]) -> list[Play]:
    """Only what one party can do by itself this month."""
    return [p for p in plays(m, parties, worth_of) if not p.months and len(p.party) == 1]


@PLAN.version("careful")
def careful(m: Month, parties: list[Party], worth_of: Callable[[win_chances.Target], float]) -> list[Play]:
    """Up to month `early` only attacks won with a chance of at least `sure`, as FORECAST sees it. Of 236 with a chance below 0.7 in the first
    three months, two in five were won, and hardly any had a better land next door: these soldiers wait for the next recruits."""
    return [p for p in plays(m, parties, worth_of) if p.win >= m.dials.sure or m.f.turn + p.months > m.dials.early]


def altogether(chosen: tuple[Play, ...]) -> float:
    """What these plays bring. A land that several could take later counts for the one who gains most by it. If the plan says so, the coming
    recruits may join one of the armies, the one that waits for them if there is one, and armies that part now may meet again."""
    now = {p.land for p in chosen}
    ways = [(dict(p.then), dict(p.helped)) for p in chosen]         # of each army, or two that meet again: without the recruits, and with them
    waits = next((i for i, p in enumerate(chosen) if p.late), None)
    top, single = _later(ways, now, waits), set(range(len(chosen)))
    for i, j in combinations(range(len(chosen)), 2):
        if (again := chosen[i].again) and {i, j} <= single:
            met = again(chosen[i], chosen[j], False), again(chosen[i], chosen[j], True)
            if (gold := _later(some := [({}, {}) if k == j else met if k == i else way for k, way in enumerate(ways)], now, i if waits == j else waits)) > top:
                top, ways, single, waits = gold, some, single - {i, j}, i if waits == j else waits
    return sum(p.worth for p in chosen) + top


def _later(ways: list[tuple[dict[int, float], dict[int, float]]], now: set[int], waits: int | None) -> float:
    """The gold in lands to be taken later, with the recruits where they bring most, or with the army that *waits* for them."""
    def gold(taken: list[dict[int, float]]) -> float:
        most: dict[int, float] = {}
        for way in taken:
            for land, worth in way.items():
                if land not in now:
                    most[land] = max(worth, most.get(land, 0))
        return sum(most.values())

    alone = [way for way, _ in ways]
    return max([gold(alone)] + [gold(alone[:i] + [helped] + alone[i + 1:]) for i, (_, helped) in enumerate(ways) if helped and waits in (None, i)])


def best(options: list[Play]) -> list[Play]:
    """The plays that gain most together. Nobody is in two places, and no land is taken twice, not even later."""
    plans = [(0.0, (), frozenset(), frozenset())]
    for p in options:
        plans += [(altogether(chosen + (p,)), chosen + (p,), busy | p.party, taken | {p.land})
                  for _, chosen, busy, taken in plans if not busy & p.party and p.land not in taken]
        kept: dict = {}
        for plan in sorted(plans, key=lambda x: -x[0]):
            kept.setdefault((plan[2], plan[3]), plan)
        plans = list(kept.values())[:WIDTH]
    return list(max(plans, key=lambda x: x[0])[1])


def besiege(m: Month, team: list[Commander]) -> bool:
    """Whoever stands before the walls of an enemy fort goes on with that."""
    for c in team:
        army_moves.arrange(m, c)
    if storm := not m.f.why_not(team[0], order_codes.STORM):
        m.all(team, "storm" if unit_strength.army(m.view, team) > 1500 or m.chance(0.4) else "defend")
    return storm


def next_levy(m: Month) -> Counter:
    """The soldiers that the capital is likely to have ready next month."""
    v = m.view
    if v.home not in v.mine:
        return Counter()
    return Counter(choose_soldiers.BUYER(m, v.home, int(m.dials.levy * land_production.income(v)), m.elite))


def gathered(m: Month, teams: list[list[Commander]], levy: Counter) -> list[Party]:
    """The parties that these teams make, and next month's recruits."""
    out = [Party(tuple(some), some[0].unit.province) for team in teams for some in ([[c] for c in team] if m.temper.split else [team])]
    return out + [Party((), m.view.home, levy)] if levy else out


DEALING = Part("dealing", "whether soldiers change hands before the armies leave: gives the teams that the war plan then has",
               scores="Choosing moves", usual="stand")


@DEALING.version("stand")
def stand(m: Month, teams: list[list[Commander]]) -> list[list[Commander]]:
    """Everybody keeps the soldiers they have."""
    return teams


FOLLOW = Part("follow", "who goes after a garrison whose leaders all fell when it beat us: gives the parties and the plays with theirs added",
              scores="Choosing moves", usual="none")


@FOLLOW.version("none")
def nobody(m: Month, parties: list[Party], options: list[Play], worth_of: Callable[[win_chances.Target], float]) -> tuple[list[Party], list[Play]]:
    """Such a land is like any other."""
    return parties, options


WAITING = Part("waiting", "whether an army that could win now may wait for recruits or others: gives the plays that are carried out",
               scores="Choosing moves", usual="planned")


@WAITING.version("planned")
def planned(m: Month, options: list[Play]) -> list[Play]:
    """If the plan is worth more that way."""
    return best(options)


def carry_out(m: Month, p: Play, parties: list[Party]) -> None:
    """Attack, or go to where the others will be. Who is there already waits for them."""
    m.claimed.add(p.land)
    team = [c for x in parties for c in x.team]
    if not p.months:
        return (army_moves.attack if any(m.f.army(c) for c in team) else army_moves.slip)(m, team, p.land)
    go, fetch = MARCHING(m), any(x.late for x in parties)
    for x in parties:
        way = go.paths(p.meet, x.team, x.recruits)
        for c in x.team:
            if c.unit.province == p.meet or fetch and c.unit.province == m.view.home:        # home waits for the recruits
                m.moved.add(c.number)
            else:
                m.all([c], "move", to=way[c.unit.province][1])
    if fetch:
        m.memory["massing"] = [p.land, p.meet, sum(sum(x.recruits.values()) for x in parties), m.f.turn]


def war(m: Month) -> None:
    """Orders for every army: the place the player picked, the watch, sieges, the plan, and then whoever is left."""
    v = m.view
    m.memory.setdefault("guard", {})
    m.memory.pop("massing", None)
    m.memory["sent"] = {}
    m.mark("other")
    army_moves.errand(m)
    m.mark("asked")
    army_moves.WATCH(m)
    m.mark("guard")
    teams = [t for team in commander_skills.armies(v, 1) if (t := [c for c in team if c.number not in m.moved]) and not besiege(m, t)]
    m.mark("siege")
    teams = DEALING(m, teams)
    parties, worth_of = gathered(m, teams, next_levy(m)), land_worth.PRIZE(m)
    parties, options = FOLLOW(m, parties, PLAN(m, parties, worth_of), worth_of)
    m.parties = parties
    m.chosen = WAITING(m, options)
    for p in m.chosen:
        carry_out(m, p, [parties[i] for i in sorted(p.party)])
    m.mark("plan")
    for team in teams:
        if unit_strength.men(m.view, team) >= 4 and (team := [c for c in team if c.number not in m.moved]):
            army_moves.ONWARD(m, team)
    m.mark("onward")
