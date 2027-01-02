"""Where every army goes this month: one choice for all of them, made against what the enemy may do in the same month.

    orders = Campaign(m, squads).best()     # squad -> land

All players move at once. Whoever marches within their own lands arrives first, then come the attacks, then the battles. So an army is worth something
where it stands, where it could help, and where it attacks, and each land it leaves is open. It is also worth what it is meant for in later months, a
land or a fort that may lie many months away (`Campaign.share_out`): so nobody stands idle behind the front, and nobody attacks with half an army when the
other half is on its way. Orders for all squads together are played against many
`Enemy` replies, each army of theirs doing what computer players' armies did in our kept wars; they do not see our orders either. What is left
afterwards is counted in gold: lands and forts held, soldiers alive on both sides, what he could take in the month after, and what we could take later.

Strengths are gold of soldiers (`unit_strength.worth` over `WORTH_OF_GOLD`), so creatures that nobody pays for count by how they fight. Battle mages
are squads of their own: with soldiers each is as good as some more of them (`mage_strength.worth`), and what he costs are the months without his books.

An army of theirs that nobody sees is not gone. The game's graphs show how many soldiers each nation has, so those whom we do not see stand in lands that
we do not see (`Campaign.out_of_sight`), somewhere else in each reply.
"""
from __future__ import annotations

import heapq
import math
import random
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from typing import NamedTuple

from ...battles import fort_sieges
from ...dominions import fort_types, game_tables
from ...dominions.order_file import Commander
from ..questions import commander_skills, fighting_god, land_production, unit_strength
from ..questions import fight_outcome
from ..questions.fight_outcome import Army
from . import army_moves, battle_mages, choose_attacks, fort_probes, god_life, land_worth, learn_from_battles, mage_strength, merge_armies, raise_soldiers, recruiting, sieges, win_chances
from .march_range import Range
from .month import Month

FORT, CAPITAL = 1500, 5000      # gold more for a fort, and for a capital with its recruits, or whatever fort is a rival's last
STORM_WON, STORM_LOST = 0.38, 0.54              # the share of the soldiers that a storm of a fort full of mages costs (findings.md, "Storming a fort")
                                                # Of their mages a failed storm kills nobody, so weak storms wear nobody down
BEFORE_WALLS = 2                # months of income that a land counts for while its fort holds: the fort takes it back when the siege ends
LONGEST = 20                    # months that we look ahead for walls to fall
STEPS = 4                       # portions of `sieges.PULLS` in which the sappers of a month are weighed
REPLIES = 40                    # enemy months that we play against
LATER = 0.5                     # how much of a land that somebody may take from us next month counts as lost
SQUADS = 4                      # into how many parts an army in one land may go
CIRCLES = 3                     # the same for the mages in one land
GUARD = 6                       # gold of soldiers for each point of province defence
LOCAL = 160                     # gold of soldiers met, in the middle, in a rival's land where scouts saw 6 to 12 men: its province defence, which does not march


# Measured on 1,066 battles of small wars (what a battle costs: on the 2,600 of our kept wars), and on the 10,000 armies of theirs that stood beside us in a month.
ATTACKS, STEEP = -0.73, 3.0     # our chance to win: the logit is STEEP * ln(odds), and so much less for whoever comes (findings.md, "Battles of small wars")
CAPTAIN, WITH_THEM = 32, 0.15   # gold in soldiers that a captain of ours is as good as, and what theirs add to each gold piece of their soldiers
ARMY_COUNTS = 1.2               # how much more the logarithm of the armies' ratio says about the end of a war than that of the incomes (254 small wars)
SPENT, STRONG = 1.3, 3.0        # what a victory costs the winner: SPENT * x / (x + STRONG), where x is the loser's strength for each of the winner's (811 battles)
COME_HOME = 0.32                # how many of the beaten are alive afterwards
MAGES_BEATEN = 0.61             # the share of the mages who die with a beaten army: behind the foot 0.46 (110 of 240; in battles won 12 of 482), and more at the front (`battle_mages.FRONT`)
AT_BORDER = 3                   # so many times as many unseen soldiers stand in a land beside ours as in one farther back
MISJUDGED = 0.5                 # how far scouts are off: the spread of ln(met / seen)
COMES, BOLDER, RICHER = -1.73, 0.25, 0.18      # how a computer player's army picks a land of ours: by ln(odds) up to 3, and ln(people); staying is 0
SHIFTS = 0.2                    # of those that do not attack, how many go to another land of theirs


def all_troops(nation: int) -> set[int]:
    """Some nations have no soldiers but those of the capital."""
    n = game_tables.nation(nation)
    return {*n.troops, *n.home_troops, *n.open_troops}


def win(ours: float, theirs: float, side: float = 0.0) -> float:
    """How likely we win: *side* is `ATTACKS` where we come to them, and nothing where they come to us. Mages and captains count in *ours*."""
    if ours <= 0:
        return 0.0
    return 1 / (1 + math.exp(-side) * (max(theirs, 1) * (1 + WITH_THEM) / ours) ** STEEP)


def left(ours: float, theirs: float, p: float) -> float:
    """The share of *ours* that is alive after a battle that we win with the chance *p*."""
    against = theirs / max(ours, 1)
    return p * (1 - min(0.5, SPENT * against / (against + STRONG))) + (1 - p) * COME_HOME


@dataclass(frozen=True)
class Squad:
    team: tuple[Commander, ...]
    land: int
    gold: float
    mages: tuple[float, ...] = ()           # what each of them is as good as, if they are battle mages and not an army
    pull: float = 0.0                       # what they take off walls in a month
    storming: float = 0.0                   # and what they count for in a storm


class Scene(NamedTuple):
    """What happens in one land this month if these squads and nobody else are there."""
    worth: float                            # -inf: they cannot go there like this
    stands: float = 0.0                     # gold of soldiers there afterwards, with the recruits
    with_mages: float = 0.0                 # the same with what mages add
    gold: float = 0.0                       # of the soldiers who were sent there
    fighters: bool = False                  # whether anybody but mages was


@dataclass
class Weighed:
    """Orders, and the parts that their worth is made of. Others are weighed by what differs from them."""
    to: list[int | None]                    # None is nowhere
    at: dict[int, tuple[int, ...]]          # who is in each land
    scenes: dict[int, Scene]
    sure: float                             # what the scenes are worth, less the study lost
    barred: set[int]                        # the lands where orders are impossible
    ready: dict[int, float]                 # for each land that somebody may come to: who stands there or could come
    risks: dict[int, float]                 # what we lose there next month
    later: dict[int, float]                 # what those who are meant for a land or a fort bring there in later months, and who storms a fort now


@dataclass(frozen=True)
class Enemy:
    land: int
    gold: float
    reach: tuple[int, ...]


