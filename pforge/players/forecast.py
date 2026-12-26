"""Who wins, and at what cost: the one question that everybody who plans a fight asks.

    ours, theirs = [troops(40, 30), chief(34)], [wild(22, 10), chief(34)]           # the groups and orders of clash.py
    TAUGHT(ours, theirs)                    # Outcome(win=0.93, lost=0.12, odds=3.6)
    KNOWN(ours, theirs)                     # the same if *theirs* is exactly who stands there, and not what a scout made of it
    RAW(ours, theirs, Ground(nation=True))  # the rules alone, without what recorded fights have taught, against another nation

A forecaster is anything that is called like this, so one can take the place of another. `FORECASTS` lists those we have, by name. All of them
are a `Forecast` with other parts: how armies are added up (matchup.py), how the fight plays out (clash.py), corrections learned from
recorded fights (lessons.py, with the table in lessons.json), and the curve from odds to a chance.
"""
from __future__ import annotations

import math
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import NamedTuple, Protocol

from . import clash, lineup, matchup
from .lessons import Lessons

MEN = 30                        # the odds hold for this many soldiers
MOST = 0.25                  # no fight that we win costs a greater share
BEATEN = 0.62                   # share of an army's gold lost with a lost battle: 636 staged fights


class Ground(NamedTuple):
    """Where the fight is. Terrain is not in here, because nobody has measured yet what it does."""
    nation: bool = False        # the land of another nation, and not of independents


class Outcome(NamedTuple):
    win: float                  # the chance that the attacker wins
    lost: float                 # the share of the attacker's gold that dies, on average
    odds: float                 # what the chance was worked out from: how many times as many as an even fight takes we bring


class Forecaster(Protocol):
    def __call__(self, ours: clash.Force, theirs: clash.Force, ground: Ground = Ground()) -> Outcome: ...


@dataclass(frozen=True)
class Curve:
    """From odds to the chance of winning. Fitted to recorded attacks: scripts/lessons.py prints the numbers for `RAW`, and writes those for `TAUGHT`."""
    even: float = 0.62          # odds at which half of our attacks are won
    steep: float = 2.15         # how fast that changes
    few: float = 0.26           # the same odds are worth less to fewer than `MEN` soldiers
    nations: float = 0.33        # and this much less against a nation
    dead: float = 0.24          # the share of the army that dies in a fight won at even odds, never more than MOST
    ease: float = 1.2           # how fast that falls as the odds rise. `scripts/growth.py losses` measures both

    def chance(self, odds: float, nation: bool = False, men: float = MEN) -> float:
        odds *= (self.nations if nation else 1) * (max(men, 1) / MEN) ** self.few
        return 1 / (1 + (self.even / odds) ** self.steep) if odds > 0 else 0.0

    def losses(self, odds: float, nation: bool = False, men: float = MEN) -> float:
        """The share of the army that such an attack costs on average."""
        p = self.chance(odds, nation, men)
        return p * self.toll(odds) + (1 - p) * BEATEN

    def toll(self, odds: float) -> float:
        """The share of the army that dies in a fight we win."""
        return min(MOST, self.dead / max(odds, 0.01) ** self.ease)

    def gain(self, odds: float, men: float, land: float, cost: float, blood: float, nation: bool = False) -> float:
        """What an attack is worth in gold: the land if we win it, less the soldiers it is expected to cost."""
        return self.chance(odds, nation, men) * land - self.losses(odds, nation, men) * cost * blood


CURVE = Curve()


@dataclass(frozen=True)
class Forecast:
    """The forecaster we have. *lessons* gives a logarithm to add to the odds, or is None."""
    lessons: Callable[[clash.Force, clash.Force], float] | None = None
    play: float = 1.0           # how far to trust a fight played through over adding up both sides
    blend: clash.Blend = clash.BLEND
    curve: Curve = CURVE
    weights: matchup.Weights = matchup.WEIGHTS
    tuning: clash.Tuning = field(default=clash.TUNING)

    def parts(self, ours: clash.Force, theirs: clash.Force) -> tuple[float, float]:
        """The two numbers our odds are made of: the logarithm of both sides added up, and how the fight plays out."""
        odds = matchup.margin(_bodies(ours, lineup.counts), _bodies(theirs, lambda kind: 1), self.weights)
        return math.log(max(0.01, odds)), clash.outlook(ours, theirs, self.tuning).edge

    def odds(self, ours: clash.Force, theirs: clash.Force) -> float:
        return self.weigh(*self.parts(ours, theirs), ours, theirs)

    def weigh(self, added: float, edge: float, ours: clash.Force, theirs: clash.Force) -> float:
        """One number from the two parts and from what was learned about these soldiers."""
        return clash.blended(math.exp(added), edge, self.play, self.blend) * math.exp(self.lessons(ours, theirs) if self.lessons else 0)

    def __call__(self, ours: clash.Force, theirs: clash.Force, ground: Ground = Ground()) -> Outcome:
        odds, men = self.odds(ours, theirs), sum(g.count for g in ours if not g.chief)
        return Outcome(self.curve.chance(odds, ground.nation, men), self.curve.losses(odds, ground.nation, men), odds)


def taught(lessons: Lessons) -> Forecast:
    """The forecaster with corrections from recorded fights, and with the blend and the curve that go with them."""
    return Forecast(lessons, blend=clash.Blend(**lessons.about["blend"]), curve=Curve(**lessons.about["curve"]))


def _bodies(side: clash.Force, times: Callable[[int], float]) -> dict[int, float]:
    """How many of each type, horses and leaders included."""
    out: Counter = Counter()
    for g in side:
        out[g.kind] += g.count * (1 if g.chief else times(g.kind))
    return matchup.riders(out)


RAW = Forecast()
TAUGHT = taught(Lessons.read())
# For armies known to a man: lessons and curve from true garrisons only, by scripts/odds_learn.py. `TAUGHT` learned from what scouts had said, so
# its curve is flatter by the doubt about who stands there. Not among `FORECASTS`, because it would be too sure of itself about a scout's guess:
# ask/chances.py asks it about every garrison that could be there, and averages.
KNOWN = taught(Lessons.read(Path(__file__).with_name("known.json")))
FORECASTS: dict[str, Forecaster] = {"raw": RAW, "taught": TAUGHT}
