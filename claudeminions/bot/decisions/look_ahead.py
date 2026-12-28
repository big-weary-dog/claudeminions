"""Plans that look further than the next fight.

A land is worth more when it opens the way to others, and an army is worth what it can still take after its dead are buried. So each `choose_attacks.Play`
gets a `then`: the lands that its armies could take from there in the months after, each with what it adds in gold. That counts only as far as
they are likely to have won until then, with the soldiers they would have left. Armies that met for a hard fight may part again afterwards.

Everybody has the same `ahead` months to fill, and a campaign that starts later is worth less: all of it is divided by the months until its
first fight, as `careful` does with a single one. Without that a bot waits for more recruits month after month, since an army that leaves
now is never joined by them in this reckoning. The plan is made anew each month: only its first step is ever carried out.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from dataclasses import replace

from ..questions import fight_outcome, unit_strength
from . import choose_attacks, win_chances
from .march_range import MARCHING
from .month import Month

BRANCH = 4                  # how many ways on are followed from each land

Steps = tuple[tuple[int, float], ...]           # (land, gold it adds)


class Band:
    """Some parties on a campaign together, and how they would fare against each land."""

    def __init__(self, road: Road, parties: list[choose_attacks.Party]):
        self.road, m = road, road.m
        team, more = [c for p in parties for c in p.team], sum((p.recruits for p in parties), Counter())
        self.army = fight_outcome.Army.of(m.view, team, more)
        self.men = sum(unit_strength.men(m.view, p.team, p.recruits) for p in parties)
        self.cost = sum(choose_attacks.price(m.view, p) for p in parties)
        self.go, self.team, self.more, self.ways = MARCHING(m), team, more, {}
        self.known: dict[int, tuple | None] = choose_attacks.recalled(m, team, more, 0, dict)       # 0: from anywhere

    def against(self, land: int) -> tuple | None:
        """(gold it is worth, odds, curve, whether it is a nation's), or None if we must not or cannot go there."""
        if land not in self.known:
            foe, m = self.road.foe(land), self.road.m
            t = win_chances.against(m, self.army, foe) if foe else None
            gold = self.road.worth_of(t) if t else 0
            self.known[land] = (gold, choose_attacks.dared(m, t), t.curve, (t.holder or 0) > 4) if gold else None
        return self.known[land]

    def fight(self, land: int, share: float) -> tuple[float, float, float] | None:
        """(gold it brings, chance to win, share of the army left after winning) with this *share* of the army still alive."""
        if not (known := self.against(land)):
            return None
        gold, odds, curve, nation = known
        odds, men = odds * share, self.men * share
        return (curve.gain(odds, men, gold, self.cost * share, self.road.m.dials.blood, nation), curve.chance(odds, nation, men),
                share * (1 - curve.toll(odds, men)))

    def onward(self, land: int, share: float, sure: float, months: int, been: frozenset[int]) -> tuple[float, Steps]:
        """The best way on from *land*: what it adds, and its steps. *sure* is how much a gold piece won there counts for now."""
        if months <= 0 or sure < 0.05:
            return 0.0, ()
        if land not in self.ways:
            self.ways[land] = self.go.near(self.team, land, self.more)
        ways = [(n, *f) for n in self.ways[land] if n not in been and (f := self.fight(n, share)) and f[0] > 0]
        best: tuple[float, Steps] = 0.0, ()
        for n, gain, win, left in sorted(ways, key=lambda w: -w[1])[:BRANCH]:
            after, steps = self.onward(n, left, sure * win * self.road.m.dials.patience, months - 1, been | {n})
            if sure * gain + after > best[0]:
                best = sure * gain + after, ((n, sure * gain), *steps)
        return best


class Road:
    """What the bands of one month share."""

    def __init__(self, m: Month, parties: list[choose_attacks.Party], worth_of: Callable[[win_chances.Target], float]):
        self.m, self.parties, self.worth_of = m, parties, worth_of
        self.foes: dict[int, win_chances.Foe | None] = {}
        self.bands: dict[frozenset[int], Band] = {}

    def foe(self, land: int) -> win_chances.Foe | None:
        if land not in self.foes:
            self.foes[land] = win_chances.Foe.of(self.m, land) if land in self.m.view.reports and win_chances.open_to_us(self.m, land) else None
        return self.foes[land]

    def band(self, who: frozenset[int]) -> Band:
        if who not in self.bands:
            self.bands[who] = Band(self, [self.parties[i] for i in sorted(who)])
        return self.bands[who]

    def further(self, p: choose_attacks.Play) -> choose_attacks.Play:
        """The same play with what may follow it."""
        d, band = self.m.dials, self.band(p.party)
        if not (fight := band.fight(p.land, 1.0)):
            return p
        _, win, left = fight
        start = left, win * d.patience / (p.months + 1), d.ahead - p.months - 1
        together = band.onward(p.land, *start, frozenset({p.land}))
        apart: tuple[float, Steps] = 0.0, ()
        if len(p.party) > 1 and all(self.parties[i].team for i in p.party):
            been = frozenset({p.land})
            for i in sorted(p.party, key=lambda i: -self.band(frozenset({i})).cost):
                more, steps = self.band(frozenset({i})).onward(p.land, *start, been)
                apart, been = (apart[0] + more, apart[1] + steps), been | {n for n, _ in steps}
        return replace(p, then=max(together, apart, key=lambda x: x[0])[1])


@choose_attacks.PLAN.version("ahead")
def ahead(m: Month, parties: list[choose_attacks.Party], worth_of: Callable[[win_chances.Target], float]) -> list[choose_attacks.Play]:
    """What `careful` allows, each with the lands that its armies could go on to take, and with fewer soldiers after every fight."""
    road = Road(m, parties, worth_of)
    return sorted((road.further(p) for p in choose_attacks.careful(m, parties, worth_of)), key=lambda p: (-p.total, p.land, sorted(p.party)))
