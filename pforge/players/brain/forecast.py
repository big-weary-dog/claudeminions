"""Which forecast this player goes by, and what it says about the lands in reach. ask/fights.py works out the fights."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, replace
from typing import NamedTuple

from ..forecast import FORECASTS, Curve, Forecast
from ..orders import Commander
from ..ask import fights
from ..ask.fights import PLAYED, Army
from ..ask.fights import UNSEEN, odds_words, wanted      # noqa: F401  moved
from .month import Month
from .parts import Part


class Guess(NamedTuple):
    odds: float
    curve: Curve            # how often such odds win, and what they cost


@dataclass
class Target:
    land: int
    foes: int               # units expected there
    odds: float             # our strength for each point of theirs
    curve: Curve            # what such odds mean
    holder: int | None
    sure: bool              # whether scouts or a battle told us
    throne: bool = False


class Foe(fights.Foe):
    """Whoever stands in a land, as this player reckons them: by its dials, and by who has beaten it."""
    @classmethod
    def of(cls, m: Month, land: int) -> Foe:
        dials = m.dials
        return super().of(m.view, land, dials.unknown, dials.glance, dials.mage_fear, m.guard.get(str(land)))


FORECAST = Part("forecast", "the odds of an army against whoever stands in a land, how often such odds win, and what they cost", scores="Odds, real attacks", usual="taught")


@FORECAST.version("played")
def played(m: Month, us: Army, foe: Foe) -> Guess:
    """Each type against each other, and the fight played through in short, as far as we know who they are."""
    if not foe.share or not foe.units:
        return summed(m, us, foe)
    return Guess(fights.by_types(m.view, us, foe, m.dials.play), PLAYED.curve)


@FORECAST.version("summed")
def summed(m: Month, us: Army, foe: Foe) -> Guess:
    """Our strength for each point of theirs, whoever they are."""
    return Guess(fights.by_strength(us, foe, m.dials.crowding), PLAYED.curve)


def _asks(by: Forecast):
    """A version that asks this forecaster of players/forecast.py, and adds up strength where nobody has looked."""
    def version(m: Month, us: Army, foe: Foe) -> Guess:
        known = foe.share and foe.units
        return Guess(replace(by, play=m.dials.play).odds(us.line, foe.line()) if known else fights.by_strength(us, foe, m.dials.crowding), by.curve)
    return version


for _name, _by in FORECASTS.items():            # "raw": the rules, with blend and curve fitted anew. "taught": and what recorded fights taught
    FORECAST.version(_name)(_asks(_by))


def open_to_us(m: Month, land: int) -> bool:
    """Whether we could attack it at all: not ours, and no treaty in the way."""
    return land not in m.view.mine and m.view.treaties.get(m.view.holders.get(land) or 0, 0) >= 0


def against(m: Month, us: Army, foe: Foe) -> Target:
    """How this army would fare against those."""
    n, now = foe.land, m.view.reports.get(foe.land)
    return Target(n, round(foe.units), *FORECAST(m, us, foe), m.view.holders.get(n), bool(now and now.scouted or str(n) in m.guard), bool(now and now.throne))


def targets(m: Month, team: list[Commander], start: int = 0, more: Counter = Counter()) -> list[Target]:
    """What this army could attack this month, or could if it stood in *start*, with *more* soldiers if you like. Best odds first."""
    us = Army.of(m.view, team, more)
    out = [against(m, us, Foe.of(m, n)) for n in m.view.near(start or team[0].unit.province) if open_to_us(m, n)]
    return sorted(out, key=lambda t: -t.odds)


def target(m: Month, team: list[Commander], land: int, start: int = 0) -> Target | None:
    """The same for one land, if it is in reach."""
    return next((t for t in targets(m, team, start) if t.land == land), None)