def squads(m: Month, teams: list[list[Commander]]) -> list[Squad]:
    """Each army in up to `SQUADS` parts of like strength, so that it can hold one land and take another."""
    out = []
    for team in teams:
        strength = lambda some: unit_strength.army(m.view, some) / unit_strength.WORTH_OF_GOLD      # noqa: E731
        parts: list[list[Commander]] = [[] for _ in range(min(SQUADS, len(team)))]
        for c in sorted(team, key=lambda c: -strength([c])):
            min(parts, key=lambda p: strength(p) if p else 0).append(c)
        for p in filter(None, parts):
            men = Counter(u.kind for c in p for u in m.f.army(c) if u.number != c.number)
            out.append(Squad(tuple(p), p[0].unit.province, strength(p), (), fort_sieges.pull(men + Counter(c.unit.kind for c in p)), fort_sieges.attack(men)))
    return out


def mages(m: Month) -> list[Squad]:
    """The battle mages of each land, in up to `CIRCLES` squads, the best first."""
    here: dict[int, list[tuple[float, Commander]]] = {}
    for c in battle_mages.free(m):
        here.setdefault(c.unit.province, []).append((mage_strength.worth(m, c), c))
    out = []
    for land, some in sorted(here.items()):
        some.sort(key=lambda x: (-x[0], x[1].number))
        size = math.ceil(len(some) / CIRCLES)
        out += [Squad(tuple(c for _, c in part), land, 0.0, tuple(w for w, _ in part), fort_sieges.pull(Counter(c.unit.kind for _, c in part))) for part in (some[i:i + size] for i in range(0, len(some), size))]
    return out


