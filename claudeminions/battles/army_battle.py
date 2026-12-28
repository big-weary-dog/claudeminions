"""An army against an army, played out some hundred times at once: how often the first one wins, and what it loses.

    ours = lined_up([Leader(34)], [Squad({40: 30}, 2)])
    told = battle(ours, lined_up([Leader(34)], [Squad({18: 40}, 2, order="none")], garrison=True))
    chance(told.win, KNOWN(...).win)            # together with today's forecast: better than either

There is no field. A squad is a front so wide and so deep, somewhere ahead and somewhere across, and three things decide the fight: who gets at whom, by
places, speed, orders and the room on a front; how fast two kinds wear each other down (pair_rates.py, so the blows are those of square_matchup.py);
and who runs (docs/dominions/battle-rules.md, "Morale and rout"). `Tuning` holds the few numbers that no rule gives. Every question gets the
same dice, so two armies are compared under the same luck.
"""
from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache
from typing import NamedTuple

import numpy as np

from ..dominions import game_tables
from . import quick_battle, squad_morale
from .fighter import Fighter, fighter
from .pair_rates import CROWDS, FALLS, FIRST_TIRED, RESTED, ROUNDS, SECOND_TIRED, WOUNDS, health, pair_rates
from .square_matchup import _pool

PLAYS, LONGEST = 40, 40                         # log loss on real attacks and mixed staged armies with 20, 40 and 100 plays: 0.197 0.590, 0.190 0.581, 0.189 0.576
WEIGHTS = 0.521, 0.362, -0.036                  # of this and of today's forecast, on their log odds, and a constant: 1,552 attacks and 2,400 staged fights
SURE = 0.01                                     # no chance is nearer to 0 or 1
CROWDING = np.log([b / a for a, b in CROWDS])   # their squares to one of ours
LINE, MIDDLE = 26, 25                           # ahead of the edge, where a squad placed at 0 stands, less 2; and across
ALONG = 2                                       # squares across count half: people walk both ways at once
AT_ONCE = 200                                   # squares a round for whoever flies in
NOBODY = 1e6
QUARTER, HALF = 0.25, 0.5                       # of its health: an army runs in the second round that it starts under a quarter
LIMIT = 14                                      # what morale and dice have to reach


@dataclass(frozen=True)
class Tuning:
    """What no rule gives. Chosen on staged fights."""
    front: float = 4                            # squares of a front more than its width that can be struck at first,
    around: float = 2                           # and more for every round and side as the others come round
    edge: float = 1.3                           # up to all sides, times this
    abreast: float = 1                          # squares of a squad more than its width that can strike at first, and more for every round and side
    busy: float = 0.6                           # share of those in front who strike in a round
    reach: float = 2                            # how far those without room look for others
    hop: float = 19                             # and flyers
    among: float = 0.6                          # a leader is struck at like so many squares of the squad he stands with
    behind: float = 0.21                        # and ours, who stay behind their men
    beset: float = 1.5                          # squares that can strike at one leader
    dive: float = 8                             # and of flyers who come down on him
    ring: float = 2                             # sides of a squad open to flyers
    lure: float = 8                             # a landed flyer takes a leader for so many squares of men,
    near: float = 6                             # and what is so far away for a third
    leap: float = 10                            # how much rather he goes for a leader when he finds no room
    graze: float = 0.1                          # share of the arrows that wound without killing


TUNING = Tuning()


class Troop(NamedTuple):
    """Soldiers of one type in one squad, or a leader."""
    kind: int
    count: float
    ahead: float = 0                            # as in the orders: how far before the middle of the own side, and how far across
    across: float = 0
    order: str = "attack"                       # as order_codes.py calls them; "none" for independents
    target: str = "closest"
    squad: int = 0                              # troops with the same number share a front
    leader: int = 0                             # which of the leaders, by their order in the list, it follows
    morale: float = 10                          # squad_morale.py knows
    formation: str = "line"
    chief: bool = False
    one: Fighter | None = None                  # as he is with his buffs; None as in the game's tables. His arrows go by *kind*

    @property
    def body(self) -> Fighter:
        return self.one or fighter(self.kind)


class Told(NamedTuple):
    win: float                                  # share of the plays that the first army wins
    rounds: float
    gold: float                                 # of its dead soldiers, on average
    captain: float                              # share of the plays in which one of its leaders falls


