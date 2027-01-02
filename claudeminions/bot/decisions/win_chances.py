"""Which forecast this player goes by, and what it says about the lands in reach. questions/fight_outcome.py works out the fights."""
from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import NamedTuple

from ...battles.battle_forecast import FORECASTS, Curve, Forecast
from ...dominions.order_file import Commander
from ..questions import attack_odds, fight_outcome, scouting
from ..questions.fight_outcome import Army
from .mage_strength import MAGE_STRENGTH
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


FORECAST = Part("forecast", "the odds of an army against whoever stands in a land, how often such odds win, and what they cost", scores="Odds, real attacks", usual="learned")


def _asks(by: Forecast):
    """A version that asks this forecaster of battles/battle_forecast.py, and adds up strength where nobody has looked."""
    def version(m: Month, us: Army, foe: Foe) -> Guess:
        known = foe.share and foe.units
        return Guess(replace(by, play=m.dials.play).odds(us.line, foe.line(), foe.ground) if known else fight_outcome.by_strength(us, foe, m.dials.crowding), by.curve)
    return version


for _name, _by in FORECASTS.items():            # "raw": the rules, with blend and curve fitted anew. "taught": and what recorded fights taught
    FORECAST.version(_name)(_asks(_by))


@FORECAST.version("learned")
def learned(m: Month, us: Army, foe: Foe) -> Guess:
    """The average over all garrisons that the reports allow, or over those that may stand anywhere, each fight as learned_fight.py knows it.
    There is no dial for doubt. It has seen no armies of nations, so those are left to `taught`."""
    now, row = m.view.reports.get(foe.land), m.memory.get("seen", {}).get(str(foe.land))
    if foe.ground.nation:
        return _asks(FORECASTS["taught"])(m, us, foe)
    beaten = m.guard.get(str(foe.land))
    plain = fight_outcome.Foe.of(m.view, foe.land, m.dials.unknown, 0, 1, beaten)
    times = max(1.0, plain.crowd / max(1, plain.units * fight_outcome.UNSEEN))     # more on a throne, or if they beat us once
    known = scouting.remembered(row, now.scouted.kinds if now and now.scouted else row.get("named", ())) if isinstance(row, dict) else scouting.Known()
    looks_empty = known == scouting.Known() and bool(now) and "border" in now.seen and m.view.orders.turn > 1     # nothing is reported in the first turn
    asked = m.fights                                                                # a month asks about the same army and land many times
    key = tuple(us.line), us.men, known, looks_empty, round(times, 2), foe.ground
    if key not in asked:
        there = scouting.hidden() if looks_empty else scouting.possible(known)
        lot = [scouting.sized(g, g.units * times) if times > 1 else g for g in there]
        asked[key] = Guess(*attack_odds.reckoned(us.line, lot, us.men, foe.ground))
    return asked[key]


def care(m: Month, t: Target) -> float:
    """How much better the odds must be because nobody has looked. Odds averaged over who may be there have that in them already."""
    return 1 if t.sure or isinstance(t.curve, attack_odds.Reckoned) else m.dials.unseen_care


def open_to_us(m: Month, land: int) -> bool:
    """Whether we could attack it at all: not ours, and no treaty in the way."""
    return land not in m.view.mine and m.view.treaties.get(m.view.holders.get(land) or 0, 0) >= 0


def army(m: Month, team: list[Commander], more: Counter = Counter()) -> Army:
    """These commanders with their soldiers and with the mages who go along."""
    us, aid = Army.of(m.view, team, more), MAGE_STRENGTH(m, team, more)
    return us if aid == 1 else replace(us, aid=aid)


def against(m: Month, us: Army, foe: Foe) -> Target:
    """How this army would fare against those."""
    n, now = foe.land, m.view.reports.get(foe.land)
    looked = bool(now and now.scouted) or n in m.view.counted
    guess = FORECAST(m, us, foe)
    units = round(getattr(guess.curve, "units", foe.units))
    return Target(n, units, guess.odds * us.aid, guess.curve, m.view.holders.get(n), looked or str(n) in m.guard, bool(now and now.throne))


def targets(m: Month, team: list[Commander], start: int = 0, more: Counter = Counter()) -> list[Target]:
    """What this army could attack this month, or could if it stood in *start*, with *more* soldiers if you like. Best odds first."""
    us = army(m, team, more)
    out = [against(m, us, Foe.of(m, n)) for n in Range(m).near(team, start, more) if open_to_us(m, n)]
    return sorted(out, key=lambda t: -t.odds)


def joined(m: Month, teams: Sequence[Sequence[Commander]]) -> list[Target]:
    """What several armies in different lands could attack together this month. Each goes its own way, and all fight there as one."""
    us = army(m, [c for team in teams for c in team])
    lands = set.intersection(*(set(Range(m).near(team)) for team in teams))
    return sorted((against(m, us, Foe.of(m, n)) for n in sorted(lands) if open_to_us(m, n)), key=lambda t: -t.odds)


def target(m: Month, team: list[Commander], land: int, start: int = 0) -> Target | None:
    """The same for one land, if it is in reach."""
    return next((t for t in targets(m, team, start) if t.land == land), None)