class Campaign:
    def __init__(self, m: Month, ours: list[Squad]):
        self.m, self.ours, v = m, ours, m.view
        lots = recruiting.next_month(m)
        self.raised = {n: sum(unit_strength.worth(k) * many for k, many in lot.items()) / unit_strength.WORTH_OF_GOLD for n, lot in lots.items()}
        self.recruits = {n: (self.raised[n], fort_sieges.pull(lot), fort_sieges.attack(lot)) for n, lot in lots.items()}
        self.go, self.home = Range(m), v.home
        self.dice = random.Random(1000 * m.seed + m.f.turn)
        self.mourned: dict[tuple, float] = {}
        self.gods = next((i for i, s in enumerate(ours) if any(fighting_god.fights(v, c) for c in s.team)), None)          # the squad of our god
        self.guards, self.foes = {}, []
        self.sieges = {n for n in v.mine if m.f.besieges(n)}            # the game calls a land ours while we stand before its fort, but only the fort makes it so
        self.mine = v.mine - self.sieges
        rival = lambda n: (v.holders.get(n) or 0) > 4 and n not in v.mine       # noqa: E731
        self.guards |= {n: 0.0 for n in self.sieges}
        self.shut_in = {n for n, now in v.reports.items() if n not in v.mine and now.fort and now.fort_holder == m.f.nation}      # our forts that he besieges
        marching = {x.number for s in ours for c in s.team for x in m.f.army(c)}
        for n in self.mine:
            self.guards[n] = GUARD * m.f.facts(n)["defence"] + sum(unit_strength.worth(u.kind) for u in m.f.units.values() if u.province == n and u.owner == m.f.nation and not u.rider
                                                                    and u.number not in marching) / unit_strength.WORTH_OF_GOLD
        for n in v.reports:
            if n in v.mine or not win_chances.open_to_us(m, n):
                continue
            foe = win_chances.Foe.of(m, n)
            gold = foe.might / unit_strength.WORTH_OF_GOLD
            seen = bool(v.reports[n].scouted) or n in v.counted
            stays = 0.0 if n in self.shut_in else LOCAL if rival(n) else gold                 # a scout tells of soldiers, never of the province defence (manual, "Scouting and Scrying")
            self.guards[n] = stays
            if rival(n) and seen and gold > stays:
                self.foes.append(Enemy(n, gold - stays, tuple(x for x in v.near(n) if x in v.mine or rival(x))))
        self.tribes = {n for n in self.guards if n not in v.mine and (v.holders.get(n) or 0) <= fight_outcome.INDEPENDENTS}       # lands of independents, who never march
        self.beat_us = {n: row for n in v.reports if rival(n) and (row := m.memory.get("beat us", {}).get(str(n)))}
        lone = lambda n: n in self.beat_us and self.beat_us[n].get("alone") or (now := v.reports[n].scouted) and now.powerful and now.alone      # noqa: E731
        self.giants = {n: fight_outcome.GOD_ALONE * unit_strength.PER_HEALTH / unit_strength.WORTH_OF_GOLD for n in v.reports if rival(n) and lone(n)}      # gods who stand there alone
        self.unseen = self.out_of_sight()
        self.tears = self.tearing()
        worth_of = land_worth.worth(m)
        self.value = {n: worth_of(win_chances.Target(n, 0, 1.0, None, None if n in v.mine else v.holders.get(n), True)) for n in self.guards}
        self.walls = {n: (CAPITAL if n == v.home or self.last_fort(n) else FORT) if v.reports[n].fort else 0 for n in self.guards}
        self.storms = {n: self.storm(n) for n in self.guards if self.walls[n] and n not in self.mine and n not in self.shut_in}
        self.worth, theirs, taken = self.soldiers_worth()
        self.price = m.dials.mourned(1)                 # what a dead one costs: the plan itself misses him next month, so only what he would have won after that
        self.bounty = self.price * theirs / self.worth
        for n in self.guards:                           # what we lose there he wins, and the other way round
            if n in self.mine and any(rival(x) or x in self.sieges for x in v.near(n)) or n in self.sieges or rival(n):
                self.value[n], self.walls[n] = self.value[n] * taken, self.walls[n] * taken
        self.all_of_us = sum(s.gold for s in ours) + mage_strength.aid([w for s in ours for w in s.mages], sum(s.gold for s in ours))
        self.stood: dict[int, float] = {}
        self.pulled: dict[int, float] = {}
        for s in ours:
            self.stood[s.land] = self.stood.get(s.land, 0) + s.gold
            self.pulled[s.land] = self.pulled.get(s.land, 0) + s.pull
        self.left, self.mended = {}, {}
        for n in self.storms:
            self.left[n], self.mended[n] = self.standing_walls(n)
        self.replies = [self.reply() for _ in range(REPLIES)]
        self.known: dict = {}
        self.fallen: dict = {}
        self.armies: dict[tuple[int, ...], tuple[Army, int]] = {}
        self.garrisons: dict[int, win_chances.Foe] = {}
        self.totals: dict[tuple[int, ...], float] = {}          # as long as everybody is there for the same: `share_out` forgets them
        self.studied: dict[tuple[int, int], float] = {}         # that as well
        self.scenes: dict[tuple[int, tuple[int, ...]], Scene] = {}
        self.marches: dict[tuple[int, int, int], float] = {}
        self.aims: dict[int, int] = {}
        self.meant: dict[int, list[int]] = {}                   # the other way round: {land: squads}
        self.away = [self.lost_study(s) for s in ours]
        self.forecasts: dict[tuple[int, tuple[int, ...]], tuple] = {}
        self.hoped: dict[tuple[int, float, tuple[int, ...]], tuple[float, float]] = {}
        self.paces = [self.go.pace(s.team) for s in ours]
        self.options = [self.ways(s) for s in ours]
        self.ways_to = {n: [self.go.routes(n, who) for who in self.paces] for n in self.storms}

    def out_of_sight(self) -> list[tuple[float, list[int], int]]:
        """For each rival beside us: (gold of soldiers whom the graphs count and we do not see, the lands of his that we do not see, how many more he has).
        Where no graph tells, as in the first month, he is taken to be as strong as we are."""
        v, out = self.m.view, []
        for nation in sorted({h for h in v.holders.values() if h > 4 and h != self.m.f.nation and v.treaties.get(h, 0) >= 0}):
            lands = [n for n, h in v.holders.items() if h == nation]
            rows = v.scores.get(nation)
            types = [k for n in lands for k in (v.counted.get(n) or (v.reports[n].scouted.kinds if v.reports[n].scouted else ())) if not game_tables.kind(k).mage]
            types = types or [k for k in all_troops(nation) if game_tables.gold(k) > 0]
            many = [1 / max(1, unit_strength.stake(k)) for k in types]          # the same gold buys more of the cheap ones, so most of an army are those
            each = sum(unit_strength.worth(k) * n for k, n in zip(types, many)) / sum(many) / unit_strength.WORTH_OF_GOLD if types else 0
            seen = sum(e.gold for e in self.foes if e.land in lands)
            hidden = [n for n in lands if not v.reports[n].scouted and n not in v.counted]
            told = rows and rows[-1].army
            if (gold := (rows[-1].army * each if told else sum(s.gold for s in self.ours)) - seen) > LOCAL:
                out.append((gold, hidden, max(0, (rows[-1].provinces if told else len(v.mine)) - len(lands))))
        return out

    def tearing(self) -> float:
        """What the soldiers of the rivals beside us take off walls in a month for each gold piece that they are worth, the same gold in each kind."""
        v = self.m.view
        rivals = {h for h in v.holders.values() if h > 4 and h != self.m.f.nation}
        types = [k for h in rivals for k in all_troops(h) if unit_strength.worth(k) > 0]
        each = [fort_sieges.pull({k: 1}) * unit_strength.WORTH_OF_GOLD / unit_strength.worth(k) for k in types]
        return sum(each) / len(each) if each else 0.0

    def met(self) -> list[Enemy]:
        """Those whom scouts see, and those who beat us, seen or not: these are as strong as what we sent against them, as long as they are still there."""
        v, out = self.m.view, {e.land: e for e in self.foes}
        for n, row in self.beat_us.items():
            if self.dice.random() < learn_from_battles.STILL_THERE ** (self.m.f.turn - row["turn"] - 1) and row["gold"] > (out[n].gold if n in out else 0):
                out[n] = Enemy(n, row["gold"], tuple(x for x in v.near(n) if x in v.mine or v.holders.get(x) == v.holders[n]))
        return list(out.values())

    def hide(self) -> list[Enemy]:
        """The unseen soldiers of each nation, spread by chance over all the lands of his that we do not see: nearly none in one of six, three tenths of
        them or more in one of four, as in 122 attacks that nobody had scouted for (findings.md, "Battles of small wars")."""
        v, out = self.m.view, []
        for gold, lands, farther in self.unseen:
            parts = [self.dice.expovariate(1) * (AT_BORDER if any(x in v.mine for x in v.near(n)) else 1) for n in lands]
            whole = sum(parts) + sum(self.dice.expovariate(1) for _ in range(farther))
            out += [Enemy(n, gold * part / whole, tuple(x for x in v.near(n) if x in v.mine or v.holders.get(x) == v.holders[n])) for n, part in zip(lands, parts)]
        return out

    def lost_study(self, s: Squad) -> float:
        """What a month without their books costs these mages."""
        return sum(game_tables.gold(c.unit.kind, True) for c in s.team) * battle_mages.STUDY / self.m.dials.months if s.mages else 0.0

    def soldiers_worth(self) -> tuple[float, float, float]:
        """What the gold of a soldier of ours counts for, of one of theirs, and how many times its own gold a land counts for that one side takes from the
        other. How a war ends follows from the logarithms of both ratios, army and income (`ARMY_COUNTS`): so each soldier matters more the fewer
        there are on his side, and each land more the poorer the one who loses it. In peace a soldier counts his gold."""
        v = self.m.view
        rivals = {h for n in self.guards if (h := v.holders.get(n) or 0) > 4 and n not in v.mine} | {self.m.f.facts(n)["fort_holder"] for n in self.sieges}
        if not rivals or not self.ours:
            return 1.0, 1.0, 1.0
        income = max(1.0, land_production.income(v))
        theirs = sum(rows[-1].income if (rows := v.scores.get(h)) else income for h in rivals)
        army, against = sum(s.gold for s in self.ours) + income, sum(e.gold for e in self.foes) + sum(gold for gold, *_ in self.unseen) + max(theirs, income / 10)
        each = ARMY_COUNTS * self.m.dials.months * income
        return each / army, each / against, 1 + income / max(theirs, income / 10)

    def last_fort(self, n: int) -> bool:
        """Whether a rival has no other fort than the one in this land, by the graphs."""
        v = self.m.view
        whose = self.m.f.facts(n)["fort_holder"] if n in self.sieges else v.holders.get(n)
        return n not in self.mine and bool(rows := v.scores.get(whose)) and rows[-1].forts == 1

    def storm(self, n: int) -> tuple[float, bool]:
        """(what a rival's fort holds against a storm, whether its walls are down)."""
        m = self.m
        there = [c for c in m.f.commanders if c.unit.province == n]
        return fort_probes.holds(m, n), bool(n in self.sieges and there and sieges.breached(m, there))

    def brought(self, n: int, to: list[int]) -> float:
        """How strong all are together whom these orders bring to this land, in gold of soldiers."""
        some = [s for s, x in zip(self.ours, to) if x == n]
        gold = sum(s.gold for s in some)
        return gold + mage_strength.aid([w for s in some for w in s.mages], gold)

    def storming(self, n: int, to: list[int]) -> float:
        """The same for a storm of the fort there by those who stand before it."""
        some = [s for s, x in zip(self.ours, to) if x == n == s.land]
        return sum(s.storming for s in some) + mage_strength.aid([w for s in some for w in s.mages], sum(s.gold for s in some), storm=True)

    def standing_walls(self, n: int) -> tuple[float, float]:
        """(how much of the walls is left, how much of them the people inside mend in a month beyond what the fort's own men do). We count what we pulled
        and the game says each month in words how damaged they are: where the two differ, somebody inside mends."""
        kept, turn = self.m.memory.setdefault("walls left", {}), self.m.f.turn
        if n not in self.sieges:
            kept.pop(str(n), None)
            return 1.0, 0.0
        then, left, mended = kept.get(str(n), (0, 1.0, 0.0))
        if then != turn:
            self.mended[n] = mended
            left = (left if then == turn - 1 else 1.0) - self.breach(n, self.pulled.get(n, 0))
            before = kept[str(n)][1] if then == turn - 1 else 1.0
            least, most = (0.0, 0.0) if self.storms[n][1] else (before, 1.0) if sieges.mended_faster(self.m, n) else sieges.damage(self.m, n) or (0.05, 1.0)
            told = min(most, max(least, left))
            if then == turn - 1 and least:
                mended = max(0.0, mended + told - left)
            left = told
            kept[str(n)] = turn, left, mended
        return left, mended

    def share_out(self, to: list[int]) -> None:
        """Gives everybody what he is there for in the months after these orders, however far away it is: `aims`, one land or fort for each squad. The most
        worth for its gold comes first, with as few of the nearest as make the most of their gold there. Whoever is left goes where he adds most."""
        gone, months = set(to) - self.mine - set(self.storms), {}
        fighters = [i for i, s in enumerate(self.ours) if s.gold > 0]
        for n in self.guards:
            if n not in self.mine and n not in gone and n not in self.shut_in and self.value.get(n):
                ways = sorted((away, -self.ours[i].gold, i) for i in fighters if (away := self.months(i, to[i], n)) < math.inf)
                if ways:
                    months[n] = [(away, i) for away, _, i in ways]
        used: set[int] = set()

        def best(n: int) -> tuple[float, int, tuple[int, ...]]:
            some, gold, soon, most = [], 0.0, 0.0, (0.0, n, ())
            for away, i in months[n]:
                if i not in used:
                    some.append((away, i))
                    gold += self.ours[i].gold
                    soon += self.ours[i].gold / (away + 1)
                    if n in self.tribes and self.value[n] * soon / gold / gold * (1 + 1e-9) < most[0]:
                        break               # not even if they won for certain and nobody died, and still less with more of them, who are no nearer
                    most = max(most, (self.promise(n, some) / gold, n, tuple(some)), key=lambda x: x[0])
            return most

        offers = [(-worth, n, some) for worth, n, some in map(best, months) if some]
        heapq.heapify(offers)
        groups: dict[int, list[tuple[int, int]]] = {}
        while offers:
            _, n, some = heapq.heappop(offers)
            if any(i in used for _, i in some):
                worth, _, some = best(n)
                if some:
                    heapq.heappush(offers, (-worth, n, some))
                continue
            groups[n] = list(some)
            used |= {i for _, i in some}
        adds = {n: self.promise(n, some) for n, some in groups.items()}
        ways_of: dict[int, list[tuple[int, int]]] = {}
        for n in groups:
            for away, i in months[n]:
                ways_of.setdefault(i, []).append((away, n))
        for i in sorted(set(fighters) - used, key=lambda i: -self.ours[i].gold):
            more, away, n = max(((self.promise(n, groups[n] + [(away, i)]) - adds[n], -away, n) for away, n in ways_of.get(i, ())), default=(0.0, 0, 0))
            if more > 0:
                groups[n].append((-away, i))
                adds[n] += more
        self.mean({i: n for n, some in groups.items() for _, i in some})
        self.mean(self.aims | self.called(to))

    def mean(self, aims: dict[int, int]) -> None:
        """Everybody is there for these from now on, {squad: land}, and whatever was reckoned with others is forgotten."""
        self.aims, self.meant = aims, {}
        for i, n in aims.items():
            self.meant.setdefault(n, []).append(i)
        self.totals.clear()
        self.studied.clear()

    def called(self, to: list[int]) -> dict[int, int]:
        """The mages whom the storms of forts call for, however far away they stand, {squad: fort}: as many of the nearest as add more to a storm than they
        cost, the months on the way there and back and the one there. The fort for which that is most comes first."""
        out: dict[int, int] = {}
        there = {n: some for n, some in self.besiegers(to).items() if any(self.ours[i].gold for _, i in some)}
        while there:
            best = 0.0, 0, ()
            for n, some in there.items():
                without, paid, more = max(self.fall(n, some)), 0.0, ()
                ways = sorted((away, -sum(s.mages), i) for i, s in enumerate(self.ours) if s.mages and i not in out and to[i] not in self.storms
                              and (away := self.months(i, to[i], n)) < math.inf)
                for away, _, i in ways:
                    more += ((1 + away, i),)
                    paid += self.away[i] * (2 * away + 1)
                    best = max(best, (max(self.fall(n, some + more)) - without - paid, n, tuple(i for _, i in more)))
            if best[0] <= 0:
                break
            out |= dict.fromkeys(best[2], best[1])
            del there[best[1]]
        return out

    def months(self, i: int, land: int, goal: int) -> float:
        """How many months this squad needs from this land to the *goal*, through our own lands."""
        if (key := (i, land, goal)) not in self.marches:
            ways = self.go.routes(goal, self.paces[i])
            if land in ways:
                self.marches[key] = ways[land][0]
            else:                                       # a land that he only takes now
                near = self.go.reach(land, self.paces[i], land != self.ours[i].land)
                self.marches[key] = 1 if goal in near else 1 + min((ways[x][0] for x in near if x in ways), default=math.inf)
        return self.marches[key]

    def promise(self, n: int, some: list[tuple[int, int]], alive: dict[int, float] | None = None) -> float:
        """What these squads bring us at a land or fort which each reaches in so many months. A land is divided by the months that it takes, for each his
        own share: who goes for a land two months away could have taken three nearer ones. So every step on the way is worth something, and nobody
        waits for ever."""
        if n in self.storms:
            return max(self.fall(n, tuple((away and away + 1, i) for away, i in some)))            # he leaves next month
        gold = {i: alive[i] if alive else self.ours[i].gold for _, i in some}
        whole = sum(gold.values())
        if whole <= 0:
            return 0.0
        worth, held = self.hope(n, whole, tuple(sorted(i for _, i in some)))
        if worth <= 0 or (worth := worth - self.mourning(n, tuple(i for _, i in some), held)) <= 0:
            return 0.0
        return worth * sum(gold[i] / (away + 1) for away, i in some) / whole

    def besiegers(self, to: list[int]) -> dict[int, tuple[tuple[int, int], ...]]:
        """Who is there for which fort if everybody goes where these orders say: {fort: ((months until he is there, squad), ..)}."""
        return {n: self.before(n, to, [i for i, x in enumerate(to) if x == n]) for n in self.storms}

    def before(self, n: int, to: list[int], here: Iterable[int]) -> tuple[tuple[int, int], ...]:
        """The same for one fort, with who is *here* in its land. Whoever stands before a fort is there for that one, everybody else for the one that
        he is meant for."""
        return tuple([(away, i) for i in sorted({*here, *self.meant.get(n, ())}) if (x := to[i]) == n or x is not None and x not in self.storms
                      if (away := int(n != self.ours[i].land) if x == n else 1 + self.months(i, x, n)) < math.inf])

    def fall(self, n: int, months: tuple[tuple[int, int], ...], sappers: tuple[int, float] | None = None) -> tuple[float, float]:
        """What this fort is worth to us if these squads come to it, each in so many *months*: (if they storm it now, if they storm it in the best later
        month). Whoever stays away counts for nothing: if he counted as coming next month, every month would say that waiting is as good as going.
        Soldiers pull at the walls from the month in which they arrive, the others and the mages are there for the storm. A month is
        counted in parts, so that whoever pulls at all brings the storm nearer. *sappers* are more to be raised: (months until they are there, what they pull)."""
        key = n, tuple(sorted(months)), sappers
        if key not in self.fallen:
            self.fallen[key] = self._fall(n, [(away, self.ours[i]) for away, i in months], sappers)
        return self.fallen[key]

    def _fall(self, n: int, months: list[tuple[int, Squad]], sappers: tuple[int, float] | None) -> tuple[float, float]:
        holds, down = self.storms[n]
        left, whole, now, later, due = self.left[n], self.value[n] + self.walls[n], 0.0, 0.0, 0.0
        for t in range(LONGEST + 1):
            gold, storming = (sum(getattr(s, what) for away, s in months if away <= t)
                              for what in ("gold", "storming"))
            if left <= 0 and gold and (t or down):
                circle = [s for away, s in months if away <= t and s.mages]
                aid = mage_strength.aid([w for s in circle for w in s.mages], gold, storm=True)
                p = fort_sieges.odds(storming + aid, holds, self.m.memory.get("stormed in vain", {}).get(str(n), ()))
                worth = p * whole - (p * STORM_WON + (1 - p) * STORM_LOST) * gold * self.price
                worth -= (p * battle_mages.IN_STORM.fall_if_won + (1 - p) * battle_mages.IN_STORM.fall_if_lost) * sum(game_tables.gold(c.unit.kind, True) for s in circle for c in s.team)
                if n not in self.sieges:
                    worth *= win(gold + aid, self.after.get(n, 0) + self.guards[n], ATTACKS)
                if t:
                    later = max(later, worth * self.m.dials.patience ** max(1, due or t))
                else:
                    now = max(0.0, worth)
                due = 0.0
                if t >= self.m.dials.months:
                    break
            pull = sum(s.pull for away, s in months if away <= t + 1) * any(s.gold for away, s in months if away <= t + 1)
            if sappers and sappers[0] <= t:
                pull += sappers[1]
            taken = self.breach(n, pull)
            if 0 < left <= taken:
                due = t + left / taken
            left -= taken
        return now, later

    def worth_of_sappers(self, to: list[int]) -> dict[int, list[float]]:
        """For each land that can raise soldiers what one point of pulling at the walls is worth, of the first, second.. `sieges.PULLS` that are bought there,
        for the fort where they do most."""
        out: dict[int, list[float]] = {}
        for n, some in self.besiegers(to).items():
            for x in self.mine:
                if (months := 1 + self.ways_to[n][0].get(x, (99,))[0]) <= self.m.dials.months + 1:
                    worths = [max(self.fall(n, some, (months, i * sieges.PULLS))) for i in range(STEPS + 1)]
                    if worths[-1] - worths[0] > sum(out.get(x, ())) * sieges.PULLS:
                        out[x] = [max(0.0, more - less) / sieges.PULLS for less, more in zip(worths, worths[1:])]
        return out

    def storms_now(self, n: int, to: list[int]) -> bool:
        now, later = self.fall(n, self.besiegers(to)[n])
        return now > later

    def breach(self, n: int, pull: float) -> float:
        """How much of the walls falls in a month to those who pull so much. The fort's own men and whoever is inside mend them, so that few soldiers do nothing."""
        fort = self.m.view.reports[n].fort
        return min(1.0, max(0.0, (pull - fort_sieges.mending(fort)) / fort_types.kind(fort).walls - self.mended.get(n, 0)))

    def prize(self, n: int, gold: float) -> float:
        """What winning the battle in this land brings an army of so much, in one month. Of a rival's fort only the open land: the rest is in `fall`."""
        if not self.walls[n]:
            return self.value[n]
        if n in self.shut_in:               # whoever beats the besiegers has the whole land again, and its fort does not fall
            return self.value[n] + self.fort_lost(n, self.after.get(n, 0))
        open_land = self.value[n] * BEFORE_WALLS / self.m.dials.months
        return open_land + self.fort_lost(n, gold) if n in self.mine else open_land

    def fort_lost(self, n: int, gold: float) -> float:
        """What a siege of our fort by so many of his costs us: the fort, if its walls fall before we drive him off. Until then it is a siege of so many
        months in which all our armies may come."""
        if not (taken := self.breach(n, gold * self.tears)):
            return 0.0
        months = math.ceil(1 / taken)
        relieved = win(self.all_of_us, gold, ATTACKS) if months > 1 else 0.0
        return (self.value[n] + self.walls[n]) * (1 - relieved) * self.m.dials.patience ** (months - 1)

    def ways(self, s: Squad) -> list[int]:
        near = self.go.near(list(s.team))
        return [s.land] + [n for n in near if n != s.land and (n in self.m.view.mine or self.value.get(n))]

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
        for e in [*self.met(), *self.hide()]:
            siege = self.besieges(e.land)               # besiegers attack nobody else. Before our forts 7 of 1,617 left without a battle, before others' 138 of 644
            pulls = {} if siege else self.pulls(e)
            to = self.dice.choices([e.land, *pulls], [1, *pulls.values()])[0]
            theirs = [n for n in e.reach if n not in mine]
            if to == e.land and theirs and e.land not in self.shut_in and (siege or not self.m.view.reports[e.land].fort) and self.dice.random() < SHIFTS:
                to = self.dice.choice(theirs)
            where = comes if to in mine else stands
            where[to] = where.get(to, 0) + e.gold * off.get(e.land, 1)
        return comes, stands, off

    def besieges(self, n: int) -> bool:
        """Whether the rival who stands in this land has a fort before him, ours or somebody else's."""
        now = self.m.view.reports[n]
        return n in self.shut_in or bool(now.scouted and now.scouted.besieging)

    def killed(self, land: int, foe: float, us: float, p: float) -> float:
        """How much of the enemy there dies on average if we win with the chance *p*. Beaten armies kill some of those who beat them, but whoever stands
        alone is dead or well again the month after."""
        return p * min(foe, self.giants[land]) if land in self.giants else (1 - left(foe, us, 1 - p)) * foe

    def month(self, land: int, gold: float, aid: float = 0) -> tuple[float, float, float]:
        """(worth of what happens in this land with so much of ours there, how much of ours is left, how likely it is ours), over all replies."""
        key = land, round(gold), round(aid)
        if key in self.known:
            return self.known[key]
        mine, guard, worth, alive, held = land in self.mine, self.guards.get(land, 0), 0.0, 0.0, 0.0
        for comes, stands, off in self.replies:
            if mine:
                foe, us = comes.get(land, 0), gold + aid + guard
            elif gold:
                foe, us = comes.get(land, 0) if land in self.sieges else stands.get(land, 0) + guard * off[land], gold + aid
            else:
                continue
            if land in self.shut_in and not foe:        # nobody knows of anybody there, so marching out wins nothing that the walls don't give
                alive, held = alive + gold, held + 1
                continue
            p = win(us, foe, 0.0 if mine or land in self.sieges else ATTACKS) if foe else 1.0
            share = left(us, foe, p) if foe else 1.0
            worth += p * self.prize(land, gold) if not mine else -(1 - p) * self.prize(land, foe)
            held += p
            alive += share * gold
            worth -= (1 - share) * gold * self.price - self.killed(land, foe, us, p) * self.bounty if foe else 0
        n = len(self.replies)
        self.known[key] = worth / n, alive / n, held / n
        return self.known[key]

    def army(self, who: tuple[int, ...]) -> tuple[Army, int]:
        """These squads as a forecast sees them, and how many men they are."""
        if who not in self.armies:
            team = [c for i in who for c in self.ours[i].team]
            self.armies[who] = Army.of(self.m.view, team), unit_strength.men(self.m.view, team)
        return self.armies[who]

    def foe(self, land: int) -> win_chances.Foe:
        if land not in self.garrisons:
            self.garrisons[land] = win_chances.Foe.of(self.m, land)
        return self.garrisons[land]

    def against_tribes(self, land: int, who: tuple[int, ...], aid: float = 0) -> tuple[float, float, float]:
        """The same against independents, who never march: there a forecast knows their kinds, see `win_chances.FORECAST`."""
        key = land, who, round(aid)
        if key not in self.known:
            m, team = self.m, [c for i in who for c in self.ours[i].team]
            (army, men), gold = self.army(who), sum(self.ours[i].gold for i in who)
            t = win_chances.against(m, army, self.foe(land))
            odds = t.odds * (1 + aid / max(gold, mage_strength.LEAST)) / m.caution / win_chances.care(m, t)
            p, lost = t.curve.chance(odds, False, men), t.curve.losses(odds, False, men)
            worth = p * self.value[land] - lost * gold * self.price - god_life.mourning(m, team, land, p)
            self.known[key] = worth, (1 - lost) * gold, p
        return self.known[key]

    def mourning(self, land: int, who: tuple[int, ...], held: float) -> float:
        """What our god's life costs on average if he is one of them, in a fight that they win with the chance *held*, now or in a later month."""
        if self.gods not in who:
            return 0.0
        if (key := (land, tuple(sorted(who)), round(held, 2))) not in self.mourned:
            team = [c for i in who for c in self.ours[i].team]
            if land in self.tribes:
                self.mourned[key] = god_life.mourning(self.m, team, land, held)
            else:
                god = next(c for c in team if fighting_god.fights(self.m.view, c))
                alone = self.month(land, unit_strength.army(self.m.view, [god]) / unit_strength.WORTH_OF_GOLD)[2]
                self.mourned[key] = god_life.staked(self.m, god, team, alone, held)
        return self.mourned[key]

    def breaks_out(self, land: int, here: tuple[int, ...]) -> bool:
        """Whether these squads, all who are at a fort of ours, fight its besiegers: when others come to relieve it, or when that is worth more than to stay behind
        the walls."""
        who = tuple(i for i in here if not self.ours[i].mages)
        if not who:
            return False
        if any(self.ours[i].land != land for i in who):
            return True
        gold = sum(self.ours[i].gold for i in who)
        aid = mage_strength.aid([w for i in here for w in self.ours[i].mages], gold) + CAPTAIN * sum(len(self.ours[i].team) for i in who)
        worth, _, held = self.month(land, gold, aid)
        return worth > self.mourning(land, who, held)

    def total(self, to: list[int]) -> float:
        """What these orders bring, now and next month."""
        if (key := tuple(to)) not in self.totals:
            new = self.weigh(to)
            self.totals[key] = -math.inf if new.barred else new.sure - LATER * sum(new.risks.values()) + sum(new.later.values())
        return self.totals[key]

    def weigh(self, to: list[int]) -> Weighed:
        """Only what is not the same as in the orders that we hold, `held`, is reckoned anew."""
        old, ours = self.held, self.ours
        moved = [i for i, (x, y) in enumerate(zip(old.to, to)) if x != y]
        new = Weighed(to, old.at.copy(), old.scenes.copy(), old.sure, old.barred.copy(), old.ready, old.risks, old.later)
        for i in moved:
            if ours[i].mages:
                new.sure += (0.0 if old.to[i] is None else self.study(i, old.to[i])) - self.study(i, to[i])
        helped, goals = {}, set()
        for n in {x for i in moved for x in (old.to[i], to[i])} - {None}:
            before = old.at.get(n, ())
            here = tuple(sorted([i for i in {*before, *moved} if to[i] == n]))
            goals.add(n)
            goals.update([self.aims[i] for i in {*before, *here} if i in self.aims])
            was, now = old.scenes.get(n) or self.scene(n, ()), self.scene(n, here)
            new.at[n], new.scenes[n] = here, now
            new.barred.discard(n)
            if now.worth == -math.inf:
                new.barred.add(n)
            new.sure += (0.0 if n in new.barred else now.worth) - (0.0 if n in old.barred else was.worth)
            if more := now.stands - was.stands:
                for x in self.helps(n):
                    helped[x] = helped.get(x, 0) + more * (1 + (x == n))        # whoever stands there, and could come from there
        if new.barred:
            return new
        if helped:
            new.ready = old.ready | {n: old.ready[n] + more for n, more in helped.items()}
            new.risks = old.risks | {n: self.threatened(n, new.ready[n]) for n in helped}
        new.later = old.later | {n: self.later(n, to, new.scenes) for n in goals if n in self.meant and n not in self.storms}
        new.later |= {n: max(self.fall(n, some)) if (some := self.before(n, to, new.at.get(n, ()))) else 0.0 for n in goals if n in self.storms}
        return new

    def hold(self, to: list[int]) -> None:
        """Weigh other orders from now on by what differs from these."""
        if to != self.held.to:
            new = self.weigh(to)
            self.held = new if not new.barred else self.nobody()

    def study(self, i: int, n: int) -> float:
        """What it costs these mages to go to this land, or to stay there."""
        if (i, n) not in self.studied:
            reads, goal = battle_mages.studies(self.m, n), self.aims.get(i)
            ahead = self.months(i, n, goal) if goal and n not in self.storms else math.inf             # the way that is left costs the same study now or later
            self.studied[i, n] = self.away[i] * ((n != self.ours[i].land or not reads) + (ahead if ahead < math.inf else self.m.dials.patience * (not reads)))
        return self.studied[i, n]

    def scene(self, n: int, here: tuple[int, ...]) -> Scene:
        """What happens in this land if these squads and nobody else are there."""
        if (n, here) not in self.scenes:
            worth, alive, aid = self.fought(n, here) if here else (self.month(n, 0)[0] if n in self.mine else 0.0, 0.0, 0.0)
            stands = alive + (self.raised.get(n, 0) if n in self.mine else 0)
            self.scenes[n, here] = Scene(worth, stands, stands + aid, sum(self.ours[i].gold for i in here if not self.ours[i].mages), any(not self.ours[i].mages for i in here))
        return self.scenes[n, here]

    def fought(self, n: int, here: tuple[int, ...]) -> tuple[float, float, float]:
        """(what that is worth, how much of them is left, how much stronger mages make them)."""
        who, v = tuple(i for i in here if not self.ours[i].mages), self.m.view
        gold = sum(self.ours[i].gold for i in who)
        circle = [i for i in here if self.ours[i].mages]
        aid = mage_strength.aid([w for i in circle for w in self.ours[i].mages], gold + (self.guards[n] if n in self.mine else 0)) if circle else 0
        if n in self.sieges and not gold:
            return 0.0, 0.0, aid
        if n in self.shut_in and not self.breaks_out(n, here):
            if any(self.ours[i].land != n for i in here):
                return -math.inf, 0.0, aid      # nobody comes to a siege without soldiers
            return 0.0, gold, aid               # behind our walls nobody has to fight
        if n not in v.mine and not gold:
            return -math.inf, 0.0, aid          # mages alone attack nobody
        worth, alive, held = self.against_tribes(n, who, aid) if n in self.tribes else self.month(n, gold, aid + CAPTAIN * sum(len(self.ours[i].team) for i in who))
        if n not in self.tribes and who:
            worth -= self.mourning(n, who, held)
        if circle:                              # mages die with a beaten army and hardly ever behind one that wins
            worth -= (1 - held) * MAGES_BEATEN * sum(self.away[i] for i in circle) * self.m.dials.months / battle_mages.STUDY
        return worth, alive, aid

    def threatened(self, n: int, ready: float) -> float:
        """What we lose next month in a land of ours that somebody may come to, if so much of ours is there or could come, half of each."""
        stake, gold = self.threat[n]
        return stake * (1 - win(ready / 2 + self.guards[n], gold))

    def nobody(self) -> Weighed:
        """Nobody is anywhere: only recruits and the guards of our lands."""
        empty = {n: self.scene(n, ()) for n in self.mine}
        ready = dict.fromkeys(self.threat, 0.0)
        for n, scene in empty.items():
            for x in self.helps(n):
                ready[x] += scene.stands * (1 + (x == n))
        return Weighed([None] * len(self.ours), {}, empty, sum(scene.worth for scene in empty.values()), set(), ready, {n: self.threatened(n, many) for n, many in ready.items()}, {})

    def helps(self, n: int) -> list[int]:
        """Which of the lands that somebody may come to are in reach of whoever stands here."""
        if n not in self.helped:
            self.helped[n] = [x for x in {n, *self.m.view.near(n)} if x in self.threat]
        return self.helped[n]

    def later(self, n: int, to: list[int], scenes: dict[int, Scene]) -> float:
        """What those who are meant for this land and leave these orders alive bring there in a later month. A land attacked now is not there for later.
        Forts have their own reckoning, `fall`."""
        some: list[tuple[int, int]] = []
        alive: dict[int, float] = {}
        if n in scenes and scenes[n].fighters:
            return 0.0
        for i in self.meant[n]:
            x = to[i]
            if x is not None and x not in self.storms and (gold := scenes[x].gold) and (away := self.months(i, x, n)) < math.inf:
                alive[i] = scenes[x].with_mages * self.ours[i].gold / gold          # their mages go with them
                some.append((away, i))
        return self.promise(n, some, alive) if some else 0.0

    def hope(self, land: int, gold: float, who: tuple[int, ...]) -> tuple[float, float]:
        """(what these squads would win in this land in a later month if they are worth so much then, less their dead, how likely it is ours then). It is
        the forecast of this month, with their own soldiers: if a later attack looks better than the same one now, everybody waits for ever."""
        gold = float(f"{gold:.2g}")                     # a few sizes for each land, so that most of them are known already
        key = land, gold, who
        if key not in self.hoped:
            m = self.m
            if land not in self.tribes:
                worth, _, p = self.month(land, gold)
            else:
                if (land, who) not in self.forecasts:
                    army, men = self.army(who)
                    t = win_chances.against(m, army, self.foe(land))
                    self.forecasts[land, who] = t.odds / m.caution / win_chances.care(m, t), men, t.curve
                odds, men, curve = self.forecasts[land, who]
                share = gold / sum(self.ours[i].gold for i in who)
                men = max(1, round(men * share))
                p = curve.chance(odds * share, False, men)
                worth = p * self.value[land] - curve.losses(odds * share, False, men) * gold * self.price
            self.hoped[key] = worth, p
        return self.hoped[key]

    def beginnings(self) -> list[list[int]]:
        out = [[s.land for s in self.ours]]
        for n, ways in self.ways_to.items():
            steps = [way.get(s.land, (99, 0)) for way, s in zip(ways, self.ours)]
            for far in sorted({months for months, _ in steps if 0 < months < 99}):
                for fighters in (False, True):              # with the mages or without
                    out.append([step if 0 < months <= far and step in options and not (fighters and s.mages) else s.land
                                for (months, step), s, options in zip(steps, self.ours, self.options)])
        return out

    def best(self) -> list[int]:
        """Improved squad by squad until nothing helps. Those of one army may also go together. It begins with nobody moving or, if that is worth more, with
        all who are near enough on the way to one of the forts: a siege by one squad alone is worth nothing."""
        self.after: dict[int, float] = {}               # what stands in each land of theirs, on average
        for _, stands, _ in self.replies:
            for n, g in stands.items():
                self.after[n] = self.after.get(n, 0) + g / len(self.replies)
        came: dict[int, list[float]] = {}
        for comes, *_ in self.replies:
            for n, gold in comes.items():
                came.setdefault(n, []).append(gold)
        strong = {n: sum(some) / len(some) for n, some in came.items() if n in self.mine}
        self.threat = {n: (len(came[n]) / len(self.replies) * self.prize(n, gold), gold) for n, gold in strong.items()}      # what we lose there to whoever comes, as often as he does, and how strong he is
        self.helped: dict[int, list[int]] = {}
        together: dict[int, list[int]] = {}
        for i, s in enumerate(self.ours):
            if s.mages:
                continue
            together.setdefault(s.land, []).append(i)
        groups = [[i] for i in range(len(self.ours))] + [g for g in together.values() if len(g) > 1]
        groups += [g[:n] for g in together.values() for n in range(2, len(g))]
        circles = {land: [i for i, s in enumerate(self.ours) if s.mages and s.land == land] for land in {s.land for s in self.ours if s.mages}}
        some = [[i] for c in circles.values() for i in c] + [c for c in circles.values() if len(c) > 1]
        groups += some[len(some) - sum(len(c) > 1 for c in circles.values()):] + [[*g, *c] for g in groups[:] if not any(self.ours[i].mages for i in g) for c in some]
        towards, to = self.towards(), [s.land for s in self.ours]
        for _ in range(2):                              # what everybody is there for later follows from where he goes now, and the other way round
            self.share_out(to)
            self.held = self.nobody()
            self.hold(to)
            steps = {i: step for i, n in self.aims.items() if (step := self.go.routes(n, self.paces[i]).get(self.ours[i].land, (0, 0))[1]) in self.options[i]}
            marching: dict[tuple[int, bool | None], dict[int, int]] = {}
            for i, step in steps.items():
                for who in (None, bool(self.ours[i].mages)):                # all who go there, and the mages by themselves
                    marching.setdefault((self.aims[i], who), {})[i] = step
            to = self.climb(max([to, [steps.get(i, x) for i, x in enumerate(to)], *self.beginnings()], key=self.total), groups, [*towards, *marching.values()])
        return to

    def climb(self, to: list[int], groups: list[list[int]], together: list[dict[int, int]]) -> list[int]:
        """Changes orders as long as that helps: of one group at a time, and of all who march together."""
        most, better = self.total(to), True
        self.hold(to)
        ways = [set.intersection(*(set(self.options[i]) for i in group)) for group in groups]
        while better:
            better = False
            for group, lands in zip(groups, ways):
                for n in lands:
                    if any([to[i] != n for i in group]):
                        tried = to.copy()
                        for i in group:
                            tried[i] = n
                        if (worth := self.total(tried)) > most + 1:
                            to, most, better = tried, worth, True
                            self.hold(to)
            for steps in together:                      # half of the mages before a fort are worth nothing, so they are tried together
                tried = [steps.get(i, x) for i, x in enumerate(to)]
                if tried != to and (worth := self.total(tried)) > most + 1:
                    to, most, better = tried, worth, True
                    self.hold(to)
        return to

    def towards(self) -> list[dict[int, int]]:
        """One step towards each fort for all mages together, for those of each land, and for whoever is in one land: {squad: land}."""
        out = []
        for n, ways in self.ways_to.items():
            steps = {i: step for i, (way, s) in enumerate(zip(ways, self.ours))
                     for step in [n if s.land == n else way.get(s.land, (99, 0))[1]] if step in self.options[i]}
            circles = [i for i in steps if self.ours[i].mages]
            lands = {self.ours[i].land for i in steps}
            groups = [circles, *([i for i in some if self.ours[i].land == x] for x in lands for some in (circles, steps))]
            out += [{i: steps[i] for i in some} for some in groups if some]
        return out


