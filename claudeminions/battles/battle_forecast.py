"""Who wins, and at what cost: the one question that everybody who plans a fight asks.

    ours, theirs = [troops(40, 30), chief(34)], [wild(22, 10), chief(34)]           # the groups and orders of quick_battle.py
    TAUGHT(ours, theirs)                    # Outcome(win=0.93, lost=0.12, odds=3.6)
    KNOWN(ours, theirs)                     # the same if *theirs* is exactly who stands there, and not what a scout made of it
    RAW(ours, theirs, Ground(nation=True))  # the rules alone, without what recorded fights have taught, against another nation

A forecaster is anything that is called like this, so one can take the place of another. `FORECASTS` lists those we have, by name. All of them
are a `Forecast` with other parts: how armies are added up (matchups.py), how the fight plays out (quick_battle.py), corrections learned from
recorded fights (unit_lessons.py, with the table in lessons.json), and the curve from odds to a chance.
"""
from __future__ import annotations

import math
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import NamedTuple, Protocol

from . import matchups, quick_battle, unit_roles
from .quick_battle import GROUND, Ground
from .unit_lessons import Lessons

MEN = 30                        # the odds hold for this many soldiers
BEATEN = 0.62                   # share of an army's gold lost with a lost battle, whatever the odds: 636 staged fights


class Outcome(NamedTuple):
    win: float                  # the chance that the attacker wins
    lost: float                 # the share of the attacker's gold that dies, on average
    odds: float                 # what the chance was worked out from: how many times as many as an even fight takes we bring


class Forecaster(Protocol):
    def __call__(self, ours: quick_battle.Force, theirs: quick_battle.Force, ground: Ground = GROUND) -> Outcome: ...


@dataclass(frozen=True)
class Curve:
    """From odds to the chance of winning. The numbers here are those for `RAW`, fitted to recorded attacks: scripts/learn_unit_lessons.py prints them.
    `TAUGHT` and `KNOWN` have their own, written with their tables: see the end of this file."""
    even: float = 0.62          # odds at which half of our attacks are won
    steep: float = 2.15         # how fast that changes
    few: float = 0.26           # the same odds are worth less to fewer than `MEN` soldiers
    nations: float = 0.33        # and this much less against a nation
    dead: float = 0.24          # the share of the army that dies in a fight won at even odds
    ease: float = 1.2           # how fast that falls as the odds rise. `scripts/measure_expansion.py losses` measures both, and `size`
    most: float = 0.25          # and no fight that we win costs a greater share
    size: float = 0.0           # how fast it grows with the army: a handful that wins loses a smaller share than a host at the same odds
    beaten: float = BEATEN      # the share that dies in a fight lost at even odds
    spared: float = 0.0         # how fast that falls as the odds rise

    def chance(self, odds: float, nation: bool = False, men: float = MEN) -> float:
        odds *= (self.nations if nation else 1) * (max(men, 1) / MEN) ** self.few
        return 1 / (1 + (self.even / odds) ** self.steep) if odds > 0 else 0.0

    def losses(self, odds: float, nation: bool = False, men: float = MEN) -> float:
        """The share of the army that such an attack costs on average."""
        p = self.chance(odds, nation, men)
        return p * self.toll(odds, men) + (1 - p) * self.wreck(odds)

    def toll(self, odds: float, men: float = MEN) -> float:
        """The share of the army that dies in a fight we win."""
        return min(self.most, self.dead / max(odds, 0.01) ** self.ease * (max(men, 1) / MEN) ** self.size)

    def wreck(self, odds: float) -> float:
        """The share of the army that dies in a fight we lose."""
        return min(1.0, self.beaten / max(odds, 0.01) ** self.spared)

    def gain(self, odds: float, men: float, land: float, cost: float, blood: float, nation: bool = False) -> float:
        """What an attack is worth in gold: the land if we win it, less the soldiers it is expected to cost."""
        return self.chance(odds, nation, men) * land - self.losses(odds, nation, men) * cost * blood


CURVE = Curve()


@dataclass(frozen=True)
class Forecast:
    """The forecaster we have. *lessons* gives a logarithm to add to the odds, or is None."""
    lessons: Callable[[quick_battle.Force, quick_battle.Force], float] | None = None
    play: float = 1.0           # how far to trust a fight played through over adding up both sides
    blend: quick_battle.Blend = quick_battle.BLEND
    curve: Curve = CURVE
    weights: matchups.Weights = matchups.WEIGHTS
    tuning: quick_battle.Tuning = field(default=quick_battle.TUNING)

    def parts(self, ours: quick_battle.Force, theirs: quick_battle.Force, ground: Ground = GROUND) -> tuple[float, float]:
        """The two numbers our odds are made of: the logarithm of both sides added up, and how the fight plays out."""
        odds = matchups.margin(_bodies(ours, unit_roles.counts), _bodies(theirs, lambda kind: 1), self.weights)
        return math.log(max(0.01, odds)), quick_battle.outlook(ours, theirs, self.tuning, ground).edge

    def odds(self, ours: quick_battle.Force, theirs: quick_battle.Force, ground: Ground = GROUND) -> float:
        return self.weigh(*self.parts(ours, theirs, ground), ours, theirs)

    def weigh(self, added: float, edge: float, ours: quick_battle.Force, theirs: quick_battle.Force) -> float:
        """One number from the two parts and from what was learned about these soldiers."""
        return quick_battle.blended(math.exp(added), edge, self.play, self.blend) * math.exp(self.lessons(ours, theirs) if self.lessons else 0)

    def __call__(self, ours: quick_battle.Force, theirs: quick_battle.Force, ground: Ground = GROUND) -> Outcome:
        odds, men = self.odds(ours, theirs, ground), quick_battle.men(ours)
        return Outcome(self.curve.chance(odds, ground.nation, men), self.curve.losses(odds, ground.nation, men), odds)


def taught(lessons: Lessons) -> Forecast:
    """The forecaster with corrections from recorded fights, and with the blend and the curve that go with them."""
    return Forecast(lessons, blend=quick_battle.Blend(**lessons.about["blend"]), curve=Curve(**lessons.about["curve"]))


def _bodies(side: quick_battle.Force, times: Callable[[int], float]) -> dict[int, float]:
    """How many of each type, horses and leaders included."""
    out: Counter = Counter()
    for g in side:
        out[g.kind] += g.count * (1 if g.chief else times(g.kind))
    return matchups.riders(out)


RAW = Forecast()
TAUGHT = taught(Lessons.read())
# Both tables are made in two steps, in this order: from recorded attacks (scripts/learn_unit_lessons.py for `TAUGHT`, scripts/learn_odds.py for `KNOWN`), which
# starts a table anew, and then from staged fights on top of that (scripts/learn_staged_fights.py, once for both).
# `KNOWN` is for armies known to a man: lessons and curve from true garrisons only. `TAUGHT` learned from what scouts had said, so its curve is
# flatter by the doubt about who stands there. `KNOWN` is not among `FORECASTS`, because it would be too sure of itself about a scout's guess:
# questions/attack_odds.py asks it about every garrison that could be there, and averages.
KNOWN = taught(Lessons.read(Path(__file__).parent / "learned" / "unit_lessons_for_odds.json"))
FORECASTS: dict[str, Forecaster] = {"raw": RAW, "taught": TAUGHT}
