"""The soldiers of soldier_battle.py: what somebody brings to a battle, what becomes of him in it, and the dice."""
from __future__ import annotations

import random
from dataclasses import dataclass
from functools import lru_cache
from itertools import accumulate
from typing import NamedTuple

from ..dominions import game_tables
from . import matchups

BLOW = 7500                         # ticks from one blow to the next, which is a round
DEAD = 100                          # in the game's count of troubles a dead man is worth so many wounded
FEW = 4                             # squads of so many are tested whenever one of them is hurt


@dataclass(frozen=True)
class Rules:
    """What neither the manual nor the log settles."""
    favour: float = 0.0             # blows of the independents, on top of their skill
    home: float = 0.5               # independents are a little braver than their kind
    rough: float = -2.0             # and the undisciplined among them less so
    stray: float = 1.0              # how far arrows stray
    breath: float = 1.0             # what a blow tires, next to the armour
    easing: float = 0.5             # the share of the harassment that is left a round later
    tread: float = 0.625            # a step into a square full of enemies takes so much longer than a step
    hold: int = 16000               # when those who hold set off
    # what the game's logs settled later (docs/dominions/battle-rules.md); off, because the forecasts were fitted without
    mixed: bool = False             # several types in one squad share one courage, and break together
    ordered: bool = False           # only those told to fire shoot, and late those who held; otherwise whoever has a bow or javelin
    own: bool = False               # everybody shoots at the enemy nearest to him, not at the squad that his own goes for
    places: bool = False            # a blow meets a place of the body within reach, armour can fail, shields break, own encumbrance tires
    herd: bool = False              # a squad keeps going for the enemy closest to its first soldier; otherwise whoever is close picks their own
    wild: bool = False              # the undisciplined take no orders and no formation, unless their leader has them on a tight rein
    landed: bool = False            # fliers who came down beside the enemy forget whom they were sent at and go for the closest
    lined: bool = False             # every commander of the independents has his squads where the game puts them (garrison_lines.py)
    flight: bool = False            # who loses heart runs for the edge, and can be cut down on the way; otherwise he is gone at once
    hearts: bool = False            # the morale of squad_morale.py, and being below half is a small worry to each squad, not a test for all


RULES = Rules()
GAME = Rules(hold=2 * BLOW, mixed=True, ordered=True, places=True, herd=True, wild=True, landed=True, lined=True, flight=True, hearts=True)


class Half(NamedTuple):
    """A rider, a horse, one of the crew behind the rider, or somebody on foot."""
    health: int
    size: int
    attack: int
    nimble: int
    armour: float
    parry: int
    guard: int
    burden: float
    arms: tuple
    ethereal: bool
    covered: tuple[int, ...]        # its armour at the head, chest, arms and legs
    tiring: int


class Body(NamedTuple):
    halves: tuple[Half, ...]
    size: int
    step: int                       # ticks
    slant: int
    morale: int
    rough: bool
    flies: bool
    tramples: bool
    precision: int
    bows: tuple
    crew: tuple                     # what those behind the rider shoot, on the move
    gold: int
    casts: bool
    stands_up: bool                 # when he falls, once


@lru_cache(None)
def half(number: int) -> Half:
    k = game_tables.kind(number)
    armour, parry = k.cover
    arms = tuple(a for a in k.arsenal if not a.far)
    return Half(k.health, k.size, k.attack, k.nimble, armour, parry, k.guard, k.burden, arms, matchups.ETHEREAL in k.flags,
                tuple(k.cover_by_place.values()), k.tiring)


