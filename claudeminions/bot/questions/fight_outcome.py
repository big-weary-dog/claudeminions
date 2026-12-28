"""Who wins a fight against whoever stands in a land, and what does it cost?

Odds are our strength for each point of theirs, or what the units' types make of each other; a `Curve` says how often such odds win and what
they cost.
"""
from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass

from ...battles import matchups, quick_battle, unit_roles
from ...battles.battle_forecast import Curve, Forecast
from ...battles.quick_battle import Ground
from ...dominions import game_tables
from ...dominions.order_file import Commander
from . import garrisons, unit_strength

UNSEEN = 1.2                # attack as if they were this many times stronger. Reports are right on average; see garrisons.py
DUG_IN = 1.34               # an attacker needs this much more for an even chance, so odds of 1 mean half the fights are won
INDEPENDENTS = 4            # a holder with a higher number is a nation
THRONE_GUARD = 2.5          # who guards an unclaimed throne fights far better than their equipment says
# What "played" makes of a fight: 8,829 attacks on independents, and for nations only 61, so that is a rough guess
PLAYED = Forecast(blend=quick_battle.Blend(0.72, 0.39, -0.38), curve=Curve(even=0.44, steep=1.25, few=0.42, nations=0.3))


@dataclass
class Army:
    """Ours, as a forecast sees it."""
    might: float                # by `unit_strength.worth`
    bodies: Counter             # everyone by type, horses too, for `matchup`
    line: list                  # the squads, for `clash`
    men: int

    @classmethod
    def of(cls, view, team: list[Commander], more: Counter = Counter()) -> Army:
        """These commanders with their soldiers, and *more* if you like."""
        bodies = Counter(unit_strength.bodies(view, team))
        bodies.update(matchups.riders({k: n * unit_roles.counts(k) for k, n in more.items()}))
        line = quick_battle.drawn(unit_strength.soldiers(view, team) + more, Counter(c.unit.kind for c in team))
        return cls(unit_strength.army(view, team) + sum(unit_strength.mounted(k) * n for k, n in more.items()), bodies, line, unit_strength.men(view, team, more) + len(team))

    @classmethod
    def raised(cls, men: Counter, chief: int) -> Army:
        """So many of each type under one commander of the type *chief*, whether they exist already or not."""
        bodies = Counter(matchups.riders({k: n * unit_roles.counts(k) for k, n in men.items()}))
        return cls(sum(unit_strength.mounted(k) * n for k, n in men.items()), bodies, quick_battle.drawn(dict(men), {chief: 1}), men.total() + 1)


def ground(view, land: int) -> Ground:
    """Whose dominion a land has. Our own always shows; another god's only to our priests, so elsewhere it counts as nobody's."""
    now, holder = view.reports.get(land), view.holders.get(land) or 0
    nation = holder > INDEPENDENTS
    if not now:
        return Ground(nation)
    if not now.strength:
        return Ground(nation, 0)
    return Ground(nation, 1 if now.faith == view.orders.nation else -1, nation and now.faith == holder)


@dataclass
class Foe:
    """Whoever stands in a land, as far as we know."""
    land: int
    units: float                # how many to expect
    might: float                # by `unit_strength.worth`, and more for what we could not see or have learnt the hard way
    crowd: float                # as many of them as that strength amounts to
    share: dict[int, float]     # the types among them, mages left out. Empty if nobody has looked
    ground: Ground = quick_battle.GROUND

    @classmethod
    def of(cls, view, land: int, unknown: float, glance: float, mage_fear: float, beaten: float | None = None) -> Foe:
        """Those in *land*. *unknown* is how many to expect where nobody has looked, *glance* how much of our doubt to add, *mage_fear* how much
        stronger a mage among them makes them, and *beaten* the health of an army of ours that they beat."""
        now = view.reports.get(land)
        seen = now.scouted if now else None
        units = view.averages.get(land, seen.units) if seen else unknown
        met = view.counted.get(land) if seen else None                          # a battle showed us each of them
        casts = [k for k in met or seen.kinds if game_tables.kind(k).mage] if seen else []
        kinds = [k for k in met or seen.kinds if k not in casts] if seen else []
        share = {k: met[k] / sum(met[x] for x in kinds) if met else 1 / len(kinds) for k in kinds}
        each = sum(unit_strength.mounted(k) * share[k] for k in kinds) if kinds else unit_strength.FOE_WORTH
        foes = plain = units * (UNSEEN if seen else 1) * each
        foes = max(foes, (beaten or 0) * unit_strength.PER_HEALTH)                   # who beat us once is no weaker than they look
        if seen and beaten is None:
            foes *= 1 + glance * view.unsure.get(land, 0.3)
        if now and now.throne and view.holders.get(land) == 0:
            foes *= THRONE_GUARD
        if casts:
            foes *= mage_fear
        return cls(land, units, foes, units * UNSEEN * foes / max(plain, 1), share, ground(view, land))

    def line(self) -> list[quick_battle.Group]:
        """They as `clash` wants them, with two leaders."""
        return [quick_battle.wild(k, round(self.crowd * share, 1)) for k, share in self.share.items()] + [quick_battle.chief(unit_strength.LEADER, 2)]


def by_types(view, us: Army, foe: Foe, play: float) -> float:
    """The odds with each type against each other, and as far as *play* says so, with the fight played through in short. We must know who they are."""
    there = garrisons.garrison(view, foe.land, foe.crowd)
    if not there:                                           # nobody has looked: the caller says who they are
        there = matchups.riders({k: foe.crowd * x * matchups.KNOWN.get(k, 1) for k, x in foe.share.items()})
    odds = matchups.margin(us.bodies, there)
    if play:
        odds = quick_battle.blended(odds, quick_battle.outlook(us.line, foe.line(), ground=foe.ground).edge, play, PLAYED.blend)
    return odds


def by_strength(us: Army, foe: Foe, crowding: float) -> float:
    """Our strength for each point of theirs, less for a handful the more *crowding* says so."""
    crowd = min(1, 2.2 * us.men / max(1, foe.units * UNSEEN)) ** crowding          # a handful gets surrounded, however good they are
    return crowd * us.might / max(DUG_IN * foe.might, 1)


def wanted(view, team: list[Commander], t, odds: float) -> int:
    """How many more soldiers like the ones we have it takes to attack *t* at these odds. 0 if there are enough."""
    men = sum(unit_strength.soldiers(view, team).values())
    return max(0, math.ceil(men * (odds / max(t.odds, 0.01) - 1)))


def odds_words(odds: float, sure: bool) -> str:
    words = ("a sure thing" if odds >= 2 else "good odds" if odds >= 1.25 else "an even fight" if odds >= 0.9
             else "long odds" if odds >= 0.5 else "folly")
    return words if sure else f"perhaps {words}, but nobody has looked"