@choose_attacks.WAR.version("campaign")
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
    lot += mages(m)
    goals: dict[tuple[int, int], list[Commander]] = {}
    plan = Campaign(m, lot)
    m.soldier_worth = m.memory["soldier worth"] = round(plan.worth, 2)
    orders = plan.best()
    m.worth = plan.total(orders)
    m.memory["sappers"] = {str(n): [round(x, 1) for x in worths] for n, worths in plan.worth_of_sappers(orders).items()}      # for `raise_soldiers`
    for s, n in zip(lot, orders):
        goals.setdefault((n, s.land), []).extend(s.team)
    m.memory["brought"] = {str(n): {"turn": v.orders.turn, "gold": gold} for n in set(orders) - v.mine if (gold := plan.brought(n, orders))}      # for what a defeat teaches
    for (n, here), team in goals.items():
        if here in v.mine:
            goals[n, here] = merge_armies.join(m, team)
    casters, m.casters = m.casters or {}, {}            # the plan has said who goes along
    besieging = []
    men = {n for (n, _), team in goals.items() if any(m.f.army(c) for c in team)}          # where soldiers will be, from whichever land they come
    for (n, here), team in goals.items():
        circle, team = [c for c in team if c.number in casters], [c for c in team if c.number not in casters]
        if n == here and n in plan.sieges:
            besieging.append((team, circle))
        elif n == here and n in plan.shut_in:
            if plan.breaks_out(n, tuple(i for i, x in enumerate(orders) if x == n)):
                for c in team:
                    army_moves.arrange(m, c, n, men=n in men)
                battle_mages.prepare(m, circle, team, n)
                m.all(team + circle, "break siege")
            else:
                m.all(team, "defend")
        elif n in v.mine:
            for c in team:
                army_moves.arrange(m, c, men=n in men)
            if n != here:
                m.all(team + circle, "move", to=n)
            else:
                m.all(team, "patrol" if v.reports[here].fort else "defend")
            if circle and (n != here or not battle_mages.studies(m, here)):
                battle_mages.prepare(m, circle, team, n)
                m.moved |= {c.number for c in circle if n == here and any(s.land == here and not s.mages for s in lot)}
        elif team:
            army_moves.attack(m, team, n, n in men) if any(m.f.army(c) or fighting_god.fights(v, c) for c in team) else army_moves.slip(m, team, n)
    for (n, here), team in goals.items():
        circle = [c for c in team if c.number in casters]
        if n not in v.mine and n != here and circle:
            battle_mages.prepare(m, circle, [c for (x, _), some in goals.items() if x == n for c in some if c.number not in casters], n)
            m.all(circle, "move", to=n)
    m.casters = {k: c for k, c in casters.items() if k not in m.moved}
    for team, circle in besieging:
        here = (team + circle)[0].unit.province
        for c in team:
            army_moves.arrange(m, c, men=here in men)
        if team and circle:
            battle_mages.prepare(m, circle, team, here)
        if team and plan.storms[here][1] and not fort_probes.FORT_PROBES(m, team) and plan.storms_now(here, orders):
            fort_probes.goes_in(m, here)
            m.memory["brought"][str(here)] = {"turn": v.orders.turn, "gold": plan.storming(here, orders)}
            m.all(team + circle, "storm")
        else:
            m.all([c for c in team + circle if c.number not in m.moved], "defend")
    m.casters = {}
    m.mark("plan")
