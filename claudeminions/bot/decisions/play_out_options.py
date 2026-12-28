"""Two ways to go on, played through on paper with the same luck, to see which brings more.

`look_ahead.py` adds up what each army hopes for by itself. That flatters whoever has more armies: each is given a road of its own, with nobody else on
it, and a fight that is lost costs nothing but itself. Here the months are played instead. All armies are on the map at once, no land is won
twice, the dead stay dead, and each month's recruits join whoever stands at home or need somebody to lead them. Armies in one place join, part,
or are cut in two, in every way that is compared alike. One with nothing to take walks to the strongest other.

Every land has its own luck: a number from 0 to 1, and an army wins there if its chance is higher. The luck is the same for all the ways to go on
that are compared, so they differ by what was decided and not by the dice. What we cannot know, who really stands there and how the battle goes,
is that one number.
"""
from __future__ import annotations

import random
from collections import deque
from dataclasses import dataclass, field
from functools import lru_cache
from math import sqrt
from statistics import mean, stdev

from . import choose_attacks
from .look_ahead import Road
from .month import Month

TRIES = 40                      # lucks with which the ways are held against each other. Then the best one has to prove itself with as many new ones
A_COIN = 1.0                    # gold. Less than this is the same sum added up in another order


@dataclass
class Host:
    """An army on paper."""
    land: int
    men: dict[int, float]       # party -> how many times its soldiers are here: half of them, what is left of them, or two months' recruits
    busy: int = 0               # months until the attack that the plan has for it
    aim: int = 0


def joined(hosts: list[Host]) -> Host:
    """All these as one army."""
    men: dict[int, float] = {}
    for h in hosts:
        for i, many in h.men.items():
            men[i] = men.get(i, 0) + many
    return Host(hosts[0].land, men)


def halves(h: Host) -> list[Host]:
    return [Host(h.land, {i: many / 2 for i, many in h.men.items()}) for _ in range(2)]


@lru_cache(1 << 16)
def fate(luck: float, land: int) -> float:
    return random.Random(f"{luck} {land}").random()


class Course:
    """How the months go on from one plan. *spare* is how many leaders without soldiers there are, and *captain* what another costs."""

    def __init__(self, m: Month, parties: list[choose_attacks.Party], plan: list[choose_attacks.Play], worth_of, spare: int, captain: int):
        self.m, self.plan, self.spare, self.captain = m, plan, spare, captain
        self.parties, self.months = parties, m.dials.ahead
        self.levy = next((i for i, p in enumerate(parties) if p.late), None)
        self.costs = [choose_attacks.price(m.view, p) for p in parties]
        self.road = Road(m, parties, worth_of)
        self.fights: dict = {}

    def strength(self, h: Host) -> tuple[frozenset[int], float, float]:
        """Who they are, what they cost when whole, and how many times that is here."""
        who = frozenset(h.men)
        whole = sum(self.costs[i] for i in who) or 1
        return who, whole, sum(many * self.costs[i] for i, many in h.men.items()) / whole

    def fight(self, h: Host, land: int) -> tuple[float, float, float, float] | None:
        """(gold the attack is worth, chance to win, share of them left after winning, and after losing), asked once for each tenth of an army."""
        who, _, share = self.strength(h)
        key = who, land, max(round(share, 1), 0.1)
        if key not in self.fights:
            band = self.road.band(who)
            if found := band.fight(land, key[2]):
                _, odds, curve, _ = band.against(land)
                found = found[0], found[1], found[2] / key[2], 1 - curve.wreck(odds * key[2])
            self.fights[key] = found
        return self.fights[key]

    def value(self, h: Host, land: int) -> float:
        """What the land itself is worth."""
        return self.road.band(frozenset(h.men)).against(land)[0]

    def play(self, luck: float) -> tuple[float, int]:
        """(gold, lands won) in these months with this luck. The gold is that of the lands won, the sooner the better, less the dead and
        new captains."""
        paper = Paper(self, luck)
        for month in range(self.months):
            if month and self.levy is not None:
                paper.recruit(month)
            paper.march(month)
        return paper.gold, paper.won


