"""What every army does next, chosen for what it gains the realm altogether.

    best(PLAN(m, parties, worth))           # who goes where, with whom, and when

A `Play` is a land, the parties that take it together, the place next to it where they meet, and how many months that takes. Parties in different
lands that all reach it this month need no such place: they meet in the land itself, for the game fights all of them there as one army. Its worth is
in gold: the land if we win, less the soldiers we expect to lose, for each month it keeps them busy. There is no smallest army. A party too
weak for anything alone is worth most beside another, and next month's recruits of each land count as a party that has not left yet.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Callable, NamedTuple

from ...battles import fort_sieges
from ...dominions import game_tables, order_codes
from ...dominions.order_file import Commander
from ..questions import commander_skills, fighting_god, unit_strength
from . import army_moves, assign_leaders, follow_up_attack, god_life, land_worth, recruiting, win_chances
from .march_range import Range
from .month import Month
from .swappable_parts import Part

SURE = 0.7                      # chance to win of an attack that we call likely
UNHARMED = "is unharmed, we need more men to breach it"      # what the game tells us in every month in which our siege does nothing to the walls
WIDTH = 100                     # how many half-made plans are kept while looking for the best


@dataclass(frozen=True)
class Party:
    """Those who move as one. Next month's recruits have no commanders yet."""
    team: tuple[Commander, ...]
    land: int
    recruits: Counter = field(default_factory=Counter, hash=False, compare=False)
    to_come: bool = False       # their captain is hired this month, and his soldiers wait for him: see `assign_leaders.to_come`

    @property
    def late(self) -> int:
        return int(self.to_come or not self.team)


class Later(NamedTuple):
    """What may follow some plays, and who of the others has to be where next month for that, to attack which land."""
    gold: float = 0
    land: int = 0
    place: int = 0
    party: frozenset[int] = frozenset()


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
    after: Callable[[tuple[Play, ...]], Later] | None = field(default=None, compare=False, repr=False)     # what may follow several plays

    @property
    def total(self) -> float:
        return self.worth + sum(gold for _, gold in self.then)


def dared(m: Month, t: win_chances.Target) -> float:
    """The odds as we count them: less for the cautious, and where nobody has looked."""
    return t.odds / m.caution / win_chances.care(m, t)


def price(view, party: Party) -> float:
    """What they cost in gold, which is what we stand to lose. Our god is not in it: `god_life.mourning` has his price."""
    heads = sum(game_tables.gold(c.unit.kind, True) for c in party.team if not fighting_god.fights(view, c))
    return heads + sum(game_tables.gold(u.kind) for c in party.team for u in view.orders.army(c)) + sum(game_tables.gold(k) * n for k, n in party.recruits.items())


def nearest(near: list[int]) -> set[tuple[int, ...]]:
    """Which parties may attack together: each alone, or the nearest two, three and so on."""
    return {tuple(near[:n]) for n in range(1, len(near) + 1)} | {(i,) for i in near}


def groups(parties: list[Party], near: list[int]) -> set[tuple[int, ...]]:
    """The `nearest` with those whose captain is still to come and without them. They may be slow and take somebody's place among the nearest, so
    whatever was possible without them has to stay possible."""
    return nearest(near) | nearest([i for i in near if not parties[i].to_come])


def led(go, team: list[Commander], more: Counter, meet: int, fetch: int) -> int:
    """Months until the recruits of next month in *fetch* are at *meet*: they go no faster than the leaders who wait for them there."""
    heads = [c for c in team if c.unit.province == fetch]
    return go.paths(meet, heads, more).get(fetch, (99,))[0] + 1


def with_leaders(parties: list[Party], group: tuple[int, ...], meet: int) -> tuple[int, ...]:
    """The same group without the recruits of lands where nobody of it stands who could lead them to *meet*."""
    there = {meet} | {c.unit.province for i in group for c in parties[i].team}
    return tuple(i for i in group if parties[i].team or parties[i].land in there)


def crossing(m: Month, parties: list[Party], might: list[float]) -> set[tuple[int, ...]]:
    """Which parties from different lands may attack one land this month, each from where it stands."""
    beside: dict[int, list[int]] = {}
    for i in sorted((i for i, p in enumerate(parties) if not p.late), key=lambda i: -might[i]):
        for n in Range(m).near(parties[i].team):
            if win_chances.open_to_us(m, n):
                beside.setdefault(n, []).append(i)
    return {tuple(sorted(group)) for near in beside.values() for group in nearest(near) if len({parties[i].land for i in group}) > 1}


