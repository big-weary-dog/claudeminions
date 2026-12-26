"""Ways to decide which soldiers go where, for the campaign on paper (`paper.py`).

`Rules()` does what the real bot does (bots.py, campaign.py). Every other idea is the same rules with a few knobs turned, so that a difference
between two arms has one cause. `Ahead` tries the best few plans out on paper, on maps that fit what we know, before it picks one.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, replace
from itertools import combinations
from statistics import mean

from .paper import FULL, MONTHS, Party, State, Year, close, month

UNSEEN, GLANCE = 1.2, 0.35      # as in steward.py and dials.py
UNKNOWN = 34                    # soldiers of an average nation to match a garrison that nobody has seen, care included
FORT, MAGE, LOCAL = 1400, 180, 50          # a fort with its temple and laboratory


@dataclass(frozen=True)
class Rules:
    # judging a fight
    curve: tuple = (0.8, 2.3, 0.2)      # campaign.EVEN, STEEP and FEW as they were. scripts/paper.py --fit finds the right ones for each arm
    caution: float = 1.0                # above 1: only better odds will do
    blood: float = 2.0                  # what a gold piece of soldiers is worth
    exact: bool = False                 # garrisons are known exactly
    knows: int = 0                      # a perfect model of fights: 1 knows who beats whom, 2 also what orders and leaders do. Luck stays
    careful: float = GLANCE             # distrust of a single report
    # what a land is worth
    land: float = 400
    months: float = 8
    opens: float = 0.0                  # gold for each weak land that is next door to it and not yet next to us
    easy: float = 0.0                   # more for lands that a normal party takes at once: 1 doubles them
    hurry: float = 1.0                  # worth is divided by (months + 1) to this power
    # who goes together
    gather: int = 4                     # months of marching to meet up
    groups: str = "near"                # "near": the nearest few, or one alone. "all": any up to `most`. "alone". "one": everybody
    most: int = 4
    regroup: bool = False               # leaders in one place share their soldiers out anew each month
    enough: float = 9.0                 # with regroup, soldiers beyond these odds stay for the next fight
    width: int = 40                     # half-made plans kept
    onward: float = 1.2                 # odds for which leftover armies walk on
    # where soldiers come from
    fetch: int = 9                      # how far from home a leader still goes back for recruits
    captains: int = 2                   # commanders wanted in the first half-year
    captain_for: float = 8              # soldiers without a leader that are worth another
    again: int = 1                      # months between two of them
    locals: int = 2                     # conquered lands that raise soldiers
    lot: float = 8                      # and at least how many at once
    iron: float = 40                    # and resources that such a land needs
    keep: float = 150                   # gold that has to be left for that
    mages: float = 0.5
    forts: int = 9                      # how many may be built in the year, the capital aside
    fort_month: int = 7                 # saved for from this month
    fort_lands: int = 6                 # or from this many lands

    # judging

    def need(self, s: State, land: int) -> float:
        """How many of our soldiers would make it even, as far as we know."""
        return self._count(s, land) * (s.surprise(land, self.knows > 1) if self.knows and (self.exact or land in s.looks) else 1)

    def _count(self, s: State, land: int) -> float:
        if self.exact:
            return s.true_need(land)
        if not (seen := s.looks.get(land)):
            return max(UNKNOWN * s.world.skill, s.guard.get(land, 0))
        guess = s.true_need(land) * math.exp(s.world.hidden[land] + sum(seen) / len(seen)) * UNSEEN
        return max(guess * (1 if land in s.guard else 1 + self.careful / len(seen)), s.guard.get(land, 0))

    def chance(self, odds: float, men: float) -> float:
        even, steep, few = self.curve
        return 1 / (1 + (even / (max(odds, 1e-6) / self.caution * (max(men, 1) / 30) ** few)) ** steep)

    def gain(self, odds: float, men: float, land: float, price: float) -> float:
        p = self.chance(odds, men)
        return p * land - (p * min(0.25, 0.2 / max(odds, 0.01)) + (1 - p) * 0.62) * (men * price + 75) * self.blood

    def worth(self, s: State, land: int) -> float:
        w = s.world
        gold = self.land + self.months * w.gold[land] + (1.5 * w.iron[land] if land in w.links[w.home] else 0)
        if self.opens:
            fresh = [n for n in s.near(land) if n not in s.mine and n not in s.held and n not in s.looks]
            gold += self.opens * len(fresh)
        if self.easy:
            gold *= 1 + self.easy * min(1, 20 / max(self.need(s, land), 1))
        return gold

    # soldiers and leaders

    def muster(self, s: State) -> None:
        """Whoever waits joins a leader who stands there. With *regroup*, leaders in one place then share anew."""
        for land in list(s.waiting):
            for p in sorted((p for p in s.parties if p.land == land), key=lambda p: -p.men):
                take = min(s.waiting[land], FULL - p.men)
                p.men += take
                s.waiting[land] -= take
            if s.waiting[land] < 0.5:
                del s.waiting[land]
        if self.regroup:
            for land in {p.land for p in s.parties}:
                self._share(s, land, sorted((p for p in s.parties if p.land == land), key=lambda p: -p.men))

    def _share(self, s: State, land: int, team: list[Party]) -> None:
        """Split the soldiers in one place over the fights next door that are worth most together."""
        men, prey = sum(p.men for p in team), sorted(((self.need(s, n), n) for n in s.prey(land)))[:5]
        if len(team) < 2 or men < 8 or not prey:
            return
        best, pick = 0.0, None
        for k in range(1, min(len(team), len(prey), 4) + 1):
            for some in combinations(prey, k):
                whole = sum(x for x, _ in some)
                odds = min(men / whole, self.enough)
                if max(x for x, _ in some) * odds > FULL * (len(team) - k + 1):
                    continue
                gain = sum(self.gain(odds, x * odds, self.worth(s, n), s.world.price) for x, n in some)
                if gain > best:
                    best, pick = gain, [x * odds for x, _ in some]
        if not pick:
            return
        rest = men - sum(pick)
        for p in team:
            p.men = 0
        for part, p in zip(sorted(pick, reverse=True), team):
            p.men = min(part, FULL)
        for p in team[len(pick):] + team[:len(pick)]:                       # whatever is left over
            rest_now = min(FULL - p.men, men - sum(q.men for q in team))
            p.men += max(0, rest_now)
        del rest

    def spend(self, s: State) -> dict[int, float]:
        """Hire leaders and soldiers. The soldiers stand ready next month."""
        w, home, levy = s.world, s.world.home, {}
        dice, saving = random.Random(w.seed * 31 + s.month), 0
        if len(s.forts) <= self.forts and (s.month >= self.fort_month or len(s.mine) >= self.fort_lands) and s.month - s.fort_last >= 4:
            if s.gold >= FORT:
                s.gold -= FORT
                s.fort_last = s.month
                s.forts.append(s.month + 4)
            else:
                saving = FORT
        ready = sum(m <= s.month for m in s.forts)
        for slot in range(ready):
            idle, here = s.waiting.get(home, 0), sum(FULL - p.men for p in s.parties if p.land == home)
            early = s.month < 6 and len(s.parties) < self.captains
            if s.captain_last < s.month - (self.again if idle < 16 else 0) and (idle + self.recruits(s) / 2 >= self.captain_for and here < idle + 8 or early):
                if s.gold >= w.facts.captain:
                    s.gold -= w.facts.captain
                    s.captain_last = s.month
                    s.parties.append(Party(0, home, True))
            elif dice.random() < self.mages and s.gold >= MAGE and not saving and s.month > 1:
                s.gold -= MAGE
        purse = min(s.gold, max(s.gold - saving, 0.4 * s.income)) if saving else s.gold
        levy[home] = min(s.forge() * (1 + w.facts.second * (ready - 1)), purse / w.price)
        s.gold -= levy[home] * w.price
        s.raised = min(levy[home], s.forge()), max(0, levy[home] - s.forge()), 0
        heads, cost, good = w.facts.levy
        cost /= heads                                                       # of one of them, who is worth *good* soldiers from home
        good *= cost / w.price
        for n in sorted((n for n in s.mine if n != home and w.iron[n] >= self.iron), key=lambda n: -w.iron[n])[:self.locals]:
            men = min(heads * w.iron[n] / w.facts.iron[0], (s.gold - saving - self.keep / 2) / cost)
            if s.gold < self.keep + saving or men + s.waiting.get(n, 0) / good < self.lot:
                continue
            if not any(p.land == n for p in s.parties):
                s.gold -= LOCAL
                s.parties.append(Party(0, n, True))
            levy[n] = men * good
            s.gold -= men * cost
            s.raised = *s.raised[:2], s.raised[2] + men * good
        object.__setattr__(self, "levy", levy)
        return levy

    def recruits(self, s: State) -> float:
        return s.forge()

    # orders

    def plays(self, s: State) -> list[tuple]:
        """Everything worth doing, best first: (worth, land, meet, parties, months, odds, fetch)."""
        w, home, out = s.world, s.world.home, {}
        parties = [p for p in s.parties if not p.done]
        late, k = self.levy.get(home, 0) + s.waiting.get(home, 0), len(parties)
        needs, lands = {}, {}
        meets = {n for n in s.mine if s.prey(n)} & (s.mine if self.gather else {p.land for p in parties})
        for meet in meets:
            way = s.paths(meet)
            far = [math.ceil(way[p.land][0] / w.facts.steps) if p.land in way else 99 for p in parties]
            order = sorted((i for i in range(k) if far[i] <= self.gather and parties[i].men >= 1), key=lambda i: (far[i], -parties[i].men))
            if not order:
                continue
            for group in self._groups(order):
                fetchers = [i for i in group if self._from_home(s, parties[i].land) <= self.fetch]
                for take in ((0, 1) if late >= 1 and meet == home or late >= 4 and any(parties[i].land == home for i in fetchers) else (0,)):
                    men = sum(parties[i].men for i in group) + take * late
                    months = max([far[i] for i in group] + ([way[home][0] / w.facts.steps + 1] if take and home in way else [99] if take else []))
                    if months > 98:
                        continue
                    for n in s.prey(meet):
                        if n not in needs:
                            needs[n], lands[n] = self.need(s, n), self.worth(s, n)
                        odds = men / needs[n]
                        worth = self.gain(odds, men, lands[n], w.price) / (math.ceil(months) + 1) ** self.hurry
                        key = n, frozenset(group) | ({-1} if take else frozenset())
                        if worth > 0 and (key not in out or worth > out[key][0]):
                            out[key] = worth, n, meet, key[1], math.ceil(months), odds
        return sorted(out.values(), key=lambda p: (-p[0], p[1], sorted(p[3])))

    def _groups(self, near: list[int]) -> set[tuple]:
        if self.groups == "one":
            return {tuple(near)}
        alone = {(i,) for i in near}
        if self.groups == "alone":
            return alone
        some = {tuple(near[:n]) for n in range(1, len(near) + 1)} | alone
        if self.groups == "all":
            some |= {c for n in range(2, self.most + 1) for c in combinations(near[:7], n)}
        return some

    def _from_home(self, s: State, land: int) -> int:
        if getattr(self, "_way", (None,))[0] != (id(s), s.month):
            object.__setattr__(self, "_way", ((id(s), s.month), s.paths(s.world.home)))
        return self._way[1].get(land, (99,))[0]

    def plans(self, s: State) -> list[tuple]:
        """Whole plans for the month, best first: (worth, plays, busy parties, lands)."""
        plans = [(0.0, (), frozenset(), frozenset())]
        for p in self.plays(s)[:400]:
            plans += [(worth + p[0], chosen + (p,), busy | p[3], taken | {p[1]}) for worth, chosen, busy, taken in plans if not busy & p[3] and p[1] not in taken]
            if len(plans) > self.width:
                kept: dict = {}
                for plan in sorted(plans, key=lambda x: -x[0]):
                    kept.setdefault((plan[2], plan[3]), plan)
                plans = list(kept.values())[:self.width]
        return sorted(plans, key=lambda x: -x[0])

    def orders(self, s: State) -> None:
        self.carry_out(s, self.plans(s)[0][1])

    def carry_out(self, s: State, chosen: tuple) -> None:
        parties, home = [p for p in s.parties if not p.done], s.world.home
        taken = set()
        for worth, land, meet, group, months, odds in chosen:
            team = [parties[i] for i in group if i >= 0]
            taken.add(land)
            if not months:
                s.claims.append((land, team, odds))
            for p in team:
                p.done = True
                if months and not (-1 in group and p.land == home):         # home waits for the recruits
                    self._walk(s, p, meet)
        self._rest(s, [p for p in parties if not p.done], taken)

    def _walk(self, s: State, p: Party, goal: int) -> None:
        way = s.paths(goal)
        for _ in range(s.world.facts.steps):
            if p.land in way:
                p.land = way[p.land][1]
        p.done = True

    def _rest(self, s: State, idle: list[Party], taken: set[int]) -> None:
        """Armies without a plan walk to the nearest place they can take, or to a stronger one. Leaders without soldiers go and get some."""
        for p in idle:
            way = s.paths(p.land)
            if p.men < 4:
                pools = [n for n in way if s.waiting.get(n, 0) + self.levy.get(n, 0) >= 4 and way[n][0] <= max(self.fetch, 1)] or [s.world.home]
                goal = min(pools, key=lambda n: way.get(n, (99,))[0])
            else:
                fit = [n for n in way if any(m not in taken and p.men / self.need(s, m) >= self.onward for m in s.prey(n))]
                others = [q.land for q in s.parties if q is not p and q.men > p.men and q.land in way]
                goal = min(fit, key=lambda n: way[n][0]) if fit else min(others, key=lambda n: way[n][0]) if others else 0
                if not goal and not s.prey(p.land):
                    front = [n for n in way if s.prey(n)]
                    goal = min(front, key=lambda n: way[n][0]) if front else 0
            if goal and goal != p.land and goal in way:
                self._walk(s, p, goal)


@dataclass(frozen=True)
class Older(Rules):
    """Before plays: whoever stands next to a land it can take at `nerve` takes the one worth most. The rest walk on."""
    nerve: float = 1.2
    first: int = 2              # nobody marches before this month

    def orders(self, s: State) -> None:
        if s.month < self.first:
            return
        taken, parties = set(), sorted((p for p in s.parties if not p.done), key=lambda p: -p.men)
        for land in {p.land for p in parties}:
            team = [p for p in parties if p.land == land and p.men >= 4]
            while team:
                for n in range(1, len(team) + 1):                           # no more than it takes
                    men = sum(p.men for p in team[:n])
                    fit = [m for m in s.prey(land) if m not in taken and men / self.need(s, m) >= self.nerve]
                    if fit:
                        m = max(fit, key=lambda m: self.worth(s, m))
                        break
                else:
                    break
                taken.add(m)
                s.claims.append((m, team[:n], men / self.need(s, m)))
                for p in team[:n]:
                    p.done = True
                team = team[n:]
        self._rest(s, [p for p in parties if not p.done], taken)


@dataclass(frozen=True)
class Ahead(Rules):
    """Plays the best few plans on paper before choosing. Garrisons are drawn afresh from what we know, so it learns no secrets."""
    tries: int = 6              # plans looked at
    dreams: int = 6             # maps drawn for each
    depth: int = 3              # months ahead
    men_worth: float = 1.0      # gold of an army at the end, for each gold piece it cost
    count: bool = False         # judge by the number of lands at the end instead of what everything is worth

    def orders(self, s: State) -> None:
        plans, seen = [], set()
        for x in self.plans(s):
            key = frozenset((p[1], p[2], p[3]) for p in x[1])
            if key not in seen:
                seen.add(key)
                plans.append(x[1])
        plans = plans[:1] + sorted(plans[1:20], key=lambda c: -sum(not p[4] for p in c))[:self.tries - 2] + [()]
        plans = list(dict.fromkeys(plans))
        if len(plans) > 1:
            worlds = [dream(s, i) for i in range(self.dreams)]
            plans.sort(key=lambda c: -mean(self._try(s, w, c) for w in worlds))
        self.carry_out(s, plans[0])

    def _try(self, s: State, world, chosen: tuple) -> float:
        t, plain, year = s.copy(), Rules(**{k: getattr(self, k) for k in Rules.__dataclass_fields__}), Year()
        t.world = world
        self.carry_out(t, chosen)
        close(t, self.levy)
        for _ in range(min(self.depth - 1, MONTHS + 1 - t.month)):
            month(t, plain, year)
        w, price = t.world, t.world.price
        if self.count:
            return len(t.mine) + 1e-3 * t.men
        return sum(self.worth(t, n) for n in t.mine if n != w.home) + self.men_worth * price * (t.men + 0.5 * sum(t.waiting.values())) + t.gold


def dream(s: State, number: int):
    """The same map with garrisons that would look to us just as these do."""
    w, f, dice = s.world, s.world.facts, random.Random(s.world.seed * 131 + s.month * 17 + number)
    middle = f.need[0] + f.need[1] * math.log(f.units[0])
    wide = math.hypot(f.need[1] * f.units[1], f.need[2])
    need, hidden = {}, {}
    skill = math.log(w.skill)
    for n in w.links:
        seen = s.looks.get(n)
        dent = s.dents.get(n, 1.0)
        if seen:
            sight = math.log(w.need[n]) + w.hidden[n] + mean(seen) - f.short
            doubt = f.hidden ** 2 + f.blur ** 2 / len(seen)
            trust = wide ** 2 / (wide ** 2 + doubt)
            x = dice.gauss(middle + skill + trust * (sight - middle - skill), math.sqrt(trust * doubt))
            need[n], hidden[n] = math.exp(x), math.log(w.need[n]) + w.hidden[n] - x
        else:
            need[n], hidden[n] = math.exp(dice.gauss(middle + skill, wide)), dice.gauss(0, f.hidden)
        if n in s.guard:
            need[n] = max(need[n], s.guard[n] / 1.5 / dent)
    luck = {n: [dice.random() for _ in x] for n, x in w.luck.items()}
    matchup, orders = {n: dice.gauss(0, f.matchup) for n in w.links}, {n: [dice.gauss(0, f.orders) for _ in x] for n, x in w.orders.items()}
    return replace(w, need=need, hidden=hidden, luck=luck, matchup=matchup, orders=orders, seed=w.seed * 131 + number, _near=w._near)
