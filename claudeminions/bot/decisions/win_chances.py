"""Which forecast this player goes by, and what it says about the lands in reach. questions/fight_outcome.py works out the fights."""
from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, replace
from typing import NamedTuple

from ...battles import unit_roles
from ...battles.battle_forecast import FORECASTS, KNOWN, TAUGHT, Curve, Forecast
from ...dominions import game_tables
from ...dominions.order_file import Commander
from ..questions import attack_odds, fight_outcome, scouting, unscouted_lands
from ..questions.fight_outcome import PLAYED, Army
from . import formations
from .march_range import MARCHING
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


@FORECAST.version("played")
def played(m: Month, us: Army, foe: Foe) -> Guess:
    """Each type against each other, and the fight played through in short, as far as we know who they are."""
    if not foe.share or not foe.units:
        return summed(m, us, foe)
    return Guess(fight_outcome.by_types(m.view, us, foe, m.dials.play), PLAYED.curve)


@FORECAST.version("summed")
def summed(m: Month, us: Army, foe: Foe) -> Guess:
    """Our strength for each point of theirs, whoever they are."""
    return Guess(fight_outcome.by_strength(us, foe, m.dials.crowding), PLAYED.curve)


def _asks(by: Forecast):
    """A version that asks this forecaster of battles/battle_forecast.py, and adds up strength where nobody has looked."""
    def version(m: Month, us: Army, foe: Foe) -> Guess:
        known = foe.share and foe.units
        return Guess(replace(by, play=m.dials.play).odds(us.line, foe.line()) if known else fight_outcome.by_strength(us, foe, m.dials.crowding), by.curve)
    return version


for _name, _by in FORECASTS.items():            # "raw": the rules, with blend and curve fitted anew. "taught": and what recorded fights taught
    FORECAST.version(_name)(_asks(_by))


@FORECAST.version("parted")
def parted(m: Month, us: Army, foe: Foe) -> Guess:
    """Scouting and battle apart: the average chance against all garrisons that the reports allow, each as if known to a man. No dial for doubt."""
    now, row = m.view.reports.get(foe.land), m.memory.get("seen", {}).get(str(foe.land))
    if not (now and now.scouted):                           # `spread` asks again about each garrison that could be there
        return Guess(KNOWN.odds(us.line, foe.line()), KNOWN.curve) if foe.share else spread(m, us, foe)
    if not isinstance(row, dict) or (row["holder"] or 0) > 4 or not foe.share:
        return _asks(TAUGHT)(m, us, foe)                    # what we learned about garrisons says nothing about the armies of nations
    known, plain = scouting.remembered(row, now.scouted.kinds), fight_outcome.Foe.of(m.view, foe.land, 0, 0, 1, m.guard.get(str(foe.land)))
    times = plain.crowd / max(1, plain.units * fight_outcome.UNSEEN)               # more than 1 on a throne, or if they beat us once
    asked = m.__dict__.setdefault("parted", {})             # a month asks about the same army and land many times
    key = tuple(us.line), us.men, known, round(times, 2)
    if key not in asked:
        lot = [scouting.sized(g, g.units * times) if times > 1 else g for g in scouting.possible(known)]
        asked[key] = Guess(*attack_odds.spread(us.line, lot, us.men))
    return asked[key]


UNSEEN = Part("unseen", "the odds against a land that no scout has looked at this month", scores="Odds, real attacks", usual="average")


@UNSEEN.version("average")
def average(m: Month, us: Army, foe: Foe) -> Guess:
    """Like any land: one garrison of `unknown` ordinary units, and the odds count for `unseen_care` less in `care`."""
    return FORECAST(m, us, foe)