@dataclass
class Paper:
    """One playing-through."""
    course: Course
    luck: float
    gold: float = 0.0
    won: int = 0
    spare: int = 0
    ours: set[int] = field(default_factory=set)
    failed: dict[int, float] = field(default_factory=dict)          # land -> the best chance with which we have lost there
    hosts: list[Host] = field(default_factory=list)

    def __post_init__(self):
        """The plan's armies stand where they meet, and know what for. Who attacks at once starts from where they are, and is there again if they lose."""
        c = self.course
        self.spare, self.ours = c.spare, set(c.m.view.mine)
        hosts = {i: Host(p.land, {i: 1.0}) for i, p in enumerate(c.parties) if not p.late}
        for p in c.plan:
            for i in p.party & hosts.keys():
                hosts[i] = Host(p.meet if p.months else hosts[i].land, {i: 1.0}, p.months, p.land)
        self.hosts = list(hosts.values())

    def leaders(self, more: int, month: int) -> None:
        """So many more armies than before. Spare leaders go first, then captains are paid for."""
        self.spare -= more
        if self.spare < 0:
            self.gold += self.spare * self.course.captain * self.course.m.dials.patience ** month
            self.spare = 0

    def recruit(self, month: int) -> None:
        """This month's recruits: for the plan's attack in the first month, and at home after that."""
        c = self.course
        play = next((p for p in c.plan if c.levy in p.party), None) if month == 1 else None
        new = Host(play.meet, {c.levy: 1.0}, play.months - 1, play.land) if play else Host(c.m.view.home, {c.levy: 1.0})
        if there := next((h for h in self.hosts if h.land == new.land and h.aim == new.aim), None):
            there.men[c.levy] = there.men.get(c.levy, 0) + 1
        else:
            self.leaders(1, month)
            self.hosts.append(new)

    def march(self, month: int) -> None:
        """Who attacks what this month. The others walk towards something, or stay. In the first month only the plan attacks."""
        attacks, shut, places = [], set(), {}
        planned: dict[int, list[Host]] = {}
        for h in self.hosts:
            if h.aim and h.aim not in self.ours and h.aim not in self.failed:
                shut.add(h.aim)
                if h.busy <= 0:
                    planned.setdefault(h.aim, []).append(h)
                else:
                    h.busy -= 1
            else:
                h.aim = h.busy = 0
                places.setdefault(h.land, []).append(h)
        for land, band in planned.items():
            h = self.instead(band, [joined(band)])[0]
            h.land = band[0].land
            attacks.append((h, land))
        for land in sorted(places):
            attacks += self.go(places[land], shut, month)
        for h, land in attacks:
            self.attack(h, land, month)

    def instead(self, old: list[Host], new: list[Host]) -> list[Host]:
        self.hosts = [h for h in self.hosts if all(h is not x for x in old)] + new
        return new

    def go(self, band: list[Host], shut: set[int], month: int) -> list[tuple[Host, int]]:
        """Those in one place go their own ways, one way together, or in two halves, whichever is worth most. Gives the attacks."""
        band = sorted(band, key=lambda h: -self.alive(h))
        best = self.ways(band, shut, month)
        options = [self.ways([joined(band)], shut, month)] if len(band) > 1 else []
        if month:                                                               # this month's deal is what the plan is made of
            two = self.ways(halves(joined(band)), shut, month)
            options += [two] if all(w[1] for _, w in two) else []
        for some in options:
            if self.total(some, band, month) > self.total(best, band, month) + A_COIN:
                best = some
        self.leaders(len(best) - len(band), month)
        self.instead(band, [h for h, _ in best])
        attacks = []
        for h, (_, land, step) in best:
            shut.add(land)
            if land and step == land:
                attacks += [(h, land)] if month else []
            else:
                h.land = step or self.to_others(h)
        return attacks

    def total(self, ways: list, band: list[Host], month: int) -> float:
        """What they would gain, less the captains it takes to go so many ways."""
        more = max(len(ways) - len(band) - self.spare, 0)
        return sum(w[0] for _, w in ways) - more * self.course.captain * self.course.m.dials.patience ** month

    def ways(self, hosts: list[Host], shut: set[int], month: int) -> list[tuple[Host, tuple[float, int, int]]]:
        """A way for each, the first choosing first."""
        out, taken = [], set(shut)
        for h in hosts:
            out.append((h, self.way(h, taken, month)))
            taken.add(out[-1][1][1])
        return out

    def way(self, h: Host, shut: set[int], month: int) -> tuple[float, int, int]:
        """The land that is worth most to them, however far it is: (gold, land, the first step towards it). (0, 0, 0) if there is none."""
        c, d, best = self.course, self.course.m.dials, (0.0, 0, 0)
        early = c.m.f.turn + month <= d.early
        for n, far, first in self.walk(h.land, c.months - month):
            if n in self.ours or n in shut or not (f := c.fight(h, n)):
                continue
            if (f[1] >= d.sure or not early) and f[1] > self.failed.get(n, 0):
                best = max(best, (f[0] * d.patience ** far, n, first))
        return best

    def walk(self, start: int, left: int):
        """Every land within *left* months that is reached through our own: (land, months before the last step, the first step)."""
        seen, line = {start}, deque([(start, 0, 0)])
        while line:
            here, far, first = line.popleft()
            for n in self.course.m.view.near(here):
                if n not in seen:
                    seen.add(n)
                    yield n, far, first or n
                    if n in self.ours and far + 1 < left:
                        line.append((n, far + 1, first or n))

    def to_others(self, h: Host) -> int:
        """The first step towards the strongest other army, if it is stronger. Who is small joins up like that."""
        mine = self.alive(h)
        stronger = sorted((x for x in self.hosts if x.land != h.land and self.alive(x) > mine), key=lambda x: (-self.alive(x), x.land))
        for goal in (x.land for x in stronger):
            if step := next((first for n, _, first in self.walk(h.land, len(self.ours) + 1) if n == goal and first in self.ours), 0):
                return step
        return h.land

    def alive(self, h: Host) -> float:
        """What their soldiers cost."""
        return sum(many * self.course.costs[i] for i, many in h.men.items())

    def attack(self, h: Host, land: int, month: int) -> None:
        """The fight, by the luck of that land: what it brings or costs, and who is left."""
        c, d = self.course, self.course.m.dials
        if land in self.ours or not (f := c.fight(h, land)):
            return
        _, win, left, fled = f
        if fate(self.luck, land) < win:
            self.gold += c.value(h, land) * d.patience ** month
            self.won += 1
            self.ours.add(land)
            h.land = land
        else:
            self.failed[land], left = max(win, self.failed.get(land, 0)), fled
        _, whole, share = c.strength(h)
        self.gold -= share * (1 - left) * whole * d.blood * d.patience ** month
        h.men = {i: many * left for i, many in h.men.items()}
        h.aim = h.busy = 0


def better(m: Month, now: Course, others: list[Course]) -> tuple[int, float] | None:
    """Which of the *others* brings more than going on as *now*, and how much, or None if none surely does. The best of many looks better than
    it is, because luck helped to choose it. So it is chosen with some lucks, and what it brings is measured with others: more than two standard
    errors above nothing, or everything stays as it is."""
    dice = random.Random(m.seed * 1000 + m.f.turn)
    choose, prove = ([dice.random() for _ in range(TRIES)] for _ in range(2))

    def brings(c: Course, lucks: list[float]) -> list[float]:
        return [c.play(x)[0] for x in lucks]
    totals = [sum(brings(c, choose)) for c in others]
    if not totals or max(totals) <= sum(brings(now, choose)) + A_COIN * TRIES:
        return None
    best = totals.index(max(totals))
    more = [a - b for a, b in zip(brings(others[best], prove), brings(now, prove))]
    return (best, mean(more)) if mean(more) > A_COIN + 2 * stdev(more) / sqrt(len(more)) else None
