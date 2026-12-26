"""A campaign on paper: one nation's first year of expansion, played through in about a hundredth of a second and without the game.

    world = World.draw(Ground.read(folder), starts(folder), seed=7)     # a real map with garrisons, incomes and rivals drawn from recorded games
    year = play(world, paper_plans.Rules())                   # twelve months under the rules in paper_plans.py
    year.lands                                              # [1, 1, 2, 2, 3, ...]

Soldiers are counted, not told apart. A garrison's strength is the number of *our* soldiers that would make the fight even, so our odds are
simply men / need. The numbers in `Facts` come from recorded games (docs/PAPER.md says which); nothing here knows about units, spells or gods.
All luck is drawn when the world is, land by land, so that two sets of rules meet the same luck and small differences show.
"""
from __future__ import annotations

import math
import random
import re
from collections import deque
from dataclasses import dataclass, field, replace
from pathlib import Path

from .captain import FROZEN, PASS, RIVER, SUMMER, WALL

MONTHS = 12
FULL = 80                       # soldiers one commander leads
# What sort of soldiers each of the 18 nations has: how many more than average it takes to win (as a logarithm), what one costs, and how much
# of them the capital can arm in a month, against the average. Ten of them run out of resources before they run out of gold.
NATIONS = ((.74, 13, 1.16), (.01, 20, 1.25), (-.10, 23, 1.45), (-.02, 20, .68), (-.36, 16, .61), (.21, 16, .62), (.22, 18, 1.23), (.21, 12, .68), (-.96, 45, .83),
           (.28, 19, 1.03), (.20, 17, .70), (-.01, 21, 1.35), (.52, 14, .72), (.67, 12, .94), (-.30, 20, 1.08), (.10, 24, 1.35), (-.55, 23, 1.40), (.23, 13, 1.25))


@dataclass(frozen=True)
class Facts:
    """What a month in the game is like. Change one with `replace` to ask what it is worth."""
    win: tuple = (0.70, 3.5, 0.39)      # logit of winning = a + b ln(men / need) + c ln(men / 30), when everything else is known: the rest is luck
    matchup: float = 0.40               # how far our count of what a garrison takes is off, even with the true armies in hand: who beats whom
    orders: float = 0.32                # the same, but new in each fight: formation, orders, leaders. With both, the curve looks like (.48, 2.41, .27)
    bled: tuple = (0.30, 0.35)          # a won fight costs this share of the men for each point of odds, and at most that
    beaten: float = 0.62                # a lost one costs this share
    fallen: tuple = (0.12, 0.8)         # how often a leader dies in a fight won, or lost
    dented: float = 0.4                 # what a garrison loses when it beats us at even odds
    units: tuple = (82, 0.55)           # soldiers in a garrison: median and spread
    need: tuple = (-0.15, 0.74, 0.30)   # ln(need) = a + b ln(units), and how far that scatters: 4,940 garrisons
    blur: float = 0.34                  # how far one scouting report is off (as a logarithm)
    hidden: float = 0.25                # what no number of reports shows: how many there are of each kind
    short: float = -0.15                # reports show too few
    purse: int = 600                    # gold at the start
    income: float = 372                 # of the capital, less what goes into defence, scouts, priests and companies
    land_gold: tuple = (85, 0.6)        # of any other land, and its spread
    iron: tuple = (117, 0.45)           # resources of a land
    men: int = 30                       # soldiers at the start: 41, but the first fights are won as if there were fewer
    forge: float = 340                  # gold's worth of soldiers that the capital can arm in a month
    ring: float = 0.15                  # more for each resource next to it
    second: float = 0.35                # what every further fort arms, against the capital: 130 gold's worth a month in 180 recorded games
    levy: tuple = (8, 85, 0.4)          # soldiers that a conquered land raises in a month, what they cost, and what such gold is worth against the capital's
    captain: int = 75                   # gold for a commander
    stray: float = 0.15                 # how often a party does nothing in a month: held at home, blocked, or sent on another errand
    steps: int = 1                      # lands an army crosses in a month within our borders
    rivals: tuple = (1, 1.1, 1.75, 2.4, 3.2, 4.1, 5.1, 6.0, 7.0, 8.1, 9.1, 10, 11)      # lands of the others, month by month


FACTS = Facts()


def starts(folder: Path) -> list[int]:
    """The provinces where nations begin, as the map file names them."""
    return sorted({int(x) for file in sorted(folder.glob("*.map")) for x in re.findall(r"^#(?:start|specstart \d+) (\d+)", file.read_text("utf-8", "replace"), re.M)})


