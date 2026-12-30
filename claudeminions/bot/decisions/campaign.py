"""Where every army goes this month: one choice for all of them, made against what the enemy may do in the same month.

    orders = Campaign(m, squads).best()     # squad -> land

All players move at once. Whoever marches within their own lands arrives first, then come the attacks, then the battles. So an army is worth something
where it stands, where it could help, and where it attacks, and each land it leaves is open. Orders for all squads together are played against many
`Enemy` replies, each army of theirs doing what computer players' armies did in our kept wars; they do not see our orders either. What is left
afterwards is counted in gold: lands and forts held, soldiers alive on both sides, and what either side could take in the month after.

Strengths are gold of soldiers (`unit_strength.worth` over `WORTH_OF_GOLD`), so creatures that nobody pays for count by how they fight.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass

from ...dominions.order_file import Commander
from ..questions import commander_skills, fighting_god, unit_strength
from . import army_moves, fort_probes, land_worth, mage_strength, sieges, win_chances
from .march_range import Range
from .month import Month

HORIZON = 12                    # months of income that a land counts for
FORT, CAPITAL = 1500, 5000      # gold more for a fort, and for a capital with its recruits
BREACH = 6000                   # so much gold of soldiers would breach a fort's walls (500) in one month; fewer take as much longer (findings.md, walls)
BEFORE_WALLS = 2                # months of income that a land counts for while its fort holds: the fort takes it back when the siege ends
REPLIES = 40                    # enemy months that we play against
LATER = 0.5                     # what a land counts that somebody could take next month
SQUADS = 4                      # into how many parts an army in one land may go
GUARD = 6                       # gold of soldiers for each point of province defence
LOCAL = 160                     # gold of soldiers met, in the middle, in a rival's land where scouts saw 6 to 12 men: its province defence, which does not march
NOBODY_SEEN = 390               # the same where they saw nobody


# Measured on the 2,600 battles against nations in our kept wars, and on the 10,000 armies of theirs that stood beside us in a month.
BENT, STEEP = 0.45, 1.6         # our chance to win: the logit is BENT + STEEP * ln(odds)
SPENT, EASED = 0.18, 0.55       # what a victory costs the winner: SPENT / odds ** EASED
COME_HOME = 0.17                # how many of the beaten are alive afterwards
MISJUDGED = 0.5                 # how far scouts are off: the spread of ln(met / seen)
COMES, BOLDER, RICHER = -1.73, 0.25, 0.18      # how a computer player's army picks a land of ours: by ln(odds) up to 3, and ln(people); staying is 0
SHIFTS = 0.2                    # of those that do not attack, how many go to another land of theirs


def win(ours: float, theirs: float) -> float:
    if ours <= 0:
        return 0.0
    return 1 / (1 + math.exp(-BENT) * (max(theirs, 1) / ours) ** STEEP)


def left(ours: float, theirs: float, p: float) -> float:
    """The share of *ours* that is alive after a battle that we win with the chance *p*."""
    return p * (1 - min(0.5, SPENT * (theirs / max(ours, 1)) ** EASED)) + (1 - p) * COME_HOME


@dataclass(frozen=True)
class Squad:
    team: tuple[Commander, ...]
    land: int
    gold: float


@dataclass(frozen=True)
class Enemy:
    land: int
    gold: float
    reach: tuple[int, ...]


def squads(m: Month, teams: list[list[Commander]]) -> list[Squad]:
    """Each army in up to `SQUADS` parts of like strength, so that it can hold one land and take another."""
    out = []
    for team in teams:
        strength = lambda some: unit_strength.army(m.view, some) / unit_strength.WORTH_OF_GOLD * (mage_strength.MAGE_STRENGTH(m, some) if some else 1)      # noqa: E731
        parts: list[list[Commander]] = [[] for _ in range(min(SQUADS, len(team)))]
        for c in sorted(team, key=lambda c: -strength([c])):
            min(parts, key=lambda p: strength(p) if p else 0).append(c)
        out += [Squad(tuple(p), p[0].unit.province, strength(p)) for p in parts if p]
    return out


class Campaign:
    def __init__(self, m: Month, ours: list[Squad]):
        self.m, self.ours, v = m, ours, m.view
        self.go, self.home = Range(m), v.home
        self.dice = random.Random(1000 * m.seed + m.f.turn)
        self.guards, self.foes = {}, []
        rival = lambda n: (v.holders.get(n) or 0) > 4 and n not in v.mine       # noqa: E731
        for n in v.mine:
            self.guards[n] = GUARD * m.f.facts(n)["defence"] + sum(unit_strength.worth(u.kind) for u in m.f.units.values() if u.province == n and u.owner == m.f.nation and not u.rider
                                                                    and u.number not in {x.number for s in ours for c in s.team for x in m.f.army(c)}) / unit_strength.WORTH_OF_GOLD
        for n in v.reports:
            if n in v.mine or not win_chances.open_to_us(m, n):
                continue
            foe = win_chances.Foe.of(m, n)
            gold = foe.might / unit_strength.WORTH_OF_GOLD
            stays = gold if not rival(n) else min(gold, LOCAL) if foe.units >= 1 else NOBODY_SEEN
            self.guards[n] = stays
            if rival(n) and gold > stays:
                self.foes.append(Enemy(n, gold - stays, tuple(x for x in v.near(n) if x in v.mine or rival(x))))
        self.value = {n: self.gold_of(n) for n in self.guards}
        self.walls = {n: (CAPITAL if n == v.home else FORT) if v.reports[n].fort else 0 for n in self.guards}
        self.price, self.bounty = self.soldiers_worth()
        self.stood: dict[int, float] = {}
        for s in ours:
            self.stood[s.land] = self.stood.get(s.land, 0) + s.gold
        self.replies = [self.reply() for _ in range(REPLIES)]
        self.known: dict = {}
        self.options = [self.ways(s) for s in ours]

    def soldiers_worth(self) -> tuple[float, float]:
        """What the gold of a soldier of ours and of theirs counts for: who has the greater army takes the lands of the other, so it is how much the
        chance to win this war moves with him, times all that is at stake. Never less than his price, for he can be bought again."""
        ours, theirs, v = sum(s.gold for s in self.ours), sum(e.gold for e in self.foes), self.m.view
        if not theirs or not ours:
            return 1.0, 1.0
        stake = sum(self.value[n] + self.walls[n] for n in self.guards if n in v.mine or (v.holders.get(n) or 0) > 4)
        p = win(ours, theirs)
        moves = stake * STEEP * p * (1 - p)
        return max(1.0, moves / ours), max(1.0, moves / theirs)

    def gold_of(self, n: int) -> float:
        r = self.m.view.reports[n]
        out = HORIZON * (r.population or 5000) * land_worth.TAX + 100 + (land_worth.THRONE if r.throne else 0)
        return out

    def prize(self, n: int, gold: float) -> float:
        """What winning the battle in this land brings an army of so much, in one month. The fort falls bit by bit."""
        if not self.walls[n]:
            return self.value[n]
        return self.value[n] * BEFORE_WALLS / HORIZON + (self.value[n] + self.walls[n]) * min(0.5, gold / BREACH)

    def ways(self, s: Squad) -> list[int]:
        near = self.go.near(list(s.team))
        return [s.land] + [n for n in near if n != s.land and (n in self.m.view.mine or n in self.value and n not in self.m.claimed)]

    def pulls(self, e: Enemy) -> dict[int, float]:
        """How strongly each land of ours draws this army, where staying at home counts 1."""
        out = {}
        for n in e.reach:
            if n in self.m.view.mine:
                odds = math.log(max(e.gold, 1) / (self.stood.get(n, 0) + self.guards[n] + 10))
                out[n] = math.exp(COMES + BOLDER * min(odds, 3) + RICHER * math.log((self.m.view.reports[n].population or 5000) / 5000 + 0.1))
        return out

    def reply(self) -> tuple[dict[int, float], dict[int, float], dict[int, float]]:
        """One month of theirs: who comes to each land of ours, who then stands in each of theirs, and how far off our scouts were."""
        comes, stands, mine = {}, {}, self.m.view.mine
        off = {n: math.exp(self.dice.gauss(0, MISJUDGED)) for n in self.guards if n not in mine}
        for e in self.foes:
            pulls = self.pulls(e)
            to = self.dice.choices([e.land, *pulls], [1, *pulls.values()])[0]
            theirs = [n for n in e.reach if n not in mine]
            if to == e.land and theirs and not self.m.view.reports[e.land].fort and self.dice.random() < SHIFTS:
                to = self.dice.choice(theirs)
            where = comes if to in mine else stands
            where[to] = where.get(to, 0) + e.gold * off[e.land]
        return comes, stands, off

    def month(self, land: int, gold: float) -> tuple[float, float, float]:
        """(worth of what happens in this land with so much of ours there, how much of ours is left, how likely it is ours), over all replies."""
        key = land, round(gold)
        if key in self.known:
            return self.known[key]
        mine, guard, worth, alive, held = land in self.m.view.mine, self.guards.get(land, 0), 0.0, 0.0, 0.0
        for comes, stands, off in self.replies:
            if mine:
                foe, us = comes.get(land, 0), gold + guard
            elif gold:
                foe, us = stands.get(land, 0) + guard * off[land], gold
            else:
                continue
            p = win(us, foe) if foe else 1.0
            share = left(us, foe, p) if foe else 1.0
            worth += p * self.prize(land, gold) if not mine else -(1 - p) * self.prize(land, foe)
            held += p
            alive += share * gold
            worth -= (1 - share) * gold * self.price - (1 - left(foe, us, 1 - p)) * foe * self.bounty if foe else 0
        n = len(self.replies)
        self.known[key] = worth / n, alive / n, held / n
        return self.known[key]

    def total(self, to: list[int]) -> float:
        """What these orders bring, now and next month."""
        there: dict[int, float] = {}
        for s, n in zip(self.ours, to):
            there[n] = there.get(n, 0) + s.gold
        out, stand, v = 0.0, {}, self.m.view
        for n in v.mine | set(there):
            worth, alive, _ = self.month(n, there.get(n, 0))
            out += worth
            stand[n] = alive
        help_ = {}                      # who could be in each land next month
        for n, gold in stand.items():
            if gold:
                for x in {n, *v.near(n)}:
                    help_[x] = help_.get(x, 0) + gold
        risks = sum(often * self.prize(n, gold) * (1 - win((stand.get(n, 0) + help_.get(n, 0)) / 2 + self.guards[n], gold)) for n, (often, gold) in self.threat.items())
        hopes = sorted((self.prize(n, gold) * win(gold, self.after.get(n, 0) + self.guards[n]) for n, gold in help_.items() if n not in v.mine and n in self.value and n not in there), reverse=True)
        return out - LATER * risks + LATER * sum(hopes[:sum(1 for g in stand.values() if g)])

    def best(self) -> list[int]:
        """Improved squad by squad until nothing helps, from where they stand and from everybody's own best. Those of one army may also go together."""
        self.after: dict[int, float] = {}               # what stands in each land of theirs, on average
        for _, stands, _ in self.replies:
            for n, g in stands.items():
                self.after[n] = self.after.get(n, 0) + g / len(self.replies)
        self.threat: dict[int, tuple[float, float]] = {}        # how often somebody comes to each land of ours in a month, and how strong
        for e in self.foes:
            pulls = self.pulls(e)
            for n, pull in pulls.items():
                often, gold = self.threat.get(n, (0, 0))
                self.threat[n] = min(1, often + pull / (1 + sum(pulls.values()))), max(gold, e.gold)
        together: dict[int, list[int]] = {}
        for i, s in enumerate(self.ours):
            together.setdefault(s.land, []).append(i)
        groups = [[i] for i in range(len(self.ours))] + [g for g in together.values() if len(g) > 1]
        groups += [g[:n] for g in together.values() for n in range(2, len(g))]
        to = [s.land for s in self.ours]
        most, better = self.total(to), True
        while better:
            better = False
            for group in groups:
                for n in set.intersection(*(set(self.options[i]) for i in group)):
                    if any(to[i] != n for i in group):
                        tried = [n if i in group else x for i, x in enumerate(to)]
                        if (worth := self.total(tried)) > most + 1:
                            to, most, better = tried, worth, True
        return to


