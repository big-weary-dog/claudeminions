"""What one full square of a unit type does against one full square of another: who is left standing, and after how many rounds.

    duel(standing(40), standing(18))                    # as many of each as find room on a square, nothing but blows
    duel(standing(40), standing(18), many=(1, 1))       # one against one
    duel(standing(22), standing(40), charge=True)       # the lances too

Both sides are given by what they are like (`Fighter`) and not by their type, so a blessing or a wound is another `Fighter`. Nothing is drawn
by lot: the chances of every state are carried from blow to blow. The state is how many stand on each side and how the health of one
of them is spread; that two men on a square share the wounds of their side by chance is the one simplification. One against one has none.
It is right on average but too often wrong for a single pair: it failed its fresh test, see docs/bot/findings.md.
The rules of a blow are in docs/dominions/battle-rules.md. Nobody runs here: courage is a matter of the whole squad.
"""
from __future__ import annotations

import math
from functools import lru_cache
from typing import NamedTuple

import numpy as np

from ..dominions import game_tables
from .matchups import GAP, _roll
from .soldier_battle_men import Half, body
from .soldier_battle_rules import CHARGE, WARDED, WEARY, _meets_mount, _reach

SQUARE = 10                     # points of size that find room on a square
ROUNDS = 60                     # who has not won by then never will
SETTLED = 0.005                 # so little left undecided is not worth another round
EASING = 0.5                    # the share of the harassment that is left a round later: a guess, as in soldier_battle_men.py
TREADS = 2.0                    # how often in a round a trampler walks over each man in the square: 1.6 to 2.4 in 31 staged duels
TREADING = 0.5                  # how often he and his mount strike meanwhile, by the same duels; others on it strike every round
PLACES = 10, 50, 20, 20         # how often in a hundred a blow meets the head, chest, arms and legs
FROM_ABOVE = 20, 50, 20, 10     # and if whoever strikes, or his mount, is at least so many sizes larger:
ABOVE = 2
WORN = 0, 1, 1, 3               # whose armour counts there: arms do as well as the chest, by 6,300 logged blows (battle-rules.md)
FINE = 30, 12                   # into how many steps health is divided, on foot and for a rider or a mount
IN_THE_SADDLE = 3               # attack lost by both hands on a weapon and none for the reins
CALM = 12                       # what the courage of a wounded man has to beat for him to rage
NERVE = 10                      # what the courage of somebody has to beat at the point of a longer weapon


class Fighter(NamedTuple):
    """One soldier, with his mount and whoever else sits on it."""
    halves: tuple[Half, ...]    # himself, the mount, and the others on it
    size: int                   # of the larger of them
    morale: int
    tramples: bool = False
    withstands: tuple[int, ...] = (0, 0)        # what his body takes off a dose of poison, and the mount's
    regrows: tuple[float, ...] = (0.0, 0.0)     # the share of full health that comes back in a round, for himself and for the mount
    rage: int = 0               # what a wound adds to his strength and attack and takes from his defence
    fits: int = 1               # how many find room on a square


class Duel(NamedTuple):
    win: float                  # how often the first are the last to stand
    lose: float
    rounds: float               # until it is decided
    left: float                 # the share of their health the first have left on average, lost duels too
    their_left: float

    def turned(self) -> Duel:
        return Duel(self.lose, self.win, self.rounds, self.their_left, self.left)


