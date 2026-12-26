"""How a fight would go: our odds against whoever stands in a land, and what such odds mean."""
from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass

from .. import clash, gamedata, lineup, matchup
from ..orders import Commander
from . import garrisons, strength
from .month import Month
from .parts import Part

UNSEEN = 1.2                # attack as if they were this many times stronger. Reports are right on average; see garrisons.py
DUG_IN = 1.34               # an attacker needs this much more for an even chance, so odds of 1 mean half the fights are won
THRONE_GUARD = 2.5          # who guards an unclaimed throne fights far better than their equipment says
EVEN, STEEP = 0.44, 1.25       # odds at which half of our attacks are won, and how fast that changes: 8,829 attacks on independents
MEN, FEW = 30, 0.42             # the odds hold for this many soldiers, and flatter fewer of them: the same attacks
AGAINST_NATIONS = 0.3           # the same odds are worth this much less against a nation: only 61 attacks, so a rough guess
BEATEN = 0.62                   # share of an army's gold lost with a lost battle: 636 staged fights


@dataclass
class Target:
    land: int
    foes: int               # units expected there
    odds: float             # our strength for each point of theirs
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


FORECAST = Part("forecast", "the odds of an army against whoever stands in a land: 1 is about even", scores="Odds, real attacks")
OUTCOME = Part("outcome", "what odds mean: how often such an attack is won, and the share of the army it costs", scores="Odds, real attacks")


@FORECAST.version("played")
def played(m: Month, us: Army, foe: Foe) -> float:
    """Each type against each other, and the fight played through in short, as far as we know who they are."""
    if not foe.share or not foe.units:
        return summed(m, us, foe)
    odds = matchup.margin(us.bodies, garrisons.garrison(m.view, foe.land, foe.crowd))
    if not m.dials.play:
        return odds
    theirs = [clash.wild(k, round(foe.crowd * share, 1)) for k, share in foe.share.items()] + [clash.chief(strength.LEADER, 2)]
    return clash.blended(odds, clash.outlook(us.line, theirs).edge, m.dials.play)


@FORECAST.version("summed")
def summed(m: Month, us: Army, foe: Foe) -> float:
    """Our strength for each point of theirs, whoever they are."""
    crowd = min(1, 2.2 * us.men / max(1, foe.units * UNSEEN)) ** m.dials.crowding       # a handful gets surrounded, however good they are
    return crowd * us.might / max(DUG_IN * foe.might, 1)


def targets(m: Month, team: list[Commander], start: int = 0, more: Counter = Counter()) -> list[Target]:
    """What this army could attack this month, or could if it stood in *start*, with *more* soldiers if you like. Best odds first."""
    view, us, out = m.view, Army.of(m.view, team, more), []
    for n in view.near(start or team[0].unit.province):
        holder, now = view.holders.get(n), view.reports.get(n)
        if n in view.mine or view.treaties.get(holder or 0, 0) < 0:
            continue
        foe = Foe.of(m, n)
        out.append(Target(n, round(foe.units), FORECAST(m, us, foe), holder, bool(now and now.scouted or str(n) in m.guard), bool(now and now.throne)))
    return sorted(out, key=lambda t: -t.odds)


def target(m: Month, team: list[Commander], land: int, start: int = 0) -> Target | None:
    """The same for one land, if it is in reach."""
    return next((t for t in targets(m, team, start) if t.land == land), None)


@OUTCOME.version("fitted")
def outcome(m: Month, odds: float, nation: bool, men: int) -> tuple[float, float]:
    return chance(odds, nation, men), losses(odds, nation, men)


def chance(odds: float, nation: bool = False, men: int = MEN) -> float:
    """How often an attack at these odds is won."""
    odds *= (AGAINST_NATIONS if nation else 1) * (max(men, 1) / MEN) ** FEW
    return 1 / (1 + (EVEN / odds) ** STEEP) if odds > 0 else 0.0


def losses(odds: float, nation: bool = False, men: int = MEN) -> float:
    """The share of the army that such an attack costs on average."""
    p = chance(odds, nation, men)
    return p * min(0.25, 0.2 / max(odds, 0.01)) + (1 - p) * BEATEN


def wanted(view, team: list[Commander], t: Target, odds: float) -> int:
    """How many more soldiers like the ones we have it takes to attack *t* at these odds. 0 if there are enough."""
    men = sum(len(view.orders.army(c)) for c in team)
    return max(0, math.ceil(men * (odds / max(t.odds, 0.01) - 1)))


def odds_words(odds: float, sure: bool) -> str:
    words = ("a sure thing" if odds >= 2 else "good odds" if odds >= 1.25 else "an even fight" if odds >= 0.9
             else "long odds" if odds >= 0.5 else "folly")
    return words if sure else f"perhaps {words}, but nobody has looked"
