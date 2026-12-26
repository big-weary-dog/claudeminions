"""How a fight would go: our odds against whoever stands in a land, and what such odds mean."""
from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, replace
from typing import NamedTuple

from .. import clash, gamedata, lineup, matchup
from ..forecast import FORECASTS, Curve, Forecast
from ..orders import Commander
from ..ask import strength
from . import garrisons
from .month import Month
from .parts import Part

UNSEEN = 1.2                # attack as if they were this many times stronger. Reports are right on average; see garrisons.py
DUG_IN = 1.34               # an attacker needs this much more for an even chance, so odds of 1 mean half the fights are won
THRONE_GUARD = 2.5          # who guards an unclaimed throne fights far better than their equipment says
# What "played" makes of a fight: 8,829 attacks on independents, and for nations only 61, so that is a rough guess
PLAYED = Forecast(blend=clash.Blend(0.72, 0.39, -0.38), curve=Curve(even=0.44, steep=1.25, few=0.42, nations=0.3))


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


@dataclass
class Army:
    """Ours, as a forecast sees it."""
    might: float                # by `strength.worth`
    bodies: Counter             # everyone by type, horses too, for `matchup`
    line: list                  # the squads, for `clash`
    men: int

    @classmethod
    def of(cls, view, team: list[Commander], more: Counter = Counter()) -> Army:
        """These commanders with their soldiers, and *more* if you like."""
        bodies = Counter(strength.bodies(view, team))
        bodies.update(matchup.riders({k: n * lineup.counts(k) for k, n in more.items()}))
        troops = Counter(u.kind for c in team for u in view.orders.army(c)) + more
        return cls(strength.army(view, team) + sum(strength.worth(k) * n for k, n in more.items()), bodies,
                   clash.drawn(troops, Counter(c.unit.kind for c in team)), sum(len(view.orders.army(c)) for c in team) + len(team) + sum(more.values()))


@dataclass
class Foe:
    """Whoever stands in a land, as far as we know."""
    land: int
    units: float                # how many to expect
    might: float                # by `strength.worth`, and more for what we could not see or have learnt the hard way
    crowd: float                # as many of them as that strength amounts to
    share: dict[int, float]     # the types among them, mages left out. Empty if nobody has looked

    @classmethod
    def of(cls, m: Month, land: int) -> Foe:
        view, dials, beaten = m.view, m.dials, m.guard.get(str(land))
        now = view.reports.get(land)
        seen = now.scouted if now else None
        units = view.averages.get(land, seen.units) if seen else dials.unknown
        met = view.counted.get(land) if seen else None                          # a battle showed us each of them
        casts = [k for k in met or seen.kinds if gamedata.kind(k).mage] if seen else []
        kinds = [k for k in met or seen.kinds if k not in casts] if seen else []
        share = {k: met[k] / sum(met[x] for x in kinds) if met else 1 / len(kinds) for k in kinds}
        each = sum(strength.mounted(k) * share[k] for k in kinds) if kinds else strength.FOE_WORTH
        foes = plain = units * (UNSEEN if seen else 1) * each
        foes = max(foes, (beaten or 0) * strength.PER_HEALTH)                   # who beat us once is no weaker than they look
        if seen and beaten is None:
            foes *= 1 + dials.glance * view.unsure.get(land, 0.3)
        if now and now.throne and view.holders.get(land) == 0:
            foes *= THRONE_GUARD
        if casts:
            foes *= dials.mage_fear
        return cls(land, units, foes, units * UNSEEN * foes / max(plain, 1), share)

    def line(self) -> list[clash.Group]:
        """They as `clash` wants them, with two leaders."""
        return [clash.wild(k, round(self.crowd * share, 1)) for k, share in self.share.items()] + [clash.chief(strength.LEADER, 2)]


FORECAST = Part("forecast", "the odds of an army against whoever stands in a land, how often such odds win, and what they cost", scores="Odds, real attacks", usual="taught")


@FORECAST.version("played")
def played(m: Month, us: Army, foe: Foe) -> Guess:
    """Each type against each other, and the fight played through in short, as far as we know who they are."""
    if not foe.share or not foe.units:
        return summed(m, us, foe)
    odds = matchup.margin(us.bodies, garrisons.garrison(m.view, foe.land, foe.crowd))
    if m.dials.play:
        odds = clash.blended(odds, clash.outlook(us.line, foe.line()).edge, m.dials.play, PLAYED.blend)
    return Guess(odds, PLAYED.curve)


@FORECAST.version("summed")
def summed(m: Month, us: Army, foe: Foe) -> Guess:
    """Our strength for each point of theirs, whoever they are."""
    return Guess(_strength(m, us, foe), PLAYED.curve)


def _strength(m: Month, us: Army, foe: Foe) -> float:
    crowd = min(1, 2.2 * us.men / max(1, foe.units * UNSEEN)) ** m.dials.crowding       # a handful gets surrounded, however good they are
    return crowd * us.might / max(DUG_IN * foe.might, 1)


def _asks(by: Forecast):
    """A version that asks this forecaster of players/forecast.py, and adds up strength where nobody has looked."""
    def version(m: Month, us: Army, foe: Foe) -> Guess:
        known = foe.share and foe.units
        return Guess(replace(by, play=m.dials.play).odds(us.line, foe.line()) if known else _strength(m, us, foe), by.curve)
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


def wanted(view, team: list[Commander], t: Target, odds: float) -> int:
    """How many more soldiers like the ones we have it takes to attack *t* at these odds. 0 if there are enough."""
    men = sum(len(view.orders.army(c)) for c in team)
    return max(0, math.ceil(men * (odds / max(t.odds, 0.01) - 1)))


def odds_words(odds: float, sure: bool) -> str:
    words = ("a sure thing" if odds >= 2 else "good odds" if odds >= 1.25 else "an even fight" if odds >= 0.9
             else "long odds" if odds >= 0.5 else "folly")
    return words if sure else f"perhaps {words}, but nobody has looked"