@lru_cache(None)
def standing(number: int) -> Fighter:
    """A soldier of this type as the game's table has him."""
    b, k = body(number), game_tables.kind(number)
    riding = [k, k.rides] if k.rides else [k]
    room = SQUARE + k.abilities.get("formationfighter", 0)
    return Fighter(b.halves, b.size, b.morale, b.tramples, tuple(h.abilities.get("poisonres", 0) for h in riding),
                   tuple(h.abilities.get("regeneration", 0) / 100 for h in riding), k.abilities.get("berserk", 0), max(1, room // b.size))


# chances of the dice

LOW, HIGH = -80, 80
_BEATS = np.array([sum(p for gap, p in GAP.items() if edge + gap > 0) for edge in range(LOW, HIGH + 1)])
_ROLLS = np.array([r for r, p in sorted(_roll().items()) if p > 1e-6])
_ODDS = np.array([p for r, p in sorted(_roll().items()) if p > 1e-6])
_ODDS /= _ODDS.sum()
_THREE = np.array([sum(a + b + c > n for a in range(1, 7) for b in range(1, 7) for c in range(1, 7)) / 216 for n in range(20)])


def _chance(edge: np.ndarray, beats: np.ndarray = _BEATS) -> np.ndarray:
    """How often a roll with this much of a head start ends up higher; or what else *beats* gives for a head start."""
    edge = np.clip(edge, LOW, HIGH - 1) - LOW
    low = edge.astype(int)
    return beats[low] + (edge - low) * (beats[low + 1] - beats[low])


@lru_cache(None)
def _warded(nerve: int) -> np.ndarray:
    """For every head start of a longer weapon, how often it keeps somebody away. *nerve* is his morale less how much longer the weapon is."""
    away = np.zeros(HIGH - LOW + 1)
    for edge in range(LOW, HIGH + 1):
        for gap, p in GAP.items():
            if edge + gap > 0:                                      # it hits, and an even roll is enough for him to come on
                away[edge - LOW] += p * (1 - _BEATS[min(HIGH, max(LOW, math.floor(nerve - NERVE - (edge + gap) / 2) + 1)) - LOW])
    return away


# what a blow takes

@lru_cache(8192)
def _damage(arm: game_tables.Arm, more: float, foe: Half, above: bool, shield: bool, tired: int) -> np.ndarray:
    """The chances of losing 0, 1, 2 ... health to a blow that lands. *tired* is how many protection rolls more let the armour give way.
    A cut to the head that takes half of the full health takes the head off."""
    out = np.zeros(foe.health + 1)
    sorts = [("stab", arm.stabs), ("cut", arm.cuts), ("crush", arm.crushes), ("", max(0.0, 1 - arm.stabs - arm.cuts - arm.crushes))]
    luck, blow = _ROLLS[None, :], (arm.damage + more + 0.25 * arm.both + _ROLLS)[:, None]
    odds = _ODDS[:, None] * _ODDS[None, :]
    for place, often in enumerate(FROM_ABOVE if above else PLACES):
        for sort, share in sorts:
            if often * share < 1e-9:
                continue
            part = (0 if arm.negates else 0.5 if arm.pierces else 1) - 0.15 * (sort == "stab" and not arm.negates)
            solid = (foe.covered[WORN[place]] + (foe.guard if shield else 0)) * part * np.where(luck <= 2 + tired, 0.75, 1)
            hurt = blow * (1.25 if sort == "crush" and place == 0 else 1) - solid - luck
            hurt = np.where(hurt > 0, np.maximum(1, np.rint(hurt * (1.25 if sort == "cut" else 1))), 0)
            if place > 1:
                hurt = np.minimum(hurt, (foe.health + 1) // 2)
            if place == 0 and sort == "cut":
                hurt = np.where(hurt >= foe.health / 2, foe.health, hurt)
            np.add.at(out, np.minimum(hurt, foe.health).astype(int), often * share / sum(PLACES) * odds)
    return out


@lru_cache(8192)
def _trodden(size: int, ethereal: bool, foe: Half, evades: bool) -> np.ndarray:
    """The same for being walked over by somebody of this size. Who gets out of the way still loses a point."""
    out = np.zeros(foe.health + 1)
    if evades:
        out[min(1, foe.health)] = 1
        return out
    mean = sum(foe.covered[i] * n for i, n in enumerate(PLACES)) / 100
    hurt = (7 + size) * (0.5 if ethereal else 1) + _ROLLS[:, None] - mean / 2 - _ROLLS[None, :]
    np.add.at(out, np.clip(np.rint(hurt), 1, foe.health).astype(int), _ODDS[:, None] * _ODDS[None, :])
    return out


class _Health:
    """The health of a rider or a mount in a few steps, 0 being dead."""
    def __init__(self, health: int, fine: int):
        self.unit = max(1, math.ceil(health / fine))
        self.steps = math.ceil(health / self.unit)
        self.start = np.zeros(self.steps + 1)
        self.start[self.steps] = 1 - (self.steps - health / self.unit)
        self.start[self.steps - 1] += 1 - self.start[self.steps]

    def moved(self, chances: np.ndarray, way: int = -1) -> np.ndarray:
        """Row by row, where somebody ends up who loses, or gains with *way* 1, as much health as *chances* says."""
        out = np.zeros((self.steps + 1, self.steps + 1))
        out[0, 0] = 1
        for much, p in enumerate(chances):
            if p > 0:
                low, over = divmod(much / self.unit, 1)
                for step, q in ((int(low), 1 - over), (int(low) + 1, over)):
                    for h in range(1, self.steps + 1):
                        out[h, min(self.steps, max(0, h + way * step))] += p * q
        return out


@lru_cache(1024)
def _health(health: int, fine: int) -> _Health:
    return _Health(health, fine)


class _Blow(NamedTuple):
    arm: game_tables.Arm | None     # None for being walked over
    half: int                       # whose it is: 0 the rider, 1 the mount, 2 somebody else on it
    often: float                    # how likely it is struck at all
    first: bool                     # only in the first round
    more: float = 0.0               # damage from the charge


class _Side:
    """One of the two squares: how many stand, and what they do to the other."""

    def __init__(self, fighter: Fighter, many: int, foe: Fighter, foes: int, charge: bool):
        self.fighter, self.many, self.foe, self.foes = fighter, many, foe, foes
        fine = FINE[len(fighter.halves) > 1]
        self.parts = [_health(h.health, fine) for h in fighter.halves[:2]]
        rider = self.parts[0].start
        mount = self.parts[1].start if len(self.parts) > 1 else np.ones(1)
        self.start = np.outer(rider, mount)
        r, m = np.indices(self.start.shape)
        self.stays = len(fighter.halves) > 2                        # a horse without a rider runs away; a mammoth with others on it goes on
        self.alive = (r > 0) | (self.stays & (m > 0))
        self.able = [(r > 0) * 1.0, (m > 0) * 1.0, self.alive * 1.0]
        self.both = (r > 0) & (m > 0) if len(self.parts) > 1 else np.zeros_like(self.alive)
        self.whole = r >= np.flatnonzero(rider)[0]                  # not wounded yet
        self.tired = 0
        self.burden = fighter.halves[0].tiring
        grown = [self._grown(part, share) for part, share in zip(self.parts, fighter.regrows)]
        self.grown = grown if any(g is not None for g in grown) else None
        self.blows = []
        treads = fighter.tramples and fighter.size > foe.size
        for i, half in enumerate(fighter.halves):
            for arm in half.arms:
                lance = arm.once or arm.charges
                if arm.once and not charge:
                    continue
                strikes = math.ceil(arm.pace)
                often = arm.pace / strikes * (TREADING if treads and i < 2 else 1)
                more = CHARGE[arm.once] if charge and lance else 0.0
                for _ in range(strikes):
                    if more and not arm.once:                       # a light lance goes on as a spear
                        self.blows += [_Blow(arm, min(i, 2), often, True, more), _Blow(arm, min(i, 2), often, False)]
                    else:
                        self.blows.append(_Blow(arm, min(i, 2), often, arm.once, more))
        if treads:
            self.blows += [_Blow(None, min(1, len(fighter.halves) - 1), TREADS / math.ceil(TREADS), False)] * (foes * math.ceil(TREADS))

    @staticmethod
    def _grown(part: _Health, share: float) -> np.ndarray | None:
        if share <= 0:
            return None
        gain = share * part.steps * part.unit
        chances = np.zeros(int(gain) + 2)
        chances[int(gain)], chances[int(gain) + 1] = 1 - gain % 1, gain % 1
        return part.moved(chances, 1)


@lru_cache(8192)
def _move(kind: str, health: int, fine: int, *what) -> np.ndarray:
    """How a blow moves the health of whom it lands on, less where he was: what is left is only the change."""
    part = _health(health, fine)
    chances = _damage(*what) if kind == "blow" else _trodden(*what) if kind == "tread" else np.array([0.0, 1.0])
    return part.moved(chances) - np.eye(part.steps + 1)


class _Fight:
    """Chances of every state: `weight` that so many of the first and so many of the second stand; `spread` the health of one of each side then."""

    def __init__(self, one: Fighter, two: Fighter, many: tuple[int, int], charge: bool):
        self.sides = _Side(one, many[0], two, many[1], charge), _Side(two, many[1], one, many[0], charge)
        shape = many[0] + 1, many[1] + 1
        self.weight = np.zeros(shape)
        self.weight[many] = 1.0
        self.spread = [np.zeros(shape + s.start.shape) for s in self.sides]
        for spread, side in zip(self.spread, self.sides):
            spread[many] = side.start
        up = np.indices(shape)
        self.up = [u.astype(float) for u in up]
        self.on = (up[0] > 0) & (up[1] > 0)
        self.press = [np.zeros((2,) + shape) for _ in self.sides]       # how harassed the rider and the mount are
        self.dose = [np.zeros((2,) + shape) for _ in self.sides]        # poison still at work in each of them
        self.worn = [np.zeros(shape) for _ in self.sides]               # and how much warding others off tells on them

    def strike(self, who: int, blow: _Blow, slot: float) -> None:
        """Everybody standing on this side strikes with the chance *slot*, each at whoever it happens to be."""
        side, other = self.sides[who], self.sides[1 - who]
        if side.tired >= WEARY:
            return
        a = side.fighter.halves[1 if blow.half == 1 else 0 if blow.half == 0 else 2]
        able = np.divide((self.spread[who] * side.able[blow.half]).sum((2, 3)), self.weight, out=np.zeros_like(self.weight), where=self.weight > 1e-9)
        rate = self.up[who] * slot * able * blow.often * self.on
        many = np.maximum(1, self.up[1 - who])
        spread = self.spread[1 - who]
        after, scratches = spread.copy(), []
        easy, tired = 10 * (other.tired >= WEARY) + other.tired // 10, (other.tired >= 50) + (other.tired >= WEARY)
        for j, half in enumerate(other.fighter.halves[:2]):
            if blow.arm is None:
                share = np.where(other.both, float(j == 1), other.able[j])
                if not share.any() or half.size >= side.fighter.size:
                    continue
                full = 1.0 - _THREE[max(0, min(19, half.nimble - other.tired // 10))]
                caught = 1 - full
                moves = [(caught, _move("tread", half.health, self._fine(other), side.fighter.size, a.ethereal, half, False)),
                         (full, _move("tread", half.health, self._fine(other), side.fighter.size, a.ethereal, half, True))]
                rate_here = rate * self.up[1 - who] / other.many
            else:
                arm = blow.arm
                share = other.able[j]
                if len(other.parts) > 1:
                    mounted = _meets_mount(other.fighter, a, arm)
                    share = np.where(other.both, mounted if j else 1 - mounted, share)
                aimed = np.divide((spread * share).sum((2, 3)), self.weight, out=np.zeros_like(rate), where=self.weight > 1e-9)
                kept, pricked = self._held(who, a, blow.arm, half)
                if pricked is not None:
                    self.worn[1 - who] += WARDED * rate * aimed / many
                    scratches.append((min(blow.half, 1) if len(side.parts) > 1 else 0, rate * aimed * pricked))
                edge = a.attack + arm.attack - side.tired // 20 - half.nimble + easy
                if arm.both and blow.half == 0 and len(side.parts) > 1:
                    edge -= IN_THE_SADDLE
                edge = edge + self.press[1 - who][j]
                raging = self._raging(who) if side.fighter.rage and blow.half == 0 else 0.0
                edge = edge + side.fighter.rage * raging
                if other.fighter.rage and j == 0:
                    edge = edge + other.fighter.rage * self._raging(1 - who)
                if self.dose[0].any() or self.dose[1].any():
                    edge = edge - (a.attack + arm.attack) * self._sick(who, min(blow.half, len(side.parts) - 1)) + half.nimble * self._sick(1 - who, j)
                struck, clean = _chance(edge), _chance(edge - half.parry)
                pierced = 0.25 if half.ethereal else 1.0
                what = arm, blow.more, half, side.fighter.size >= half.size + ABOVE
                harder = (arm, blow.more + side.fighter.rage, *what[2:])
                moves = [(chance * pierced * share_of, _move("blow", half.health, self._fine(other), *how, shield, tired))
                         for chance, shield in ((clean, False), (struck - clean, True))
                         for how, share_of in (((what, 1 - raging), (harder, raging)) if side.fighter.rage else ((what, 1.0),))]
                rate_here = rate * (1 - kept)
                if dose := max(0, arm.poison - other.fighter.withstands[j]) if arm.poison else 0:
                    wounds = [1 - _damage(*what, shield, tired)[0] for shield in (False, True)]
                    self.dose[1 - who][j] += rate_here * aimed / many * dose * pierced * (clean * wounds[0] + (struck - clean) * wounds[1])
            met = spread * share
            for chance, move in moves:
                changed = np.tensordot(met, move, (2, 0)).swapaxes(2, 3) if j == 0 else met @ move
                after += (rate_here * chance)[..., None, None] * changed
            if blow.arm is not None:
                self.press[1 - who][j] += rate_here * aimed / many
        self._settle(1 - who, after)
        for j, often in scratches if blow.half < 2 else ():
            self._scratch(who, j, often)

    def _scratch(self, who: int, j: int, often: np.ndarray) -> None:
        """Those who came on in spite of a longer weapon lose a point of health."""
        side, spread = self.sides[who], self.spread[who]
        move = _move("scratch", side.fighter.halves[j].health, self._fine(side))
        changed = np.tensordot(spread, move, (2, 0)).swapaxes(2, 3) if j == 0 else spread @ move
        self._settle(who, spread + often[..., None, None] * changed)

    @staticmethod
    def _fine(side: _Side) -> int:
        return FINE[len(side.parts) > 1]

    def _sick(self, who: int, j: int) -> np.ndarray:
        """The share of his skill that poison takes: a quarter for a dose as large as his health, a half at most."""
        return np.minimum(0.5, 0.25 * self.dose[who][j] / self.sides[who].fighter.halves[j].health)

    def _raging(self, who: int) -> np.ndarray:
        """The share of this side that a wound has sent into a rage."""
        side = self.sides[who]
        whole = np.divide((self.spread[who] * side.whole).sum((2, 3)), self.weight, out=np.ones_like(self.weight), where=self.weight > 1e-9)
        return (1 - whole).clip(0, 1) * _BEATS[min(HIGH, side.fighter.morale - CALM) - LOW]

    def _held(self, who: int, a: Half, arm: game_tables.Arm, half: Half) -> tuple[np.ndarray | float, np.ndarray | None]:
        """How often a longer weapon keeps this blow away, and how often he comes on but is touched by it: None if there is no longer one."""
        side, other = self.sides[who], self.sides[1 - who]
        longest = max((w for w in half.arms if not w.once), key=lambda w: w.length, default=None)
        longer = _reach(half, longest) - _reach(a, arm) if longest else 0
        if longer <= 0 or other.tired >= WEARY or side.fighter.morale >= 30:
            return 0.0, None
        edge = half.attack + longest.attack - other.tired // 20 - a.nimble + side.tired // 10 - self.worn[1 - who]
        away = _chance(edge, _warded(side.fighter.morale - longer))
        return away, (_chance(edge) - away) * _BEATS[min(HIGH, max(LOW, math.floor(longest.damage - a.armour))) - LOW]

    def _settle(self, whom: int, after: np.ndarray) -> None:
        """One of them has been struck: put him back among the others, or take him away."""
        side = self.sides[whom]
        after = after * side.alive
        weight, many = self.weight, np.maximum(1, self.up[whom])
        lives = np.divide(after.sum((2, 3)), weight, out=np.ones_like(weight), where=self.on & (weight > 1e-12)).clip(0, 1)
        falls = 1 - lives
        own = self.spread[whom] * ((many - 1) / many * lives)[..., None, None] + after / many[..., None, None]
        gone_own, theirs = self.spread[whom] * falls[..., None, None], self.spread[1 - whom]
        gone_theirs, gone = theirs * falls[..., None, None], weight * falls
        kept = weight - gone
        theirs = theirs - gone_theirs
        ahead, behind = (slice(1, None), slice(None, -1)) if whom == 0 else ((slice(None), slice(1, None)), (slice(None), slice(None, -1)))
        kept[behind] += gone[ahead]
        own[behind] += gone_own[ahead]
        theirs[behind] += gone_theirs[ahead]
        own[0 if whom == 0 else (slice(None), 0)] = 0
        self.weight = kept
        self.spread[whom], self.spread[1 - whom] = own, theirs

    def round(self, first: bool, leads: int) -> None:
        """Each strikes once. Both sides take turns; *leads* begins."""
        deeds = sorted(((i + 0.5) / side.many, who != leads, who) for who, side in enumerate(self.sides) for i in range(side.many))
        for _, _, who in deeds:
            for blow in self.sides[who].blows:
                if first or not blow.first:
                    if first and blow.arm is not None and not blow.more and any(b.more and b.arm is blow.arm for b in self.sides[who].blows):
                        continue                                        # this one is struck as a charge
                    self.strike(who, blow, 1 / self.sides[who].many)
        for who, side in enumerate(self.sides):
            self.press[who] *= EASING
            self.worn[who] *= EASING
            for j in range(len(side.parts)):
                if (dose := self.dose[who][j]).any():               # a tenth of it does its work each round, but a point at least
                    works = np.maximum(np.minimum(dose, 1), dose / 10)
                    self.dose[who][j] = dose - works
                    for _ in range(max(side.many, 1)):
                        self._scratch(who, j, works * self.up[who] / side.many * self.on)
            side.tired += -5 if side.tired >= WEARY else side.burden
            if side.grown:
                for j, grown in enumerate(side.grown):
                    if grown is not None:
                        s = self.spread[who]
                        self.spread[who] = np.tensordot(s, grown, (2, 0)).swapaxes(2, 3) if j == 0 else s @ grown

    def left(self, who: int) -> float:
        """The share of the health of this side that is left on average."""
        side, much = self.sides[who], 0.0
        whole = sum(h.health for h in side.fighter.halves[:2])
        for j, part in enumerate(side.parts):
            steps = np.arange(part.steps + 1)
            much += float((self.spread[who].sum(3 - j) * steps * self.up[who][..., None]).sum()) * side.fighter.halves[j].health / part.steps
        return much / (whole * side.many)


def _fought(one: Fighter, two: Fighter, many: tuple[int, int], charge: bool, leads: int) -> Duel:
    fight, rounds = _Fight(one, two, many, charge), 0.0
    for n in range(ROUNDS):
        undecided = float(fight.weight[1:, 1:].sum())
        if undecided < SETTLED:
            break
        rounds += undecided
        fight.round(n == 0, (leads + n) % 2)
    return Duel(float(fight.weight[1:, 0].sum()), float(fight.weight[0, 1:].sum()), rounds, fight.left(0), fight.left(1))


@lru_cache(1 << 16)
def duel(one: Fighter, two: Fighter, many: tuple[int, int] | None = None, charge: bool = False) -> Duel:
    """How it ends between so *many* of each, a full square of both if not said. With *charge* they meet at the gallop."""
    many = many or (one.fits, two.fits)
    # who begins changes from round to round; for more than one man it moves the outcome by less than 0.01 who does so in the first
    begun = [_fought(one, two, many, charge, leads) for leads in ((0, 1) if max(many) == 1 else (0,))]
    return Duel(*(sum(x) / len(begun) for x in zip(*begun)))