@dataclass
class World:
    """A map and everything on it that the player does not decide."""
    links: dict[int, list[int]]
    borders: dict
    home: int
    others: list[int]
    need: dict[int, float]
    gold: dict[int, float]
    iron: dict[int, float]
    hidden: dict[int, float]            # how wrong we are about each garrison, however often we look
    luck: dict[int, list[float]]
    matchup: dict[int, float]           # how wrong the count is about each garrison, for this nation
    orders: dict[int, list[float]]      # and in each fight there
    skill: float                        # soldiers it takes for one of an average nation
    price: float                        # of one soldier
    arms: float                         # how much its capital can arm, against the average
    facts: Facts
    seed: int
    _near: dict = field(default_factory=dict, repr=False)

    @classmethod
    def draw(cls, ground, starts: list[int], seed: int, facts: Facts = FACTS) -> "World":
        dice = random.Random(seed)
        lands = sorted(set(ground.links) - set(ground.blocked))
        links = {n: [m for m in ground.links[n] if m not in ground.blocked] for n in lands}
        skill, price, arms = NATIONS[(seed + seed // 18) % len(NATIONS)]          # 18 seeds see every start of three maps and every nation
        home = starts[seed // 3 % len(starts)]
        need, gold, iron, hidden, luck = {}, {}, {}, {}, {}
        for n in lands:                                                     # the same draws in the same order, whatever the facts
            z = [dice.gauss(0, 1) for _ in range(5)]
            units = facts.units[0] * math.exp(facts.units[1] * z[0])
            need[n] = math.exp(facts.need[0] + skill + facts.need[1] * math.log(units) + facts.need[2] * z[1])
            gold[n] = facts.land_gold[0] * math.exp(facts.land_gold[1] * z[2] - facts.land_gold[1] ** 2 / 2)
            iron[n] = facts.iron[0] * math.exp(facts.iron[1] * z[3])
            hidden[n] = facts.hidden * z[4]
            luck[n] = [dice.random() for _ in range(3 * MONTHS)]
        more = random.Random(seed * 104729 + 5)
        matchup = {n: more.gauss(0, 1) * facts.matchup for n in lands}
        orders = {n: [more.gauss(0, 1) * facts.orders for _ in range(MONTHS)] for n in lands}
        return cls(links, ground.borders, home, [s for s in starts if s != home], need, gold, iron, hidden, luck, matchup, orders, math.exp(skill), price, arms, facts, seed)

    def near(self, land: int, month: int) -> list[int]:
        """Neighbours an army can walk to in that month (1 is the first). Rivers freeze in winter, passes open in summer."""
        season = month % 12
        key = land, season in FROZEN, season in SUMMER
        if key not in self._near:
            def open(n: int) -> bool:
                kind = self.borders.get(frozenset((land, n)), 0)
                return not (kind & WALL or kind & RIVER and not key[1] or kind & PASS and not key[2])
            self._near[key] = [n for n in self.links[land] if open(n)]
        return self._near[key]


@dataclass
class Party:
    """A leader and his soldiers."""
    men: float
    land: int
    done: bool = False                  # has his orders for this month


@dataclass
class State:
    """Where the campaign stands. Policies read all of it except what `World` says is hidden: need, matchup, orders, luck."""
    world: World
    month: int = 1
    gold: float = 0
    mine: set[int] = field(default_factory=set)
    held: dict[int, int] = field(default_factory=dict)          # land -> rival who has it
    parties: list[Party] = field(default_factory=list)
    waiting: dict[int, float] = field(default_factory=dict)     # land -> soldiers without a leader
    looks: dict[int, list[float]] = field(default_factory=dict)
    guard: dict[int, float] = field(default_factory=dict)       # land -> strength at least, after we lost there
    dents: dict[int, float] = field(default_factory=dict)
    tries: dict[int, int] = field(default_factory=dict)
    forts: list[int] = field(default_factory=list)              # month in which each will be ready
    captain_last: int = -9
    fort_last: int = -9
    raised: tuple = (0.0, 0.0, 0.0)                             # soldiers hired this month in the capital, in other forts, in conquered lands
    claims: list[tuple] = field(default_factory=list)           # this month's attacks: land, the parties

    def copy(self) -> "State":
        return State(self.world, self.month, self.gold, set(self.mine), dict(self.held), [replace(p) for p in self.parties], dict(self.waiting),
                     {k: list(v) for k, v in self.looks.items()}, dict(self.guard), dict(self.dents), dict(self.tries), list(self.forts),
                     self.captain_last, self.fort_last)

    def near(self, land: int) -> list[int]:
        return self.world.near(land, self.month)

    def paths(self, start: int) -> dict[int, tuple[int, int]]:
        """Own lands from which *start* can be reached through own land: land -> (steps, next land on the way)."""
        out, queue = {start: (0, start)}, deque([start])
        while queue:
            p = queue.popleft()
            for n in self.near(p):
                if n in self.mine and n not in out:
                    out[n] = out[p][0] + 1, p
                    queue.append(n)
        return out

    def prey(self, land: int) -> list[int]:
        """Independent lands next door."""
        return [n for n in self.near(land) if n not in self.mine and n not in self.held]

    def true_need(self, land: int) -> float:
        return self.world.need[land] * self.dents.get(land, 1.0)

    def surprise(self, land: int, orders: bool = True) -> float:
        """How many times as many soldiers the next fight there really takes. Only somebody with a perfect model of fights knows."""
        w = self.world
        return math.exp(w.matchup[land] + (w.orders[land][min(self.tries.get(land, 0), MONTHS - 1)] if orders else 0))

    @property
    def men(self) -> float:
        return sum(p.men for p in self.parties)

    @property
    def income(self) -> float:
        return self.world.facts.income + sum(self.world.gold[n] for n in self.mine if n != self.world.home)

    def forge(self) -> float:
        """Soldiers that the capital can arm this month."""
        w = self.world
        return w.arms * (w.facts.forge + w.facts.ring * sum(w.iron[n] for n in w.links[w.home] if n in self.mine)) / w.price


@dataclass
class Year:
    """What happened, month by month."""
    lands: list[float] = field(default_factory=list)
    rows: list[dict] = field(default_factory=list)
    fights: list[tuple] = field(default_factory=list)           # month, men, odds as they were, odds as we thought, won


def begin(world: World) -> State:
    f = world.facts
    s = State(world, 1, f.purse, {world.home}, {n: i for i, n in enumerate(world.others)}, [Party(f.men * 16 / max(world.price, 12), world.home)])
    s.forts = [0]
    return s


def scout(s: State) -> None:
    """Everybody next door is looked at once a month. The first report comes after the first month."""
    f = s.world.facts
    if s.month == 1:
        return
    for land in s.mine:
        for n in s.world.links[land]:
            if n not in s.mine and n not in s.held:
                seen = s.looks.setdefault(n, [])
                if len(seen) < s.month:
                    seen.append(random.Random(s.world.seed * 1000003 + n * 101 + s.month).gauss(f.short, f.blur))


def fight(s: State, land: int, team: list[Party], thought: float = 0.0) -> tuple:
    """The *team* attacks. Winners stand in the new land, losers where they came from."""
    f, men, need = s.world.facts, sum(p.men for p in team), s.true_need(land)
    odds, a, tries = men / need, f.win, s.tries.get(land, 0)
    really = odds / s.surprise(land)
    s.tries[land] = tries + 1
    roll, dies = s.world.luck[land][3 * min(tries, MONTHS - 1)], random.Random(s.world.luck[land][3 * min(tries, MONTHS - 1) + 1])
    won = men > 0 and roll < 1 / (1 + math.exp(-min(50, a[0] + a[1] * math.log(really) + a[2] * math.log(men / 30))))
    lost = min(f.bled[1], f.bled[0] / odds) if won else f.beaten
    for p in team:
        p.men *= 1 - lost
        p.done = True
        if dies.random() < f.fallen[not won]:
            s.waiting[land if won else p.land] = s.waiting.get(land if won else p.land, 0) + p.men
            p.men = -1
        elif won:
            p.land = land
    s.parties = [p for p in s.parties if p.men >= 0]
    if won:
        s.mine.add(land)
        s.guard.pop(land, None)
    else:
        s.dents[land] = s.dents.get(land, 1.0) * (1 - f.dented * min(1, odds))
        s.guard[land] = 1.5 * men * (1 - f.dented * min(1, odds))
    return s.month, men, odds, thought, won


def rivals(s: State) -> None:
    """The other nations grow at the pace of the recorded games, weakest neighbour first."""
    w = s.world
    for i in range(len(w.others)):
        dice = random.Random(w.seed * 7919 + i)
        goal = 1 + (w.facts.rivals[s.month] - 1) * dice.uniform(0.6, 1.4)
        own = [n for n, who in s.held.items() if who == i]
        while len(own) + 0.5 < goal:
            free = {m for n in own for m in w.links[n] if m not in s.held and m not in s.mine}
            if not free:
                break
            n = min(free, key=lambda n: w.need[n] * (1 + w.luck[n][-1]))
            s.held[n] = i
            own.append(n)


def play(world: World, rules, months: int = MONTHS, state: State | None = None) -> Year:
    """*rules* decides three things in a month: `muster(s)`, `orders(s)` which moves and claims, and `spend(s)` which returns the recruits."""
    s, year = state or begin(world), Year()
    for _ in range(months):
        if s.month > MONTHS:
            break
        month(s, rules, year)
    year.lands.append(len(s.mine))
    return year


def month(s: State, rules, year: Year) -> None:
    dice = random.Random(s.world.seed * 6007 + s.month)
    for p in s.parties:
        p.done = dice.random() < s.world.facts.stray
    s.claims = []
    scout(s)
    rules.muster(s)
    row = {"army": s.men, "waiting": sum(s.waiting.values()), "parties": sum(p.men >= 12 for p in s.parties)}
    year.lands.append(len(s.mine))
    levy = rules.spend(s)
    rules.orders(s)
    fights = close(s, levy)
    year.fights += fights
    year.rows.append(row | dict(zip(("capital", "forts", "locals"), s.raised)) | {"attacks": len(fights), "won": sum(x[-1] for x in fights), "gold": s.gold, "leaders": len(s.parties)})


def close(s: State, levy: dict[int, float]) -> list[tuple]:
    """Orders are given: armies fight, recruits arrive, rivals grow, taxes come in."""
    fights = [fight(s, land, team, thought) for land, team, thought in s.claims if land not in s.mine]
    for land, men in levy.items():
        s.waiting[land] = s.waiting.get(land, 0) + men
    rivals(s)
    for land in list(s.guard):
        s.guard[land] *= 0.85
    s.gold += s.income
    s.month += 1
    return fights