class Leader(NamedTuple):
    kind: int
    ahead: float = -10
    across: float = 0


class Squad(NamedTuple):
    men: Mapping[int, float]
    ahead: float = 0
    across: float = 0
    order: str = "attack"
    formation: str = "line"
    target: str = "closest"


def lined_up(leaders: Sequence[Leader], squads: Sequence[Squad], garrison: bool = False, ground: int = 1, own_ground: int = 0) -> list[Troop]:
    """The troops of an army. Squads take turns among our leaders; in a garrison each follows the leader nearest across. *ground* is what the place adds to
    the morale of the men, as squad_morale.py has it, *own_ground* to that of the leaders."""
    out = [Troop(c.kind, 1, c.ahead, c.across, "stay", morale=squad_morale.alone(c.kind, own_ground), chief=True) for c in leaders]
    after = [min(range(len(leaders)), key=lambda i: abs(leaders[i].across - s.across)) if garrison else j % len(leaders) for j, s in enumerate(squads)]
    for j, (s, own) in enumerate(zip(squads, after)):
        heart = squad_morale.morale(s.men, leaders[own].kind, after.count(own), s.formation, garrison=garrison, ground=ground)
        out += [Troop(k, n, s.ahead, s.across, s.order, s.target, j, own, heart, s.formation) for k, n in s.men.items()]
    return out


def chance(played: float, todays: float, plays: int = PLAYS) -> float:
    """The chance to win, from the share of plays won and from what today's forecast says (`KNOWN`)."""
    logs = [math.log(p / (1 - p)) for p in (min(1 - SURE, max(SURE, x)) for x in ((played * plays + 0.5) / (plays + 1), todays))]
    return 1 / (1 + math.exp(-(WEIGHTS[0] * logs[0] + WEIGHTS[1] * logs[1] + WEIGHTS[2])))


class _Dice:
    def __init__(self, seed: int):
        dice = np.random.default_rng(seed)
        self.pools = [dice.standard_normal(1 << 17), dice.random(1 << 17), _pool()[1]]
        self.at = [0, 0, 0]

    def _take(self, sort: int, shape: tuple[int, ...]) -> np.ndarray:
        n = int(np.prod(shape))
        self.at[sort] = at = (self.at[sort] + n) % ((1 << 17) - n)
        return self.pools[sort][at:at + n].reshape(shape)

    def normal(self, *shape: int) -> np.ndarray:
        return self._take(0, shape)

    def chance(self, *shape: int) -> np.ndarray:
        return self._take(1, shape)

    def gap(self, *shape: int) -> np.ndarray:
        return self._take(2, shape)


def _in_turn(s: _Army, by_first: np.ndarray) -> np.ndarray:
    """[play, first, second] as this side sees it: [play, own, foe]."""
    return by_first.transpose(0, 2, 1) if s.second else by_first


def _at(by_foe: np.ndarray, which: np.ndarray) -> np.ndarray:
    return np.take_along_axis(by_foe, which[..., None], 2)[..., 0]