CERTAIN = 0.998                 # no more than that is ever promised

PLAN = Part("plan", "what the armies could do: the lands each party can take alone or with others, now or later, and what that is worth",
            scores="Choosing moves", keeps=("promised",), usual="ahead")


@PLAN.version("together")
def plays(m: Month, parties: list[Party], worth_of: Callable[[win_chances.Target], float], ahead: int = 0) -> list[Play]:
    """Everything worth doing. *worth_of* says what a land is worth in gold, 0 for one we must not touch. *ahead* is how many months the caller
    looks forward, for that decides what the dead cost: see `Dials.mourned`."""
    view, dials, go, out = m.view, m.dials, Range(m), {}
    prices = [price(view, p) for p in parties]
    might = [unit_strength.army(view, list(p.team)) for p in parties]
    soldiers = [unit_strength.men(view, p.team, p.recruits) for p in parties]

    def weigh(group: tuple[int, ...], meet: int, months: int, found: list[win_chances.Target]) -> None:
        men, cost, team = sum(soldiers[i] for i in group), sum(prices[i] for i in group), [c for i in group for c in parties[i].team]
        more = sum((parties[i].recruits for i in group), Counter())
        for t in found:
            land, nation = worth_of(t), (t.holder or 0) > 4
            odds = dared(m, t)
            gain = t.curve.gain(odds, men, land, cost, dials.mourned(ahead - months - 1), nation)
            worth = (gain - god_life.mourning(m, team, t.land, t.curve.chance(odds, nation, men), more)) / (months + 1)
            key = t.land, frozenset(group)
            m.tried.append(play := Play(t.land, meet or t.land, key[1], months, t.odds, worth, t.curve.chance(odds, nation, men), land))
            if land and worth > 0 and (key not in out or worth > out[key].worth):
                out[key] = play

    for group in sorted(crossing(m, parties, might)):
        teams = [parties[i].team for i in group]
        weigh(group, 0, 0, win_chances.joined(m, teams))
    meets = {n for n in view.mine if any(b not in view.mine for b in view.near(n))} | {p.land for p in parties}
    for meet in sorted(meets):
        steps = [go.paths(meet, p.team, p.recruits).get(p.land, (0 if p.land == meet else 99,))[0] + p.late for p in parties]
        near = sorted((i for i in range(len(parties)) if steps[i] <= dials.gather or steps[i] == 0), key=lambda i: (steps[i], -might[i]))
        for group in sorted({with_leaders(parties, group, meet) for group in groups(parties, near)}):
            team = [c for i in group for c in parties[i].team]
            if not team:
                continue
            more = sum((parties[i].recruits for i in group), Counter())
            months = max([steps[i] for i in group] + [led(go, team, parties[i].recruits, meet, parties[i].land) for i in group if parties[i].late])
            if months > dials.gather:
                continue
            weigh(group, meet, months, win_chances.targets(m, team, meet, more))
    return sorted(out.values(), key=lambda p: (-p.worth, p.land, sorted(p.party)))


@PLAN.version("careful")
def careful(m: Month, parties: list[Party], worth_of: Callable[[win_chances.Target], float], ahead: int = 0) -> list[Play]:
    """Up to month `early` only attacks won with a chance of at least `sure`, as FORECAST sees it. Of 236 with a chance below 0.7 in the first
    three months, two in five were won, and hardly any had a better land next door: these soldiers wait for the next recruits."""
    return [p for p in plays(m, parties, worth_of, ahead) if p.win >= m.dials.sure or m.f.turn + p.months > m.dials.early]


def later(chosen: tuple[Play, ...]) -> Later:
    """What may follow all of these plays, if the plan looks ahead: no land counts twice, not even later."""
    after = next((p.after for p in chosen if p.after), None)
    return after(chosen) if after else Later()


def altogether(chosen: tuple[Play, ...]) -> float:
    """What these plays bring, now and later."""
    return sum(p.worth for p in chosen) + later(chosen).gold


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


