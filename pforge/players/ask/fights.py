"""Who wins a fight against whoever stands in a land, and what does it cost?

Odds are our strength for each point of theirs, or what the units' types make of each other; a `Curve` says how often such odds win and what
they cost.
"""
from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass

from .. import clash, gamedata, lineup, matchup
from ..forecast import Curve, Forecast
from ..orders import Commander
from . import garrisons, strength

UNSEEN = 1.2                # attack as if they were this many times stronger. Reports are right on average; see garrisons.py
DUG_IN = 1.34               # an attacker needs this much more for an even chance, so odds of 1 mean half the fights are won
THRONE_GUARD = 2.5          # who guards an unclaimed throne fights far better than their equipment says
# What "played" makes of a fight: 8,829 attacks on independents, and for nations only 61, so that is a rough guess
PLAYED = Forecast(blend=clash.Blend(0.72, 0.39, -0.38), curve=Curve(even=0.44, steep=1.25, few=0.42, nations=0.3))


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
    def of(cls, view, land: int, unknown: float, glance: float, mage_fear: float, beaten: float | None = None) -> Foe:
        """Those in *land*. *unknown* is how many to expect where nobody has looked, *glance* how much of our doubt to add, *mage_fear* how much
        stronger a mage among them makes them, and *beaten* the health of an army of ours that they beat."""
        now = view.reports.get(land)
        seen = now.scouted if now else None
        units = view.averages.get(land, seen.units) if seen else unknown
        met = view.counted.get(land) if seen else None                          # a battle showed us each of them
        casts = [k for k in met or seen.kinds if gamedata.kind(k).mage] if seen else []
        kinds = [k for k in met or seen.kinds if k not in casts] if seen else []
        share = {k: met[k] / sum(met[x] for x in kinds) if met else 1 / len(kinds) for k in kinds}
        each = sum(strength.mounted(k) * share[k] for k in kinds) if kinds else strength.FOE_WORTH
        foes = plain = units * (UNSEEN if seen else 1) * each
        foes = max(foes, (beaten or 0) * strength.PER_HEALTH)                   # who beat us once is no weaker than they look
        if seen and beaten is None:
            foes *= 1 + glance * view.unsure.get(land, 0.3)
        if now and now.throne and view.holders.get(land) == 0:
            foes *= THRONE_GUARD
        if casts:
            foes *= mage_fear
        return cls(land, units, foes, units * UNSEEN * foes / max(plain, 1), share)

    def line(self) -> list[clash.Group]:
        """They as `clash` wants them, with two leaders."""
        return [clash.wild(k, round(self.crowd * share, 1)) for k, share in self.share.items()] + [clash.chief(strength.LEADER, 2)]


def by_types(view, us: Army, foe: Foe, play: float) -> float:
    """The odds with each type against each other, and as far as *play* says so, with the fight played through in short. We must know who they are."""
    there = garrisons.garrison(view, foe.land, foe.crowd)
    if not there:                                           # nobody has looked: the caller says who they are
        there = matchup.riders({k: foe.crowd * x * matchup.KNOWN.get(k, 1) for k, x in foe.share.items()})
    odds = matchup.margin(us.bodies, there)
    if play:
        odds = clash.blended(odds, clash.outlook(us.line, foe.line()).edge, play, PLAYED.blend)
    return odds


def by_strength(us: Army, foe: Foe, crowding: float) -> float:
    """Our strength for each point of theirs, less for a handful the more *crowding* says so."""
    crowd = min(1, 2.2 * us.men / max(1, foe.units * UNSEEN)) ** crowding          # a handful gets surrounded, however good they are
    return crowd * us.might / max(DUG_IN * foe.might, 1)


def wanted(view, team: list[Commander], t, odds: float) -> int:
    """How many more soldiers like the ones we have it takes to attack *t* at these odds. 0 if there are enough."""
    men = sum(len(view.orders.army(c)) for c in team)
    return max(0, math.ceil(men * (odds / max(t.odds, 0.01) - 1)))


def odds_words(odds: float, sure: bool) -> str:
    words = ("a sure thing" if odds >= 2 else "good odds" if odds >= 1.25 else "an even fight" if odds >= 0.9
             else "long odds" if odds >= 0.5 else "folly")
    return words if sure else f"perhaps {words}, but nobody has looked"
