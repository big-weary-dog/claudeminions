"""Plans that look further than the next fight.

A land is worth more when it opens the way to others, and an army is worth what it can still take after its dead are buried. So each `choose_attacks.Play`
gets a `then`: the lands that its armies could take from there in the months after, each with what it adds in gold. That counts only as far as
they are likely to have won until then, with the soldiers they would have left. Armies that met for a hard fight may part again afterwards, and
those that attacked two lands may meet again, or be met by whoever took no part, and the recruits with them (`Road.after`). `choose_attacks.war`
then holds or sends those who are to join, so that they are there.

Everybody has the same `ahead` months to fill, and a campaign that starts later is worth less: all of it is divided by the months until its
first fight, as `careful` does with a single one. Without that a bot waits for more recruits month after month. The plan is made anew each
month: only its first step is ever carried out.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from dataclasses import replace
from itertools import combinations

from ..questions import fight_outcome, unit_strength
from . import choose_attacks, god_life, win_chances
from .march_range import Range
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
        self.go, self.team, self.more, self.ways = Range(m), team, more, {}
        self.known: dict[int, tuple | None] = {}

    def against(self, land: int) -> tuple | None:
        """(gold it is worth, odds, curve, whether it is a nation's), or None if we must not or cannot go there."""
        if land not in self.known:
            foe, m = self.road.foe(land), self.road.m
            t = win_chances.against(m, self.army, foe) if foe else None
            gold = self.road.worth_of(t) if t else 0
            self.known[land] = (gold, choose_attacks.dared(m, t), t.curve, (t.holder or 0) > 4) if gold else None
        return self.known[land]

    def fight(self, land: int, share: float, months: int) -> tuple[float, float, float] | None:
        """(gold it brings, chance to win, share of the army left after winning) with this *share* of the army still alive, *months* before the plan ends."""
        if not (known := self.against(land)):
            return None
        gold, odds, curve, nation = known
        odds, men, m = odds * share, self.men * share, self.road.m
        win = curve.chance(odds, nation, men)
        gain = curve.gain(odds, men, gold, self.cost * share, m.dials.mourned(months), nation) - god_life.mourning(m, self.team, land, win, self.more)
        return gain, win, share * (1 - curve.toll(odds))

    def near(self, land: int) -> list[int]:
        """Where they could attack from there."""
        if land not in self.ways:
            self.ways[land] = self.go.near(self.team, land, self.more)
        return self.ways[land]

    def onward(self, land: int, share: float, sure: float, months: int, been: frozenset[int]) -> tuple[float, Steps]:
        """The best way on from *land*: what it adds, and its steps. *sure* is how much a gold piece won there counts for now."""
        if months <= 0 or sure < 0.05:
            return 0.0, ()
        ways = [(n, *f) for n in self.near(land) if n not in been and (f := self.fight(n, share, months - 1)) and f[0] > 0]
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
        self.ways: dict[tuple, tuple[float, Steps]] = {}
        self.idle: dict[frozenset[int], list[tuple[int, frozenset[int]]]] = {}
        self.go = Range(m)

    def foe(self, land: int) -> win_chances.Foe | None:
        if land not in self.foes:
            self.foes[land] = win_chances.Foe.of(self.m, land) if land in self.m.view.reports and win_chances.open_to_us(self.m, land) else None
        return self.foes[land]

    def band(self, who: frozenset[int]) -> Band:
        if who not in self.bands:
            self.bands[who] = Band(self, [self.parties[i] for i in sorted(who)])
        return self.bands[who]

    def start(self, p: choose_attacks.Play) -> tuple[float, float, int]:
        """What is left of its armies once they won there, how much a gold piece won after that counts for now, and the months that remain."""
        d, (_, win, left) = self.m.dials, self.band(p.party).fight(p.land, 1.0, self.m.dials.ahead - p.months - 1) or (0, 0, 0)
        return left, win * d.patience / (p.months + 1), d.ahead - p.months - 1

    def alone(self, p: choose_attacks.Play, taken: frozenset[int]) -> tuple[float, Steps]:
        """The best way on for the armies of this play, if it leaves these lands to others."""
        if (key := (p.land, p.party, p.months, taken)) not in self.ways:
            start = self.start(p)
            together, apart, been = self.band(p.party).onward(p.land, *start, taken), (0.0, ()), taken
            if len(p.party) > 1 and all(self.parties[i].team for i in p.party):
                for i in sorted(p.party, key=lambda i: -self.band(frozenset({i})).cost):
                    more, steps = self.band(frozenset({i})).onward(p.land, *start, been)
                    apart, been = (apart[0] + more, apart[1] + steps), been | {n for n, _ in steps}
            self.ways[key] = max(together, apart, key=lambda x: x[0])
        return self.ways[key]

    def each(self, chosen: tuple[choose_attacks.Play, ...], taken: frozenset[int]) -> list[float]:
        """What every play adds later if all go their own ways. Who has most to come chooses first."""
        gold = {}
        for p in sorted(chosen, key=lambda p: p.worth - p.total):
            gold[p.land], steps = self.alone(p, taken)
            taken |= {n for n, _ in steps}
        return [gold[p.land] for p in chosen]

    def joined(self, p: choose_attacks.Play, others: frozenset[int], place: int, sure: float, alive: float, taken: frozenset[int]) -> tuple[float, Steps]:
        """What the armies of *p* add if, after winning, they attack together with *others* who are at *place* by then: one land that both can reach,
        each from where it stands, as `choose_attacks.crossing` lets them. *sure* is how likely the others are there, *alive* their share left."""
        if (key := (p.land, p.party, others, place, sure, alive, taken)) not in self.ways:
            band, mine, theirs, (left, counts, months) = self.band(p.party | others), self.band(p.party), self.band(others), self.start(p)
            share, counts = (left * mine.cost + alive * theirs.cost) / max(1, band.cost), counts * sure
            lands = set(mine.near(p.land)) & set(theirs.near(place)) - taken if months > 0 else ()
            fights = [(n, *f) for n in sorted(lands) if (f := band.fight(n, share, months - 1)) and f[0] > 0]
            self.ways[key] = 0.0, ()
            for n, gain, win, rest in fights:
                more, steps = band.onward(n, rest, counts * win * self.m.dials.patience, months - 1, taken | {n})
                self.ways[key] = max(self.ways[key], (counts * gain + more, ((n, counts * gain), *steps)), key=lambda x: x[0])
        return self.ways[key]

    def reunited(self, p: choose_attacks.Play, q: choose_attacks.Play, taken: frozenset[int]) -> tuple[float, Steps]:
        """What two armies add that attack two lands now and then one land from both. If one is beaten, the other goes on by itself."""
        ways = [(1.0, self.joined(p, q.party, q.land, q.win, self.start(q)[0], taken)), (1 - q.win, self.alone(p, taken)), (1 - p.win, self.alone(q, taken))]
        return sum(share * gold for share, (gold, _) in ways), tuple((n, share * gold) for share, (_, steps) in ways for n, gold in steps)

    def staying(self, chosen: tuple[choose_attacks.Play, ...]) -> list[tuple[int, frozenset[int]]]:
        """(place, parties): who has nothing to do in these plays and can be in one place next month, recruits only where somebody leads them."""
        busy = frozenset(i for p in chosen for i in p.party)
        if busy not in self.idle:
            free, out = [i for i in range(len(self.parties)) if i not in busy], set()
            for place in {self.parties[i].land for i in free}:
                led = [i for i in free if not (p := self.parties[i]).late and self.go.paths(place, p.team, p.recruits).get(p.land, (0 if p.land == place else 99,))[0] <= 1]
                if led:
                    late = [i for i in free if self.parties[i].late and self.parties[i].land == place]
                    out |= {(place, frozenset(led + late)), (place, frozenset(led + [i for i in late if not self.parties[i].to_come]))}
            self.idle[busy] = sorted(out, key=lambda x: (x[0], sorted(x[1])))
        return self.idle[busy]

    def after(self, chosen: tuple[choose_attacks.Play, ...]) -> choose_attacks.Later:
        """What may follow all these plays: each goes its own way, or it meets another army or those who stayed behind, if that is worth more.
        Without that, waiting for everybody looked better than an attack now, since only those who set out as one were thought to go on as one."""
        lands, ours = frozenset(p.land for p in chosen), tuple(p for p in chosen if p.after)       # `follow_up_attack.py` adds plays of its own
        now, best = [p for p in ours if not p.months], choose_attacks.Later(sum(self.each(ours, lands)))

        def with_others(way: tuple[float, Steps], *who: choose_attacks.Play) -> float:
            return way[0] + sum(self.each(tuple(p for p in ours if p not in who), lands | {n for n, _ in way[1]}))
        for p, q in combinations(now, 2):
            best = max(best, choose_attacks.Later(with_others(self.reunited(p, q, lands), p, q)), key=lambda x: x.gold)
        for p in now:
            for place, group in self.staying(chosen):
                if (way := self.joined(p, group, place, 1.0, 1.0, lands))[1]:
                    best = max(best, choose_attacks.Later(with_others(way, p), way[1][0][0], place, group), key=lambda x: x.gold)
        return best

    def further(self, p: choose_attacks.Play) -> choose_attacks.Play:
        """The same play with what may follow it."""
        return replace(p, then=self.alone(p, frozenset({p.land}))[1], after=self.after)


@choose_attacks.PLAN.version("ahead")
def ahead(m: Month, parties: list[choose_attacks.Party], worth_of: Callable[[win_chances.Target], float]) -> list[choose_attacks.Play]:
    """What `careful` allows, each with the lands that its armies could go on to take, and with fewer soldiers after every fight."""
    road = Road(m, parties, worth_of)
    return sorted((road.further(p) for p in choose_attacks.careful(m, parties, worth_of, m.dials.ahead)), key=lambda p: (-p.total, p.land, sorted(p.party)))