def war(m: Month) -> None:
    """Orders for every army."""
    v = m.view
    m.memory.setdefault("guard", {})
    m.mark("other")
    fort_probes.back(m)
    army_moves.errand(m)
    m.mark("asked")
    teams = [t for team in commander_skills.armies(v, 1) if (t := [c for c in team if c.number not in m.moved])]
    god = fighting_god.awake(v)
    if god and god.number not in m.moved and not any(god in t for t in teams):
        teams.append([god])
    lot = squads(m, teams)
    if not lot:
        return
    goals: dict[tuple[int, int], list[Commander]] = {}
    plan = Campaign(m, lot)
    m.soldier_worth = m.memory["soldier worth"] = round(plan.price, 2)
    for s, n in zip(lot, plan.best()):
        goals.setdefault((n, s.land), []).extend(s.team)
    for (n, here), team in goals.items():
        if n == here:
            if here not in v.mine and sieges.SIEGE(m, team):
                continue
            for c in team:
                army_moves.arrange(m, c)
            m.all(team, "patrol" if v.reports[here].fort and here in v.mine else "defend")
        elif n in v.mine:
            for c in team:
                army_moves.arrange(m, c)
            m.all(team, "move", to=n)
        else:
            army_moves.attack(m, team, n) if any(m.f.army(c) or fighting_god.fights(v, c) for c in team) else army_moves.slip(m, team, n)
    m.mark("plan")