@UNSEEN.version("spread")
def spread(m: Month, us: Army, foe: Foe) -> Guess:
    """The chance averaged over the garrisons that could be there, as questions/unscouted_lands.py knows them: no `unknown` and no `unseen_care`."""
    now = m.view.reports.get(foe.land)
    throne = bool(now and now.throne and m.view.holders.get(foe.land) == 0)
    beaten = m.guard.get(str(foe.land))
    known = m.__dict__.setdefault("spreads", {})          # the same army meets the same garrisons in every unseen land
    key = tuple(us.line), us.might, us.men, tuple(sorted(us.bodies.items())), throne, beaten
    if key not in known:
        lot = unscouted_lands.foes(foe.land, throne, m.dials.mage_fear, beaten)
        guesses = [FORECAST(m, us, x) for x in lot]
        units = sum(x.units for x in lot) / len(lot)
        known[key] = Guess(*unscouted_lands.averaged(guesses[0].curve, [g.odds for g in guesses], units, us.men))
    return known[key]


CREDIT = Part("credit", "how much better the odds are because of how our soldiers will stand, which no forecast knows", scores="Odds, real attacks")
# By how much the logarithm of won against lost grows with 2 and 3 squads of fliers, all else being the same. 10,600 staged fights of 21 armies
# against 158 garrisons say 0.53 +- 0.08 and 0.87 +- 0.09 next to `taught`; this is less on purpose, for the garrisons were known to a man there.
# Most of it comes from garrisons with 25 or more men to a leader (1.0 and 1.5, others 0.2 and 0.45), but those held back show little of that.
SQUADS = {2: 0.35, 3: 0.6}
# The same for `formation=throwing`. 4,200 staged fights of 208 armies, each against another garrison, say 0.55 +- 0.27 next to `taught`,
# but most garrisons had a mage or priest, who are too easy to beat in staged fights. The 39 armies that met none say 0.26 +- 0.39.
THROWING = 0.25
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


@CREDIT.version("javelins")
def javelins(m: Month, us: Army, foe: Foe, curve: Curve) -> float:
    """More for a line with javelin men against barbarians and tribes, as `formation=throwing` draws them up. This does not look whether that
    version is on. The men count as shared out evenly among the captains."""
    heads = [g for g in us.line if g.chief]
    captains = sum(g.count for g in heads)
    if (m.view.holders.get(foe.land) or 0) > 4 or not captains:
        return 1.0
    leads = min(game_tables.kind(g.kind).leads for g in heads)
    each: Counter = Counter()
    for g in us.line:
        each[g.kind] += 0 if g.chief else g.count / captains
    return math.exp(THROWING / curve.steep) if formations.worth_throwing(each, leads, foe.share) else 1.0


def care(m: Month, t: Target) -> float:
    """How much better the odds must be because nobody has looked. Odds averaged over who may be there have that in them already."""
    return 1 if t.sure or isinstance(t.curve, unscouted_lands.Spread) else m.dials.unseen_care


def open_to_us(m: Month, land: int) -> bool:
    """Whether we could attack it at all: not ours, and no treaty in the way."""
    return land not in m.view.mine and m.view.treaties.get(m.view.holders.get(land) or 0, 0) >= 0


def against(m: Month, us: Army, foe: Foe) -> Target:
    """How this army would fare against those."""
    n, now = foe.land, m.view.reports.get(foe.land)
    looked = bool(now and now.scouted)
    guess = (FORECAST if looked else UNSEEN)(m, us, foe)
    guess = guess._replace(odds=guess.odds * CREDIT(m, us, foe, guess.curve))
    units = round(getattr(guess.curve, "units", foe.units))
    return Target(n, units, *guess, m.view.holders.get(n), looked or str(n) in m.guard, bool(now and now.throne))


def targets(m: Month, team: list[Commander], start: int = 0, more: Counter = Counter()) -> list[Target]:
    """What this army could attack this month, or could if it stood in *start*, with *more* soldiers if you like. Best odds first."""
    us = Army.of(m.view, team, more)
    out = [against(m, us, Foe.of(m, n)) for n in MARCHING(m).near(team, start, more) if open_to_us(m, n)]
    return sorted(out, key=lambda t: -t.odds)


def target(m: Month, team: list[Commander], land: int, start: int = 0) -> Target | None:
    """The same for one land, if it is in reach."""
    return next((t for t in targets(m, team, start) if t.land == land), None)
