"""Who goes where, for the campaign on paper (`paper_campaign.py`).

`Rules()` does what the real bot does, with the bot's own parts: its dials, its win curve, what it thinks an attack is worth and how it puts
plays together (bot_settings.py, battle_forecast.py, decisions/choose_attacks.py). Every other idea is the same rules with a few knobs turned, so that a difference between
two arms has one cause. What the knobs taught us is in docs/bot/paper-campaign.md.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field, fields, replace

from ..battles.battle_forecast import CURVE, Curve
from ..bot.bot_settings import OWN, Dials
from ..bot.decisions import choose_attacks
from ..bot.questions.fight_outcome import UNSEEN
from .paper_campaign import FULL, Party, State

UNKNOWN = 34                    # soldiers of an average nation to match a garrison that nobody has seen, care included
FORT, MAGE, LOCAL = 2200, 180, 50          # a fort with its temple and laboratory
COMMANDER = 75                  # what a leader is worth when an attack is weighed
RECRUITS = -1                   # stands for next month's recruits among the numbers of the parties


@dataclass
class Rules:
    dials: Dials = Dials()
    curve: Curve = CURVE                # scripts/paper_campaign.py --fit finds the right one for each arm
    exact: bool = False                 # garrisons are known exactly
    knows: int = 0                      # a perfect model of fights: 1 knows who beats whom, 2 also what orders and leaders do. Luck stays
    opens: float = 0.0                  # gold for each weak land that is next door to it and not yet next to us
    hurry: float = 1.0                  # worth is divided by (months + 1) to this power
    groups: str = "near"                # "near": the nearest few, or one alone. "alone". "one": everybody
    onward: float = 1.2                 # odds for which leftover armies walk on
    fetch: int = 9                      # how far from home a leader still goes back for recruits
    mages: float = 0.5
    forts: int = 9                      # how many may be built in the year, the capital aside
    locals_lands: int = 2               # conquered lands that raise troops each month
    locals_spare: int = 150             # gold that has to be left for that
    locals_iron: int = 40               # and resources that such a land needs
    levy: dict[int, float] = field(default_factory=dict, init=False)        # this month's recruits, by land

    @classmethod
    def turned(cls, knobs: dict) -> "Rules":
        """The bot's rules with these knobs turned, whether they are dials of the bot or belong to paper."""
        if wrong := knobs.keys() - OWN - {f.name for f in fields(cls)}:
            raise ValueError(f"no such knob: {', '.join(sorted(wrong))}")
        return cls(replace(Dials(), **{k: v for k, v in knobs.items() if k in OWN}), **{k: v for k, v in knobs.items() if k not in OWN})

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
        return max(guess * (1 if land in s.guard else 1 + self.dials.glance / len(seen)), s.guard.get(land, 0))

    def worth(self, s: State, land: int) -> float:
        w, d = s.world, self.dials
        gold = d.land + d.months * w.gold[land] + (d.ring * w.iron[land] if land in w.links[w.home] else 0)
        return gold + self.opens * sum(n not in s.mine and n not in s.held and n not in s.looks for n in s.near(land))

    # soldiers and leaders

    def muster(self, s: State) -> None:
        """Whoever waits joins a leader who stands there."""
        for land in list(s.waiting):
            for p in sorted((p for p in s.parties if p.land == land), key=lambda p: -p.men):
                take = min(s.waiting[land], FULL - p.men)
                p.men += take
                s.waiting[land] -= take
            if s.waiting[land] < 0.5:
                del s.waiting[land]

    def spend(self, s: State) -> dict[int, float]:
        """Hire leaders and soldiers. The soldiers stand ready next month."""
        dice, saving = random.Random(s.world.seed * 31 + s.month), self._fort(s)
        ready = sum(m <= s.month for m in s.forts)
        for _ in range(ready):
            if self._short_of_leaders(s):
                if s.gold >= s.world.facts.captain:
                    s.gold -= s.world.facts.captain
                    s.captain_last = s.month
                    s.parties.append(Party(0, s.world.home, True))
            elif dice.random() < self.mages and s.gold >= MAGE and not saving and s.month > 1:
                s.gold -= MAGE
        self.levy = {}
        self._capital(s, ready, saving)
        self._locals(s, saving)
        return self.levy

    def _fort(self, s: State) -> float:
        """Order a fort if it is time. Otherwise, how much gold to keep for it."""
        d = self.dials
        if len(s.forts) > self.forts or s.month < d.fort_month and len(s.mine) < d.fort_lands or s.month - s.fort_last < d.fort_pace:
            return 0
        if s.gold < FORT:
            return FORT
        s.gold -= FORT
        s.fort_last = s.month
        s.forts.append(s.month + 4)
        return 0

    def _short_of_leaders(self, s: State) -> bool:
        home, d = s.world.home, self.dials
        idle, room = s.waiting.get(home, 0), sum(FULL - p.men for p in s.parties if p.land == home)
        early = s.month < 6 and len(s.parties) < d.captains
        return s.captain_last < s.month - (idle < 16) and (idle + s.forge() / 2 >= d.captain_for and room < idle + 8 or early)

    def _capital(self, s: State, ready: int, saving: float) -> None:
        price, forge = s.world.price, s.forge()
        purse = min(s.gold, max(s.gold - saving, 0.4 * s.income)) if saving else s.gold
        men = min(forge * (1 + s.world.facts.second * (ready - 1)), purse / price)
        s.gold -= men * price
        s.raised = min(men, forge), max(0, men - forge), 0
        self.levy[s.world.home] = men

    def _locals(self, s: State, saving: float) -> None:
        """Soldiers from conquered lands, and a leader for them. They are counted in soldiers of the capital that would be worth as much."""
        w, d = s.world, self.dials
        heads, cost, good = w.facts.levy
        cost /= heads                                                       # of one of them, who is worth *good* soldiers from home
        good *= cost / w.price
        for n in sorted((n for n in s.mine if n != w.home and w.iron[n] >= self.locals_iron), key=lambda n: -w.iron[n])[:self.locals_lands]:
            men = min(heads * w.iron[n] / w.facts.iron[0], (s.gold - saving - self.locals_spare / 2) / cost)
            if s.gold < self.locals_spare + saving or men + s.waiting.get(n, 0) / good < d.locals_lot:
                continue
            if not any(p.land == n for p in s.parties):
                s.gold -= LOCAL
                s.parties.append(Party(0, n, True))
            self.levy[n] = men * good
            s.gold -= men * cost
            s.raised = *s.raised[:2], s.raised[2] + men * good

    # orders

    def plays(self, s: State) -> list[choose_attacks.Play]:
        """Everything worth doing, best first."""
        w, home, out = s.world, s.world.home, {}
        parties = [p for p in s.parties if not p.done]
        late = self.levy.get(home, 0) + s.waiting.get(home, 0)
        needs, lands = {}, {}
        for meet in {n for n in s.mine if s.prey(n)} & (s.mine if self.dials.gather else {p.land for p in parties}):
            way = s.paths(meet)
            far = [math.ceil(way[p.land][0] / w.facts.steps) if p.land in way else 99 for p in parties]
            order = sorted((i for i, p in enumerate(parties) if far[i] <= self.dials.gather and p.men >= 1), key=lambda i: (far[i], -parties[i].men))
            for group in self._groups(order):
                fetches = late >= 1 and meet == home or late >= 4 and any(parties[i].land == home for i in group)
                for take in (0, 1) if fetches and home in way else (0,):
                    men = sum(parties[i].men for i in group) + take * late
                    months = max([far[i] for i in group] + ([math.ceil(way[home][0] / w.facts.steps) + 1] if take else []))
                    for n in s.prey(meet):
                        if n not in needs:
                            needs[n], lands[n] = self.need(s, n), self.worth(s, n)
                        odds, key = men / needs[n], (n, frozenset(group) | {RECRUITS} if take else frozenset(group))
                        worth = self.curve.gain(odds, men, lands[n], men * w.price + COMMANDER, self.dials.blood) / (months + 1) ** self.hurry
                        if worth > 0 and (key not in out or worth > out[key].worth):
                            out[key] = choose_attacks.Play(n, meet, key[1], months, odds, worth)
        return sorted(out.values(), key=lambda p: (-p.worth, p.land, sorted(p.party)))

    def _groups(self, near: list[int]) -> set[tuple]:
        if self.groups == "one":
            return {tuple(near)} if near else set()
        alone = {(i,) for i in near}
        return alone if self.groups == "alone" else alone | {tuple(near[:n]) for n in range(2, len(near) + 1)}

    def orders(self, s: State) -> None:
        parties, home, taken = [p for p in s.parties if not p.done], s.world.home, set()
        for play in choose_attacks.best(self.plays(s)):
            team = [parties[i] for i in play.party if i != RECRUITS]
            taken.add(play.land)
            if not play.months:
                s.claims.append((play.land, team, play.odds))
            for p in team:
                p.done = True
                if play.months and not (RECRUITS in play.party and p.land == home):         # home waits for the recruits
                    self._walk(s, p, play.meet)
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
            goal = self._recruits_for(s, way) if p.men < 4 else self._prey_for(s, p, way, taken)
            if goal and goal != p.land and goal in way:
                self._walk(s, p, goal)

    def _recruits_for(self, s: State, way: dict) -> int:
        pools = [n for n in way if s.waiting.get(n, 0) + self.levy.get(n, 0) >= 4 and way[n][0] <= max(self.fetch, 1)] or [s.world.home]
        return min(pools, key=lambda n: way.get(n, (99,))[0])

    def _prey_for(self, s: State, p: Party, way: dict, taken: set[int]) -> int:
        near = lambda n: way[n][0]                                                              # noqa: E731
        if fit := [n for n in way if any(m not in taken and p.men / self.need(s, m) >= self.onward for m in s.prey(n))]:
            return min(fit, key=near)
        if stronger := [q.land for q in s.parties if q is not p and q.men > p.men and q.land in way]:
            return min(stronger, key=near)
        return min((n for n in way if s.prey(n)), key=near, default=0) if not s.prey(p.land) else 0