class _Army:
    """One side: what never changes by troop, what does by [play, troop]."""

    def __init__(self, row: Sequence[Troop], second: bool, plays: int):
        self.row, self.second, self.bodies = row, second, [t.body for t in row]
        many, facts = len(row), [quick_battle._facts(t.kind) for t in row]
        each = lambda values, sort=float: np.array(list(values), sort)
        self.count = each(t.count for t in row)
        self.fits, self.health = each(b.fits for b in self.bodies), each(map(health, self.bodies))
        self.pace = each(f.pace for f in facts)
        self.calm, self.chief, self.wings = each((f.calm for f in facts), bool), each((t.chief for t in row), bool), each((b.flies for b in self.bodies), bool)
        self.flies = each((b.flies and not t.chief and (t.order.startswith("fly") or t.order in ("attack", "none") and t.formation != "line") for b, t in zip(self.bodies, row)), bool)
        self.waits = each(2 * (t.order.startswith("hold") and not b.skirmishes) for b, t in zip(self.bodies, row))
        self.bow = [quick_battle._bow(t.kind) for t in row]
        self.range = each(b[1] for b in self.bow)
        self.boxed = each((t.formation not in ("line", "sparse line", "double line") for t in row), bool)
        self.ranks = each(2 if t.formation == "double line" else 1 for t in row)
        self.leader = each((t.leader for t in row), int)
        self.number = np.cumsum(self.chief) - 1                 # a leader's place among the leaders
        ids: dict = {}
        self.squad = each((ids.setdefault(("chief", i) if t.chief else t.squad, len(ids)) for i, t in enumerate(row)), int)
        self.squads = len(ids)
        self.member = np.eye(self.squads)[self.squad]           # [troop, squad]
        self.squad_count = self.count @ self.member
        first = [int(np.flatnonzero(self.squad == q)[0]) for q in range(self.squads)]
        self.squad_morale = each(row[i].morale for i in first)
        self.squad_calm = each((self.calm[self.squad == q].all() for q in range(self.squads)), bool)
        self.whole = (self.count * self.health).sum()

        fresh = lambda value, sort=float: np.full((plays, many), value, sort)
        self.men, self.up = np.tile(self.count, (plays, 1)), fresh(True, bool)
        way = -1 if second else 1
        self.x = np.tile(each((100 - LINE + 2 if second else LINE - 2) + way * t.ahead for t in row), (plays, 1))
        self.y = np.tile(each(MIDDLE + way * t.across for t in row), (plays, 1))
        shoots = lambda t: t.order.startswith("fire") or t.order == "hold and fire" or second and t.order == "none"
        self.shots = np.tile(each(f.volleys if shoots(t) else 0 for f, t in zip(facts, row)), (plays, 1))
        self.landed, self.prey = fresh(False, bool), fresh(-1, int)
        self.touch, self.begun = fresh(0), fresh(0)             # rounds in contact; how much of the first blows, lances too, is struck
        self.wounds = fresh(0)                                  # that a man in front carries
        self.low = np.zeros(plays, bool)

    def line_up(self) -> None:
        self.on = self.up & (self.men > 0)
        self.squares = np.ceil(np.where(self.on, self.men, 0) / self.fits)
        all_ = np.maximum(self.squares @ self.member @ self.member.T, 1)
        self.share = self.squares / all_
        box = np.where(all_ <= 36, np.ceil(np.sqrt(all_)), np.ceil(all_ / 6))
        self.wide = np.where(self.boxed, box, np.minimum(50, np.ceil(all_ / self.ranks)))
        self.deep = np.ceil(all_ / self.wide)
        self.hit, self.nicks, self.slots = np.zeros_like(self.men), np.zeros_like(self.men), np.ones_like(self.men)

    def alive(self) -> np.ndarray:
        return (np.where(self.up, self.men, 0) * self.health).sum(1) / self.whole


@lru_cache(None)
def _shot(who: int, whom: int) -> float:
    """How many of them one volley that comes down fells."""
    return quick_battle._strikes(who, whom, 0).shot / max(1, sum(game_tables.kind(k).health for k in quick_battle._halves(whom)))


@lru_cache(20_000)
def _by_wounds(one: Fighter, two: Fighter, loser: int) -> tuple[np.ndarray, np.ndarray]:
    """[crowd, round]: the wounds that a man in front has had before the round, and how many fall for each wound in it, evened out over three rounds."""
    rates = pair_rates(one, two)[RESTED][:, :, loser]
    wounds, falls = np.maximum(rates[..., WOUNDS], 1e-9), rates[..., FALLS]

    def even(z: np.ndarray) -> np.ndarray:
        z = np.concatenate([z[:, :1] * 0, z, z[:, -1:]], 1)
        return z[:, :-2] / 2 + z[:, 1:-1] + z[:, 2:] / 2
    share = even(falls) / (even(wounds) + 1e-9)
    share[:, 0] = falls[:, 0] / wounds[:, 0]
    return np.cumsum(wounds, 1) - wounds, np.minimum(share, 1)