@lru_cache(None)
def body(number: int) -> Body:
    k = game_tables.kind(number)
    halves = [k, k.rides, *k.crew] if k.rides else [k]
    ticks = max(10, 10000 // max(1, k.pace))
    return Body(tuple(half(h.number) for h in halves), max(h.size for h in halves), ticks, ticks * 3 // 2, k.morale,
                "undisciplined" in k.abilities,
                any(h.flies for h in halves), any(h.tramples for h in halves), k.precision, tuple(a for a in k.arsenal if a.far),
                tuple((h.precision, a) for h in k.crew for a in h.arsenal if a.far),
                game_tables.gold(number), bool(k.magic or k.holy), k.stands_up)


class Spot(NamedTuple):
    x: int
    y: int


@lru_cache(64)
def _thrown(seed: int, many: int) -> tuple[list[int], tuple]:
    """So many gaps, and where chance stands after them. The same few seeds are used all the time."""
    dice = random.Random(seed)
    gaps, odds = zip(*matchups.GAP.items())
    return dice.choices(gaps, odds, k=many), dice.getstate()


SIDES, ODDS = tuple(matchups._roll()), tuple(accumulate(matchups._roll().values()))


class Dice:
    """The game's dice, thrown beforehand."""
    def __init__(self, seed: int, many: int = 1 << 14):
        self.gaps, state = _thrown(seed, many)
        self.random = random.Random()
        self.random.setstate(state)
        self.at, self.many = 0, many

    def gap(self) -> int:
        """How far one roll ends up above another."""
        self.at = (self.at + 1) % self.many
        return self.gaps[self.at]

    def roll(self) -> int:
        """One roll by itself, for where it matters how low it is."""
        return self.random.choices(SIDES, cum_weights=ODDS)[0]


class Squad:
    __slots__ = ("body", "side", "order", "target", "chief", "men", "aim", "many", "fell", "hurt", "nerve", "morale", "soars",
                 "behind", "stays", "holds", "fires", "mate", "mixed", "told")

    def __init__(self, body: Body, side: int, order: str, target: str, chief: bool, nerve: float, soars: bool, mate: int | None = None):
        """With *mate* they are not a squad, but stand in that one."""
        self.body, self.side, self.order, self.target, self.chief = body, side, order, target, chief
        self.men, self.aim, self.many, self.fell, self.hurt = [], None, 0, 0, 0
        self.nerve, self.morale, self.soars, self.behind = nerve, body.morale + nerve, soars, None
        self.mate, self.mixed, self.told = mate, False, -BLOW
        self.stays, self.holds, self.fires = order in ("stay behind troops", "guard commander"), order.startswith("hold"), order.startswith("fire")

    def average(self, up: list[Man]) -> float:
        """The courage of a mixed squad: the mean of those still there. When the timid are dead the others stand firmer."""
        return int(sum(m.body.morale for m in up) / len(up) + self.nerve + 0.5)

    def tested(self, up: int, dead: int = 1, more: int = 0) -> bool:
        """Whether its nerve is tested this round. The rule is the game's: it fits every one of 4,550 cases in its logs. In a small squad
        somebody *dead* counts as many wounded: a hundred, by those logs.
        *more* is trouble from elsewhere: 1 for every squad while less than half of its army is left."""
        if up <= FEW and dead * self.fell + self.hurt + more >= max(1, up // 2):
            return True
        gone = min(40, max(10, 5 * (self.morale - 5)))          # the braver, the more of them have to be gone
        return (self.fell > 0 or self.hurt + more > up // 2) and 100 * (self.many - up) >= gone * self.many


class Man:
    __slots__ = ("squad", "body", "soars", "side", "x", "y", "health", "tired", "pressed", "since", "shots", "darts", "struck",
                 "threw", "fresh", "up", "runs", "foe", "aloft", "rose", "shield", "warded", "warding")

    def __init__(self, squad: Squad, at: tuple[int, int], own: Squad | None = None):
        """*own* are those of his type, if he stands in a mixed squad."""
        own = own or squad
        self.squad, self.body, self.soars, self.side = squad, own.body, own.soars, squad.side
        self.x, self.y = at
        self.health = [h.health for h in self.body.halves]
        self.tired, self.pressed, self.since = 0.0, [0.0] * len(self.health), [0] * len(self.health)   # rider and mount are harassed apart
        self.shield = 1.0                                       # what is left of its protection
        self.warded, self.warding = 0.0, 0                      # how much warding others off tells on him, and since when
        self.shots, self.darts = [a.shots for a in self.body.bows], [a.shots for _, a in self.body.crew]
        self.struck = self.threw = -BLOW
        self.fresh, self.up, self.runs, self.foe, self.aloft, self.rose = True, True, False, None, False, False

    def first(self) -> int:
        """Which of them is still alive, the mount aside; -1 if nobody is."""
        return 0 if self.health[0] > 0 else next((i for i in range(2, len(self.health)) if self.health[i] > 0), -1)