def hopeless(m: Month, land: int) -> bool:
    """Whether all our men there will never breach the fort: too weak even for its own men, or the game says that they did nothing to the walls."""
    if any(n.province == land and UNHARMED in n.text for n in m.view.news):
        return True
    ours = Counter(u.kind for u in m.f.units.values() if u.province == land and u.owner == m.f.nation)
    return fort_sieges.months_to_breach(m.f.facts(land)["fort"], ours) is None


def besiege(m: Month, team: list[Commander]) -> bool:
    """Whoever stands before the walls of an enemy fort goes on with that, unless they can never breach them."""
    for c in team:
        army_moves.arrange(m, c, men=any(m.f.army(x) for x in team))
    land = team[0].unit.province
    if not m.f.besieges(land):
        return False
    breached = not m.f.why_not(team[0], order_codes.STORM)
    if not breached and hopeless(m, land):
        return False
    m.all(team, "storm" if breached and (unit_strength.army(m.view, team) > 1500 or m.chance(0.4)) else "defend")
    return True


def gathered(m: Month, teams: list[list[Commander]], levies: dict[int, Counter]) -> list[Party]:
    """The parties that these teams make, and next month's recruits of each land."""
    out = [Party(tuple(some), some[0].unit.province) for team in teams for some in ([[c] for c in team] if m.temper.split else [team])]
    out += [Party((captain,), captain.unit.province, men, True) for captain, men in assign_leaders.to_come(m)]
    return out + [Party((), n, lot) for n, lot in levies.items()]


def carry_out(m: Month, p: Play, parties: list[Party]) -> None:
    """Attack, or go to where the others will be."""
    m.claimed.add(p.land)
    team = [c for x in parties for c in x.team]
    if not p.months:
        return (army_moves.attack if any(m.f.army(c) or fighting_god.fights(m.view, c) for c in team) else army_moves.slip)(m, team, p.land)
    gather(m, p.land, p.meet, parties)


def gather(m: Month, land: int, meet: int, parties: list[Party]) -> None:
    """Go to where the others will be, to attack *land* later. Who is there already waits for them."""
    go, fetch = Range(m), {x.land for x in parties if x.late}
    if fetch:                                       # the plans come with the best first, and that is the one to note
        m.memory.setdefault("massing", [land, meet, sum(sum(x.recruits.values()) for x in parties), m.f.turn])
    m.awaited |= {x.land for x in parties if x.to_come}
    for x in (x for x in parties if not x.to_come):
        way = go.paths(meet, x.team, x.recruits)
        for c in x.team:
            if c.unit.province == meet or c.unit.province in fetch:        # whoever is with the recruits waits for them
                m.moved.add(c.number)
            else:
                m.all([c], "move", to=way[c.unit.province][1])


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
    god = fighting_god.awake(v)
    with_him = lambda t: [*t, god] if god and god not in t and god.number not in m.moved and god.unit.province == t[0].unit.province else t       # noqa: E731
    teams = [t for team in commander_skills.armies(v, 1) if (t := [c for c in team if c.number not in m.moved]) and not besiege(m, with_him(t))]
    if god and god.number not in m.moved and not any(god in t for t in teams) and not besiege(m, [god]):
        teams.append([god])
    m.mark("siege")
    parties, worth_of = gathered(m, teams, recruiting.next_month(m) if teams else {}), land_worth.worth(m)
    forecast = PLAN(m, parties, worth_of)
    parties, options = follow_up_attack.added(m, parties, forecast, worth_of)
    m.parties = parties
    m.chosen = best(options)
    m.memory["promised"] = {str(p.land): round(min(p.win, CERTAIN), 4) for p in m.chosen if not p.months and p in forecast}      # learn_from_battles.py keeps it if we lose
    for p in m.chosen:
        carry_out(m, p, [parties[i] for i in sorted(p.party)])
    m.mark("plan")
    then = later(tuple(m.chosen))
    gather(m, then.land, then.place, [parties[i] for i in sorted(then.party)])          # who is to join an army next month has to be there
    m.mark("join")
    for team in teams:
        if unit_strength.men(m.view, team) >= 4 and (team := [c for c in team if c.number not in m.moved]):
            army_moves.ONWARD(m, team)
    m.mark("onward")