class _Battle:
    def __init__(self, ours: Sequence[Troop], theirs: Sequence[Troop], plays: int, seed: int, tuning: Tuning):
        self.plays, self.dice, self.t = plays, _Dice(seed), tuning
        self.armies = self.ours, self.theirs = _Army(ours, False, plays), _Army(theirs, True, plays)
        self.pairs = (self.ours, self.theirs), (self.theirs, self.ours)
        for s, o in self.pairs:
            s.shot = np.array([[_shot(a.kind, b.kind) if n else 0.0 for b in o.row] for a, n in zip(s.row, s.shots[0])])
            s.whim = 3 * self.dice.chance(plays, len(o.row))    # which of their leaders a squad likes best
        self.every = np.arange(plays)
        self.live, self.won, self.ended = np.ones(plays, bool), np.full(plays, 0.5), np.zeros(plays)

    def run(self) -> Told:
        for self.now in range(LONGEST):
            for s in self.armies:
                s.line_up()
            self._look()
            for s, o in self.pairs:
                self._shoot(s, o)
                self._step(s, o)
            self._walk()
            got = [self._engage(s, o) for s, o in self.pairs]
            got = [self._leaders_strike(s, o, got) for s, o in self.pairs]
            for s, o in self.pairs:
                self._strike(s, o, got[s.second])
            for s, _ in self.pairs:
                self._fall(s, got[s.second], got[not s.second])
            self._run()
            if not self.live.any():
                break
        ours = self.ours
        gold, dead = np.array([game_tables.gold(t.kind) for t in ours.row]), ours.count - ours.men
        return Told(float(self.won.mean()), float(self.ended.mean()), float((dead * gold * ~ours.chief).sum(1).mean()), float(((ours.men <= 0) & ours.chief).any(1).mean()))

    # who goes where

    def _gaps(self, x: Sequence[np.ndarray], y: Sequence[np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
        a, b = self.armies
        ahead = np.maximum(0, np.abs(x[0][:, :, None] - x[1][:, None]) - (a.deep[:, :, None] + b.deep[:, None]) / 2)
        return ahead, np.maximum(0, np.abs(y[0][:, :, None] - y[1][:, None]) - (a.wide[:, :, None] + b.wide[:, None]) / 2)

    def _look(self) -> None:
        """Everybody picks whom to go for."""
        a, b = self.armies
        ahead, across = self._gaps((a.x, b.x), (a.y, b.y))
        self.far = np.where(a.on[:, :, None] & b.on[:, None], ahead + across / ALONG, NOBODY)
        for s, o in self.pairs:
            far = _in_turn(s, self.far)
            score = far + 6.0 * o.chief
            for i, t in enumerate(s.row):
                if t.target == "closest":
                    continue
                sort = {"commanders": o.chief, "archers": (o.shots.max(0) > 0) & ~o.chief, "rearmost": ~o.chief}.get(t.target, np.zeros(len(o.row), bool))
                least = s.whim if t.target == "commanders" else -o.x if o.second else o.x
                score[:, i] += np.where(s.landed[:, i, None], 0, np.where(o.on & sort, least - 1000, 0))
            s.goal = score.argmin(2)
            s.gap = _at(far, s.goal)
            s.acts = s.on & self.live[:, None] & (s.gap < NOBODY / 10)

    def _shoot(self, s: _Army, o: _Army) -> None:
        s.shoots = s.acts & (s.shots > 0) & (s.gap > 1.5) & (s.gap <= s.range) & ~s.chief
        if not s.shoots.any():
            return
        s.shots = s.shots - s.shoots
        foes = np.maximum(1, o.men @ o.member @ o.member.T)
        for i in np.flatnonzero(s.shoots.any(0)):
            now, at = s.shoots[:, i], s.goal[:, i]
            down = quick_battle.landing(s.bow[i][0], float(s.gap[now, i].mean()), float(foes[self.every, at][now].mean()))
            spread = o.squares * (o.member @ o.member.T)[at]
            falling = (now * s.men[:, i] * down)[:, None] * spread / np.maximum(spread.sum(1, keepdims=True), 1)
            fells = falling * s.shot[i]
            o.hit += fells
            o.nicks += np.where(fells > 0, np.maximum(fells, falling * self.t.graze), 0)

    def _step(self, s: _Army, o: _Army) -> None:
        """Towards the goal, up to the square before it."""
        pace = np.where(s.flies & ~s.landed, AT_ONCE, s.pace)
        s.goes = s.acts & (s.prey < 0) & ~s.shoots & (self.now >= s.waits) & (s.gap > 1) & ~s.chief & ~((s.shots > 0) & (s.gap <= s.range))
        part = np.where(s.goes, np.minimum(1, pace / np.maximum(s.gap, 0.1)), 0)
        part = np.where(part >= 1, np.maximum(0, (s.gap - 1) / np.maximum(s.gap, 0.1)), part)
        to_x, to_y = np.take_along_axis(o.x, s.goal, 1) - s.x, np.take_along_axis(o.y, s.goal, 1) - s.y
        part = part * np.where(s.goes, s.gap / np.maximum(np.abs(to_x) + np.abs(to_y) / ALONG, 0.1), 0)
        s.to_x, s.to_y = s.x + to_x * part, s.y + to_y * part

    def _walk(self) -> None:
        a, b = self.armies
        for s, o in self.pairs:
            speed = np.where(s.goes, s.pace, 0) + np.take_along_axis(np.where(o.goes, o.pace, 0), s.goal, 1)
            s.rest = np.clip(1 - (s.gap - 1) / np.maximum(speed, 0.1), 0, 1)        # what is left of the round when they meet
        self._leaders_follow()
        for s, o in self.pairs:                                 # a leader with foes round him stays
            held = np.zeros_like(s.on)
            for i in range(len(o.row)):
                on = (o.prey[:, i] >= 0) & o.on[:, i]
                held[self.every[on], o.prey[on, i]] = True
            s.to_x, s.to_y = np.where(held, s.x, s.to_x), np.where(held, s.y, s.to_y)
        ahead, across = self._gaps((a.to_x, b.to_x), (a.to_y, b.to_y))
        passed = np.sign(a.x[:, :, None] - b.x[:, None]) != np.sign(a.to_x[:, :, None] - b.to_x[:, None])
        passed &= ~(a.flies & ~a.landed)[:, :, None] & ~(b.flies & ~b.landed)[:, None]
        self.then = np.where(a.on[:, :, None] & b.on[:, None], np.where(passed, np.maximum(1, across / ALONG), ahead + across / ALONG), NOBODY)
        for s, o in self.pairs:                                 # who would pass his goal stops where they meet
            met = _at(_in_turn(s, passed), s.goal) & ~s.chief & ~(s.flies & ~s.landed)
            s.stop = np.where(met, (s.x + np.take_along_axis(o.x, s.goal, 1)) / 2, s.to_x)
        for s in self.armies:
            s.x, s.y = s.stop, s.to_y

    def _leaders_follow(self) -> None:
        """Ours keep a little behind the foremost of all their men, theirs each behind his own."""
        for s in self.armies:
            men, pace = np.where(s.on & ~s.chief, s.men, 0), s.pace
            for i in np.flatnonzero(s.chief):
                if s.second:
                    own = men * (s.leader == s.number[i])
                    all_ = own.sum(1)
                    x, y = ((own * z).sum(1) / np.maximum(all_, 1) for z in (s.x, s.y))
                    s.to_x[:, i] = s.x[:, i] + np.clip(np.where(all_ > 0, x + 3, s.x[:, i]) - s.x[:, i], -pace[i], 0) * self.live
                    s.to_y[:, i] = np.where(all_ > 0, s.y[:, i] + np.clip(y - s.y[:, i], -pace[i], pace[i]) * self.live, s.y[:, i])
                else:
                    last = np.where(men > 0, s.x, 1e9).min(1)
                    s.to_x[:, i] = s.x[:, i] + np.clip(np.where(men.sum(1) > 0, last - 4, s.x[:, i]) - s.x[:, i], 0, pace[i]) * self.live

    # who gets at whom

    def _engage(self, s: _Army, o: _Army) -> np.ndarray:
        """[play, troop, foe]: squares of the troop that strike at the foe."""
        t, plays = self.t, self.every
        far, landing = _in_turn(s, self.then), s.flies & (self.now == 0)
        can = (far <= 1.6) & ~((s.flies[None, :, None] | o.flies[None, None]) & (self.now == 0))
        kept = np.maximum(s.prey, 0)
        holds = (s.prey >= 0) & np.take_along_axis(o.on, kept, 1)
        np.put_along_axis(can, kept[..., None], (_at(can, kept) | holds)[..., None], 2)
        hunts = np.zeros((self.plays, len(s.row)), bool)        # who is at a leader now
        for i, troop in enumerate(s.row):
            if troop.target == "commanders":
                hunts[:, i] = ~s.landed[:, i] & (o.chief & can[:, i]).any(1) | (s.prey[:, i] >= 0) & (can[:, i] & o.on)[plays, kept[:, i]]
        aimed = hunts[..., None]
        men_there = ((o.on & ~o.chief)[:, None] & can).any(2, keepdims=True)
        prey = np.where((s.prey >= 0)[..., None], np.arange(len(o.row)) == s.prey[..., None], o.chief)
        score = np.where(can & np.where(aimed, prey, np.where(men_there, ~o.chief, True)), far, NOBODY)
        ok = (score.min(2) < NOBODY / 10) & s.on & self.live[:, None] & ~s.chief & ~((s.shots > 0) & (s.gap > 1.5)) & ~landing
        pick = score.argmin(2)
        picked = o.squad[pick]
        same = o.squad[None, None] == picked[..., None]
        share = o.squares[:, None] * same * can
        if o.chief.any():
            share = self._leaders_among(o, share, picked, same, can, aimed, men_there)
        room_there = (o.wide + o.deep) * o.share
        loose = (s.flies & s.landed)[..., None] & ~aimed & ok[..., None]             # on foot again every one of them looks for himself
        pull = np.exp(-far / t.near) * (far <= t.hop) * o.on[:, None] * np.where(o.chief, t.lure, room_there)[:, None]
        share = np.where(loose & (pull.sum(2, keepdims=True) > 1e-9), pull, share)
        loose = ~(s.flies | s.chief)[None, :, None] & ~aimed & ok[..., None]            # those on foot share themselves out over whatever is next to them
        pull = (far <= 2.6) * (o.on & ~o.chief)[:, None] * room_there[:, None]
        men = pull.sum(2, keepdims=True)
        share = np.where(loose & (men > 0), pull + share * o.chief * men / np.maximum(share.sum(2, keepdims=True), 1e-9), share)
        share = share / np.maximum(share.sum(2, keepdims=True), 1e-9) * ok[..., None]

        abreast = np.where(s.chief | s.flies & s.on, 1, np.minimum(1, (s.wide + t.abreast * (1 + 2 * s.touch)) / np.maximum(s.wide * s.deep, 1)))
        mass = s.squares * abreast                              # the rest stands behind its own men
        ask = mass[..., None] * share
        room = self._room(s, o, ok, ask, share, hunts)
        got = ask * np.minimum(1, room / np.maximum(ask.sum(1), 1e-9))[:, None]
        got = got + self._look_further(s, o, got, far, room, np.where(ok, np.maximum(0, mass - got.sum(2)), 0))
        s.at_it = ok
        s.prey = np.where(hunts & ok, pick, -1)
        return got

    def _leaders_among(self, o: _Army, share: np.ndarray, picked: np.ndarray, same: np.ndarray, can: np.ndarray, aimed: np.ndarray, men_there: np.ndarray) -> np.ndarray:
        """A leader is struck at along with the nearest squad."""
        nearest, far = self._company(o, o.leader[None] == np.where(o.chief, o.number, -1)[:, None])
        with_ = o.squad[nearest][:, None] == picked[..., None]
        few = self.t.among if o.second else self.t.behind
        share = np.where(o.chief & ~aimed, np.where(with_ & (far < 8)[:, None] & o.on[:, None], few, 0) * (o.squares[:, None] > 0), share)
        return np.where(~men_there & o.chief, can * 1.0 * same, share)

    def _company(self, s: _Army, own: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
        """For everybody the nearest troop of his side that is no leader, and how far it is. A leader's own men count as 3 nearer."""
        far = np.abs(s.x[:, :, None] - s.x[:, None]) + np.abs(s.y[:, :, None] - s.y[:, None]) / ALONG
        far = np.where((s.on & ~s.chief)[:, None], far, NOBODY)
        if own is not None:
            far = np.where(own & ~s.chief[None], far - 3, far)
        nearest = far.argmin(2)
        return nearest, _at(far, nearest)

    def _room(self, s: _Army, o: _Army, ok: np.ndarray, ask: np.ndarray, share: np.ndarray, hunts: np.ndarray) -> np.ndarray:
        """How many squares can strike at each of them."""
        t, sides = self.t, o.wide + o.deep
        front = np.where(o.chief, t.beset, np.minimum(t.edge * sides + 4, np.maximum(o.wide, o.deep) + t.front + 2 * t.around * o.touch))
        coming = s.flies & ~s.landed & ok
        front = np.where(((ask * coming[..., None]).sum(1) > 0) & ~o.chief, 2 * sides + 4, front)
        front = np.where(o.chief & (share * (hunts & s.flies)[..., None] > 0).any(1), t.dive, front)
        front = np.where((s.flies & ok).any(1)[:, None] & ~o.chief, np.maximum(front, t.ring * sides + 4), front)
        return front * np.where(o.chief, 1, o.share)

    def _look_further(self, s: _Army, o: _Army, got: np.ndarray, far: np.ndarray, room: np.ndarray, idle: np.ndarray) -> np.ndarray:
        """Who found no room takes what is left near by; landed flyers go for a leader rather."""
        t, left = self.t, np.maximum(0, room - got.sum(1))
        free = (far <= np.where(s.wings, t.hop, t.reach)[None, :, None]) * left[:, None]
        nearness, air = np.exp(-far / 6), (s.flies[None] & (self.now > 0))[..., None]
        wish = np.where(air, free * np.where(o.chief, t.leap * nearness * (far <= t.hop), nearness), free * ~o.chief)
        limit = np.where(air & o.chief, left[:, None] * (far <= t.hop), free * ~o.chief)
        more = np.minimum(idle[..., None] * wish / np.maximum(wish.sum(2, keepdims=True), 1e-9), limit)
        return more * np.minimum(1, left / np.maximum(more.sum(1), 1e-9))[:, None]

    def _leaders_strike(self, s: _Army, o: _Army, got: list[np.ndarray]) -> np.ndarray:
        """A leader strikes like one of the men he stands with, and at whoever has come down on him."""
        plain, back = got[s.second], got[not s.second]
        if not s.chief.any():
            return plain
        out = plain.copy()
        nearest, far = self._company(s)
        each = (plain.transpose(0, 2, 1) @ s.member) / np.maximum(s.squares @ s.member, 1)[:, None]        # [play, foe, squad]: what a square of the squad strikes at
        for i in np.flatnonzero(s.chief):
            as_they = each[self.every, :, s.squad[nearest[:, i]]] * (far[:, i] < 8)[:, None]
            on_him = back[:, :, i]
            all_ = on_him.sum(1, keepdims=True)
            at = np.where(all_ > 0.5, on_him / np.maximum(all_, 1e-9) * np.minimum(1, all_), as_they) * ~o.chief * o.on
            out[:, i] = at * (s.on[:, i] & self.live)[:, None] / s.fits[i]
        return out

    # what comes of it

    def _strike(self, s: _Army, o: _Army, got: np.ndarray) -> None:
        t, there = self.t, got > 0
        new = s.touch == 0
        part = np.where(new & s.flies, 1, t.busy)               # share of the round's blows struck
        part = np.where(new & ~s.flies, np.where(s.goes | (s.gap > 1), np.maximum(s.rest, 0.05), 1) * t.busy, part)
        amid = (there & (o.flies & o.landed)[:, None]).any(2) | s.flies & s.landed
        part = np.where(amid & ~new, 1, part)
        part = np.where((there & (o.flies & (o.touch == 0))[:, None]).any(2) & new & ~s.flies, 1, part)
        all_ = np.maximum(0, got.sum(1))
        struck = np.minimum(o.squares, np.maximum(np.minimum(1, all_), all_))
        struck = np.maximum(np.where(o.chief, np.minimum(1, all_), struck), 1e-9)                   # their squares that are struck at
        at = np.interp(np.log(all_ / struck + 1e-9), CROWDING, np.arange(len(CROWDS)))
        low = np.clip(np.floor(at).astype(int), 0, len(CROWDS) - 2)
        more = at - low
        round_ = np.minimum(s.touch, ROUNDS - 1).astype(int)
        busy = got.sum(2) > 0
        first = np.where(busy, np.minimum(1, (1 - s.begun) / np.maximum(part, 1e-9)), 0)[..., None]                # who strikes for the first time has his charge
        s.begun = np.minimum(1, s.begun + np.where(busy, part, 0))
        in_front = lambda squares, a: np.clip((squares @ a.member) / np.maximum(a.squares @ a.member, 1), 0, 1)[:, a.squad]
        own_tired, their_tired = in_front(got.sum(2), s), in_front(np.minimum(struck, o.squares), o)     # with nobody behind them the tired fill the gaps
        for i, j in zip(*np.nonzero(there.any(0))):
            one, two = (o.bodies[j], s.bodies[i]) if s.second else (s.bodies[i], o.bodies[j])
            rates = pair_rates(one, two)[:, :, :, int(not s.second)]
            crowds = (low[:, j], low[:, j] + 1) if s.second else (4 - low[:, j], 3 - low[:, j])
            weight, mine, his = more[:, j, None], *((SECOND_TIRED, FIRST_TIRED) if s.second else (FIRST_TIRED, SECOND_TIRED))
            told = lambda who, when: rates[who, crowds[0], when] * (1 - weight) + rates[who, crowds[1], when] * weight
            now = round_[:, i]
            rested = told(RESTED, now)
            rate = told(RESTED, 0) * first[:, i] + rested * (1 - first[:, i])
            rate = rate + (told(mine, now) - rested) * own_tired[:, i, None] + (told(his, now) - rested) * their_tired[:, j, None]
            rate = np.maximum(rate, 0)
            slots = np.minimum(struck[:, j] * o.fits[j], o.men[:, j])
            wounds = slots * got[:, i, j] / np.maximum(all_[:, j], 1e-9) * part[:, i] * np.maximum(rate[:, WOUNDS], rate[:, FALLS])
            before, falls = _by_wounds(one, two, int(not s.second))
            crowd = np.where(more[:, j] < 0.5, *crowds)
            had = np.clip((before[crowd] <= o.wounds[:, j, None]).sum(1) - 1, 0, ROUNDS - 1)
            o.nicks[:, j] += wounds
            o.hit[:, j] += wounds * falls[crowd, had]
            o.slots[:, j] = np.maximum(o.slots[:, j], slots)

    def _fall(self, s: _Army, got: np.ndarray, back: np.ndarray) -> None:
        shape = s.men.shape
        s.landed |= s.at_it
        s.touch += (got.sum(2) > 0) | (back.sum(1) > 0)
        fall, nicks = s.hit * self.live[:, None], s.nicks * self.live[:, None]
        s.wounds += nicks / s.slots
        some = np.maximum(0, np.floor(fall + np.sqrt(fall) * self.dice.normal(*shape) + self.dice.chance(*shape))) * (fall > 0)
        s.died = np.minimum(np.where(s.men <= 1.5, self.dice.chance(*shape) < 1 - np.exp(-fall), some), s.men)
        s.men = s.men - s.died
        s.wounded = self.dice.chance(*shape) < 1 - np.exp(-nicks)

    def _run(self) -> None:
        still, beaten = [s.alive() for s in self.armies], []
        for s in self.armies:
            left, foe = still[s.second], still[not s.second]
            bad = np.where(foe <= QUARTER, 0, (left < HALF) * 1.0 + (left < QUARTER))[:, None]
            men, up = s.men @ s.member, s.up @ s.member > 0
            trouble = s.died @ s.member * 100 + (s.wounded @ s.member > 0) + bad
            lost = np.clip(0.05 * (s.squad_morale - 5), 0.1, 0.4)
            tested = np.where(men > 4, (trouble > men // 2) & (men <= s.squad_count * (1 - lost) + 1e-9), trouble >= np.maximum(1, men // 2))
            heart = s.squad_morale + np.floor(5 * men / s.squad_count + 0.5) + self.dice.gap(self.plays, s.squads)
            run = tested & up & (men > 0) & self.live[:, None] & ~s.squad_calm & (heart < LIMIT)
            s.up &= ~(run @ s.member.T > 0)
            left = s.alive()
            beaten.append(~(s.up & (s.men > 0) & s.chief).any(1) | s.low & (left < QUARTER))
            s.low = left < QUARTER
        end = (beaten[0] | beaten[1]) & self.live
        self.won = np.where(end, np.where(beaten[0] & beaten[1], 0.5, beaten[1] * 1.0), self.won)
        self.ended = np.where(end, self.now + 1, self.ended)
        self.live &= ~end


def battle(ours: Sequence[Troop], theirs: Sequence[Troop], plays: int = PLAYS, seed: int = 3, tuning: Tuning = TUNING) -> Told:
    """What comes of it when the first army goes at the second. Both need a leader: who has none runs at once."""
    return _Battle(ours, theirs, plays, seed, tuning).run()
