"""Plans that look further than the next fight.

A land is worth more when it opens the way to others, and an army is worth what it can still take after its dead are buried. So each `choose_attacks.Play`
gets a `then`: the lands that its armies could take from there in the months after, each with what it adds in gold. That counts only as far as
they are likely to have won until then, with the soldiers they would have left. Armies that met for a hard fight may part again afterwards.

In `ahead` only a joint attack keeps its men together, so the same soldiers look worth less later when they first take two lands than when
they first take one. `rejoin` lets armies that part now meet again for a third land, and lets the recruits of the coming months join whichever
army gains most by them, and lets an army leave a dead end.

Everybody has the same `ahead` months to fill, and a campaign that starts later is worth less: all of it is divided by the months until its
first fight, as `careful` does with a single one. Without that a bot waits for more recruits month after month, since an army that leaves
now is never joined by them in this reckoning. The plan is made anew each month: only its first step is ever carried out.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from dataclasses import replace
from functools import cached_property

from ..questions import fight_outcome, unit_strength
from . import assign_leaders, choose_attacks, hire_commanders, win_chances
from .march_range import MARCHING
from .month import Month

BRANCH = 4                  # how many ways on are followed from each land

Steps = tuple[tuple[int, float], ...]           # (land, gold it adds)


class Band:
    """Some parties on a campaign together, and how they would fare against each land."""

    def __init__(self, road: Road, who: frozenset[int], levies: int = 0):
        """*levies*: with the recruits of so many months."""
        self.road, self.who, self.levies, m = road, who, levies, road.m
        parties = [road.parties[i] for i in sorted(who - {road.levy})] + ([road.parties[road.levy]] * levies if levies else [])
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
                share * (1 - curve.toll(odds)))

    def onward(self, land: int, share: float, sure: float, months: int, been: frozenset[int], fed: bool = False) -> tuple[float, Steps]:
        """The best way on from *land*: what it adds, and its steps. *sure* is how much a gold piece won there counts for now. *fed*: a captain
        brings it the recruits of each month as soon as they can be there."""
        if months <= 0 or sure < 0.05:
            return 0.0, ()
        road, patience = self.road, self.road.m.dials.patience
        ways = []
        for n, late in self.within(land, been, months):
            band, part, soon = self, share, sure * patience ** late
            if fed and (levies := road.m.dials.ahead - months + late + 1 - road.from_home(n, been)) > self.levies:
                band = road.band(self.who, levies)
                part = self.grown(band, share)
            if (f := band.fight(n, part)) and f[0] > 0:
                ways.append((soon * f[0], n, late, soon, f[1], f[2], band))
        best: tuple[float, Steps] = 0.0, ()
        for gain, n, late, soon, win, left, band in sorted(ways, key=lambda w: -w[0])[:BRANCH]:
            after, steps = band.onward(n, left, soon * win * patience, months - late - 1, been | {n}, fed)
            if gain + after > best[0]:
                best = gain + after, ((n, gain), *steps)
        return best

    def within(self, land: int, been: frozenset[int], months: int) -> list[tuple[int, int]]:
        """The lands not ours that the army can enter from *land*, each with the months it marches through our own before: none, or one if
        the plan lets armies walk back."""
        mine, out = self.road.m.view.mine, {}
        for late in range(2 if self.road.back and months > 1 else 1):
            for start in [land] if not late else [n for n in self.near(land) if n in mine or n in been]:
                for n in self.near(start):
                    if n not in been and n not in mine:
                        out.setdefault(n, late)
        return list(out.items())

    def near(self, land: int) -> list[int]:
        if land not in self.ways:
            self.ways[land] = self.go.near(self.team, land, self.more)
        return self.ways[land]

    def grown(self, band: Band, share: float) -> float:
        """The share alive of *band*, which is this army with more recruits, if this *share* of it was alive without them."""
        return (share * self.cost + band.cost - self.cost) / (band.cost or 1)


class Road:
    """What the bands of one month share."""

    def __init__(self, m: Month, parties: list[choose_attacks.Party], worth_of: Callable[[win_chances.Target], float], back: bool = False):
        self.m, self.parties, self.worth_of, self.back = m, parties, worth_of, back
        self.foes: dict[int, win_chances.Foe | None] = {}
        self.bands: dict[tuple[frozenset[int], int], Band] = {}
        self.met: dict[tuple, dict[int, float]] = {}
        self.far: dict[tuple[int, frozenset[int]], int] = {}
        self.levy = next((i for i, p in enumerate(parties) if p.late), None)

    def foe(self, land: int) -> win_chances.Foe | None:
        if land not in self.foes:
            self.foes[land] = win_chances.Foe.of(self.m, land) if land in self.m.view.reports and win_chances.open_to_us(self.m, land) else None
        return self.foes[land]

    def band(self, who: frozenset[int], levies: int = 0) -> Band:
        levies = max(levies, int(self.levy in who))
        if (who, levies) not in self.bands:
            self.bands[who, levies] = Band(self, who, levies)
        return self.bands[who, levies]

    def from_home(self, land: int, been: frozenset[int]) -> int:
        """How many marches it is from the capital to *land*, through what is ours or will be by then."""
        if (land, been) not in self.far:
            v = self.m.view
            ours, seen, queue = v.mine | been, {v.home: 0}, [v.home]
            for p in queue:
                for n in v.near(p) if p in ours else ():
                    if n not in seen:
                        seen[n] = seen[p] + 1
                        queue.append(n)
            self.far[land, been] = seen.get(land, 99)
        return self.far[land, been]

    @cached_property
    def captain(self) -> bool:
        """Whether somebody in the capital has nobody to lead yet, or is being raised there, and can bring the recruits."""
        m, home = self.m, self.m.view.home
        return any(not m.f.army(c) for c in assign_leaders.heads(m, home)) or bool(hire_commanders.queued(m, home))

    def on(self, who: frozenset[int], land: int, share: float, sure: float, months: int, been: frozenset[int], help: bool) -> tuple[float, Steps]:
        """Band.onward, with the recruits of the coming months if *help* says so: a free captain brings them, or the army goes home for them."""
        band = self.band(who)
        if not help or self.levy is None:
            return band.onward(land, share, sure, months, been)
        if self.captain:
            return band.onward(land, share, sure, months, been, fed=True)
        back = self.from_home(land, been)
        more = self.band(who, min(self.m.dials.ahead - months + back, self.m.dials.ahead))
        return max(band.onward(land, share, sure, months, been),
                   more.onward(self.m.view.home, band.grown(more, share), sure * self.m.dials.patience ** back, months - back, been), key=lambda x: x[0])

    def onwards(self, p: choose_attacks.Play, help: bool = False) -> Steps:
        """What may follow this play."""
        d = self.m.dials
        if not (fight := self.band(p.party).fight(p.land, 1.0)):
            return ()
        _, win, left = fight
        start = left, win * d.patience / (p.months + 1), d.ahead - p.months - 1
        together = self.on(p.party, p.land, *start, frozenset({p.land}), help)
        apart: tuple[float, Steps] = 0.0, ()
        if len(p.party) > 1 and all(self.parties[i].team for i in p.party):
            been = frozenset({p.land})
            for i in sorted(p.party, key=lambda i: -self.band(frozenset({i})).cost):
                more, steps = self.on(frozenset({i}), p.land, *start, been, help and not apart[1])
                apart, been = (apart[0] + more, apart[1] + steps), been | {n for n, _ in steps}
        return max(together, apart, key=lambda x: x[0])[1]

    def again(self, a: choose_attacks.Play, b: choose_attacks.Play, help: bool) -> dict[int, float]:
        """What these two plays may lead to if their armies meet again: land -> gold it adds."""
        key = frozenset((p.land, p.party, p.months) for p in (a, b)), help
        if key not in self.met:
            self.met[key] = self.meeting(a, b, help)
        return self.met[key]

    def meeting(self, a: choose_attacks.Play, b: choose_attacks.Play, help: bool) -> dict[int, float]:
        """They go on together if both win. If one loses, the other goes on alone."""
        d, one, two, who = self.m.dials, self.band(a.party), self.band(b.party), a.party | b.party
        first, second, months = one.fight(a.land, 1.0), two.fight(b.land, 1.0), max(a.months, b.months)
        left = d.ahead - months - 1                             # months after the later of the two fights
        if not first or not second or left <= 0:
            return {}
        both, been = self.band(who), frozenset({a.land, b.land})
        share = (first[2] * one.cost + second[2] * two.cost) / ((one.cost + two.cost) or 1)
        sure = first[1] * second[1] * d.patience / (months + 1)
        near = {p.land: set(band.near(p.land)) for p, band in ((a, one), (b, two))}
        ways = []
        for n in sorted((near[a.land] & near[b.land]) - been):  # from two sides
            if (f := both.fight(n, share)) and f[0] > 0:
                more, steps = self.on(who, n, f[2], sure * f[1] * d.patience, left - 1, been | {n}, help)
                ways.append((sure * f[0] + more, ((n, sure * f[0]), *steps)))
        for here, there in ((a.land, b.land), (b.land, a.land)):
            if here in near[there]:                             # one walks over to the other first
                ways.append(self.on(who, here, share, sure * d.patience, left - 1, been, help))
        out = Counter(dict(max(ways, key=lambda x: x[0], default=(0.0, ()))[1]))
        for p, other in ((a, second), (b, first)):
            for n, gold in p.then:
                if n not in been:
                    out[n] += gold * (1 - other[1])
        return dict(out)


@choose_attacks.PLAN.version("ahead")
def ahead(m: Month, parties: list[choose_attacks.Party], worth_of: Callable[[win_chances.Target], float]) -> list[choose_attacks.Play]:
    """What `careful` allows, each with the lands that its armies could go on to take, and with fewer soldiers after every fight."""
    road = Road(m, parties, worth_of)
    return sorted((replace(p, then=road.onwards(p)) for p in choose_attacks.careful(m, parties, worth_of)), key=lambda p: (-p.total, p.land, sorted(p.party)))


@choose_attacks.PLAN.version("rejoin")
def rejoin(m: Month, parties: list[choose_attacks.Party], worth_of: Callable[[win_chances.Target], float]) -> list[choose_attacks.Play]:
    """Like `ahead`, but armies that attack two lands now may meet again for a later one, and the coming recruits may join one of them. An army
    with nothing next door may also walk back through our land for a month."""
    road = Road(m, parties, worth_of, back=True)
    return sorted((replace(p, then=road.onwards(p), helped=road.onwards(p, help=True), again=road.again, late=road.levy in p.party)
                   for p in choose_attacks.careful(m, parties, worth_of)), key=lambda p: (-p.total, p.land, sorted(p.party)))
