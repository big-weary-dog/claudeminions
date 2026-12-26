"""What every army does next, chosen for what it gains the realm altogether.

    best(plays(view, parties, worth, ...))      # who goes where, with whom, and when

A `Play` is a land, the parties that take it together, the place next to it where they meet, and how many months that takes. Its worth is
in gold: the land if we win, less the soldiers we expect to lose, for each month it keeps them busy. There is no smallest army. A party too
weak for anything alone is worth most beside another, and next month's recruits count as a party that has not left yet.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Callable

from . import gamedata, prudence, steward
from .orders import Commander

EVEN, STEEP = 0.44, 1.25       # odds at which half of our attacks are won, and how fast that changes: 8,829 attacks on independents
MEN, FEW = 30, 0.42             # the odds hold for this many soldiers, and flatter fewer of them: the same attacks
AGAINST_NATIONS = 0.3           # the same odds are worth this much less against a nation: only 61 attacks, so a rough guess
BEATEN = 0.62                   # share of an army's gold lost with a lost battle: 636 staged fights
SURE = 0.7                      # a fight this likely to be won is not put off, if `Dials.first` is on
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
    sure: bool = False          # more than two in three


def chance(odds: float, nation: bool = False, men: int = MEN) -> float:
    """How often an attack at these odds is won."""
    odds *= (AGAINST_NATIONS if nation else 1) * (max(men, 1) / MEN) ** FEW
    return 1 / (1 + (EVEN / odds) ** STEEP) if odds > 0 else 0.0


def losses(odds: float, nation: bool = False, men: int = MEN) -> float:
    """The share of the army that such an attack costs on average."""
    p = chance(odds, nation, men)
    return p * min(0.25, 0.2 / max(odds, 0.01)) + (1 - p) * BEATEN


def price(view, party: Party) -> float:
    return sum(gamedata.gold(c.unit.kind, True) + sum(gamedata.gold(u.kind) for u in view.orders.army(c)) for c in party.team) + sum(gamedata.gold(k) * n for k, n in party.recruits.items())


def plays(view, parties: list[Party], lands: Callable[[steward.Target], float], guard: dict, dials, caution: float = 1.0,
          tried: list | None = None) -> list[Play]:
    """Everything worth doing. *lands* says what a land is worth in gold, 0 for one we must not touch.
    *tried*, if given, receives all that was considered: (play, the land's worth, the chance to win, the gold we expect to lose)."""
    out = {}
    prices = [price(view, p) for p in parties]
    might = [steward.strength(view, list(p.team)) for p in parties]
    meets = {n for n in view.mine if any(m not in view.mine for m in view.near(n))} | {p.land for p in parties}
    for meet in sorted(meets):
        way = view.paths(meet)
        steps = [way.get(p.land, (0 if p.land == meet else 99,))[0] + p.late for p in parties]
        near = sorted((i for i in range(len(parties)) if steps[i] <= dials.gather or steps[i] == 0), key=lambda i: (steps[i], -might[i]))
        groups = {tuple(near[:n]) for n in range(1, len(near) + 1)} | {(i,) for i in near} | (prudence.together(near, steps) if dials.mates else set())
        for group in sorted(groups):
            team = [c for i in group for c in parties[i].team]
            fetch = next((parties[i].land for i in group if parties[i].late), 0)
            if not team or fetch and meet != fetch and all(c.unit.province != fetch for c in team):
                continue                                        # nobody would lead the recruits there
            more = sum((parties[i].recruits for i in group), Counter())
            men = sum(len(view.orders.army(c)) for c in team) + sum(more.values())
            months, cost = max(steps[i] for i in group), sum(prices[i] for i in group)
            for t in steward.targets(view, team, guard, meet, dials, more):
                land, nation = lands(t), (t.holder or 0) > 4
                odds = t.odds / caution / (1 if t.sure else dials.unseen_care)
                win, toll = chance(odds, nation, men), losses(odds, nation, men) * cost
                worth = prudence.promised((win * land - toll * dials.blood) / (months + 1), months, dials)
                if tried is not None:
                    tried.append((Play(t.land, meet, frozenset(group), months, t.odds, worth, win >= SURE), land, win, toll))
                key = t.land, frozenset(group)
                if land and worth > 0 and (key not in out or worth > out[key].worth):
                    out[key] = Play(t.land, meet, key[1], months, t.odds, worth, win >= SURE)
    if dials.first:
        ready = {i for p in out.values() if not p.months and p.sure for i in p.party}
        out = {k: p for k, p in out.items() if not p.months or not ready & p.party}
    return sorted(out.values(), key=lambda p: (-p.worth, p.land, sorted(p.party)))


def best(options: list[Play]) -> list[Play]:
    """The plays that gain most together. Nobody is in two places, and no land is taken twice."""
    plans = [(0.0, (), frozenset(), frozenset())]
    for p in options:
        plans += [(worth + p.worth, chosen + (p,), busy | p.party, taken | {p.land})
                  for worth, chosen, busy, taken in plans if not busy & p.party and p.land not in taken]
        kept: dict = {}
        for plan in sorted(plans, key=lambda x: -x[0]):
            kept.setdefault((plan[2], plan[3]), plan)
        plans = list(kept.values())[:WIDTH]
    return list(max(plans, key=lambda x: x[0])[1])
