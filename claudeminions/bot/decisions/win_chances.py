"""Which forecast this player goes by, and what it says about the lands in reach. questions/fight_outcome.py works out the fights."""
from __future__ import annotations

import math
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import NamedTuple

from ...battles import unit_roles
from ...battles.battle_forecast import FORECASTS, Curve, Forecast
from ...dominions import game_tables
from ...dominions.order_file import Commander
from ..questions import fight_outcome
from ..questions.fight_outcome import Army
from .march_range import Range
from .month import Month
from .swappable_parts import Part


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


class Foe(fight_outcome.Foe):
    """Whoever stands in a land, as this player reckons them: by its dials, and by who has beaten it."""
    @classmethod
    def of(cls, m: Month, land: int) -> Foe:
        dials = m.dials
        return super().of(m.view, land, dials.unknown, dials.glance, dials.mage_fear, m.guard.get(str(land)))


FORECAST = Part("forecast", "the odds of an army against whoever stands in a land, how often such odds win, and what they cost", scores="Odds, real attacks", usual="taught")


def _asks(by: Forecast):
    """A version that asks this forecaster of battles/battle_forecast.py, and adds up strength where nobody has looked."""
    def version(m: Month, us: Army, foe: Foe) -> Guess:
        known = foe.share and foe.units
        return Guess(replace(by, play=m.dials.play).odds(us.line, foe.line(), foe.ground) if known else fight_outcome.by_strength(us, foe, m.dials.crowding), by.curve)
    return version


for _name, _by in FORECASTS.items():            # "raw": the rules, with blend and curve fitted anew. "taught": and what recorded fights taught
    FORECAST.version(_name)(_asks(_by))


CREDIT = Part("credit", "how much better the odds are because of how our soldiers will stand, which no forecast knows", scores="Odds, real attacks")
# By how much the logarithm of won against lost grows with 2 and 3 squads of fliers, all else being the same. 10,600 staged fights of 21 armies
# against 158 garrisons say 0.53 +- 0.08 and 0.87 +- 0.09 next to `taught`; this is less on purpose, for the garrisons were known to a man there.
# Most of it comes from garrisons with 25 or more men to a leader (1.0 and 1.5, others 0.2 and 0.45), but those held back show little of that.
SQUADS = {2: 0.35, 3: 0.6}
ENOUGH = 20                     # men. Nobody has staged it with fewer


@CREDIT.version("none")
def as_it_is(m: Month, us: Army, foe: Foe, curve: Curve) -> float:
    return 1.0


@CREDIT.version("squads")
def squads(m: Month, us: Army, foe: Foe, curve: Curve) -> float:
    """More for fliers who go for the commanders of independents, alone or beside archers, by the squads that `formation=shared` makes of them.
    This does not look whether that version is on. The men count as shared out evenly among the captains."""
    men, heads = [g for g in us.line if not g.chief], [g for g in us.line if g.chief]
    roles = {unit_roles.role(g.kind) for g in men}
    count, captains = sum(g.count for g in men if unit_roles.role(g.kind) == "fly"), sum(g.count for g in heads)
    if (m.view.holders.get(foe.land) or 0) > 4 or not captains or count < ENOUGH or not roles <= {"fly", "shoot"}:
        return 1.0
    n = sum(g.count * unit_roles.shares(count / captains, unit_roles.easy(game_tables.kind(g.kind).leads) - len(roles) + 1) for g in heads)
    return math.exp(SQUADS.get(min(n, max(SQUADS)), 0) / curve.steep)


def care(m: Month, t: Target) -> float:
    """How much better the odds must be because nobody has looked."""
    return 1 if t.sure else m.dials.unseen_care


def open_to_us(m: Month, land: int) -> bool:
    """Whether we could attack it at all: not ours, and no treaty in the way."""
    return land not in m.view.mine and m.view.treaties.get(m.view.holders.get(land) or 0, 0) >= 0


def against(m: Month, us: Army, foe: Foe) -> Target:
    """How this army would fare against those."""
    n, now = foe.land, m.view.reports.get(foe.land)
    looked = bool(now and now.scouted) or n in m.view.counted
    guess = FORECAST(m, us, foe)
    guess = guess._replace(odds=guess.odds * CREDIT(m, us, foe, guess.curve))
    units = round(getattr(guess.curve, "units", foe.units))
    return Target(n, units, *guess, m.view.holders.get(n), looked or str(n) in m.guard, bool(now and now.throne))


def targets(m: Month, team: list[Commander], start: int = 0, more: Counter = Counter()) -> list[Target]:
    """What this army could attack this month, or could if it stood in *start*, with *more* soldiers if you like. Best odds first."""
    us = Army.of(m.view, team, more)
    out = [against(m, us, Foe.of(m, n)) for n in Range(m).near(team, start, more) if open_to_us(m, n)]
    return sorted(out, key=lambda t: -t.odds)


def joined(m: Month, teams: Sequence[Sequence[Commander]]) -> list[Target]:
    """What several armies in different lands could attack together this month. Each goes its own way, and all fight there as one."""
    us = Army.of(m.view, [c for team in teams for c in team])
    lands = set.intersection(*(set(Range(m).near(team)) for team in teams))
    return sorted((against(m, us, Foe.of(m, n)) for n in sorted(lands) if open_to_us(m, n)), key=lambda t: -t.odds)


def target(m: Month, team: list[Commander], land: int, start: int = 0) -> Target | None:
    """The same for one land, if it is in reach."""
    return next((t for t in targets(m, team, start) if t.land == land), None)
