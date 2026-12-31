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
from . import fighting_god, scouting, unit_strength

UNSEEN = 1.2                # attack as if they were this many times stronger. Reports are right on average; see garrisons.py
DUG_IN = 1.34               # an attacker needs this much more for an even chance, so odds of 1 mean half the fights are won
LEADERS = 2                 # who leads them, where no battle has shown it. They have 2.9 on average; see docs/bot/findings.md for why it stays
INDEPENDENTS = 4            # a holder with a higher number is a nation
GOD, GOD_ALONE = 350, 1400  # the health of soldiers that a rival's god is as good as, with an army and without (766 attacks: findings.md, "Battles of small wars")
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
    aid: float = 1.0            # how many times as strong their mages make them, see decisions/mage_strength.py

    @classmethod
    def of(cls, view, team: list[Commander], more: Counter = Counter()) -> Army:
        """These commanders with their soldiers, and *more* if you like."""
        bodies = Counter(unit_strength.bodies(view, team))
        bodies.update(matchups.riders({k: n * unit_roles.counts(k) for k, n in more.items()}))
        _, behind = fighting_god.ranks(view, team, more)
        line = quick_battle.drawn(unit_strength.soldiers(view, team, more), behind)
        return cls(unit_strength.army(view, team) + sum(unit_strength.mounted(k) * n for k, n in more.items()), bodies, line, unit_strength.men(view, team, more) + behind.total())

    @classmethod
    def by_himself(cls, kind: int) -> Army:
        """One fighter without men or a leader."""
        return cls(unit_strength.worth(kind), Counter({kind: 1}), quick_battle.drawn({kind: 1}, {}), 1)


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
    crowd: float                # how many the forecast is asked about: as in the fights it learned from, so without our doubt about their number
    share: dict[int, float]     # the types among them, mages left out. Empty if nobody has looked
    ground: Ground = quick_battle.GROUND
    leaders: int = LEADERS

    @classmethod
    def of(cls, view, land: int, unknown: float, glance: float, mage_fear: float, beaten: float | None = None) -> Foe:
        """Those in *land*. *unknown* is how many to expect where nobody has looked, *glance* how much of our doubt to add, *mage_fear* how much
        stronger a mage among them makes them, and *beaten* the health of an army of ours that they beat."""
        now = view.reports.get(land)
        seen = now.scouted if now else None
        met = view.counted.get(land)                                            # a battle showed us each of them, scouts or no scouts since
        looked, types = bool(seen or met), met or (seen.kinds if seen else ())
        units = view.averages.get(land, seen.units if seen else sum((met or {}).values())) if looked else unknown
        casts = [k for k in types if game_tables.kind(k).mage]
        kinds = [k for k in types if k not in casts]
        if kinds and not met and (view.holders.get(land) or 0) <= INDEPENDENTS:
            share = scouting.shares(tuple(seen.kinds))
        else:
            share = {k: met[k] / sum(met[x] for x in kinds) if met else 1 / len(kinds) for k in kinds}
        each = sum(unit_strength.mounted(k) * part for k, part in share.items()) if share else unit_strength.FOE_WORTH
        plain = units * (UNSEEN if looked else 1) * each
        foes = plain
        if seen and seen.powerful and (view.holders.get(land) or 0) > INDEPENDENTS:
            foes += (GOD_ALONE if seen.alone else GOD) * unit_strength.PER_HEALTH
        foes = max(foes, (beaten or 0) * unit_strength.PER_HEALTH)                   # who beat us once is no weaker than they look
        if now and now.throne and view.holders.get(land) == 0:
            foes *= THRONE_GUARD
        if casts:
            foes *= mage_fear
        doubt = 1 + glance * view.unsure.get(land, 0.3) if looked and beaten is None else 1
        return cls(land, units, foes * doubt, units * UNSEEN * foes / max(plain, 1), share, ground(view, land), view.leaders.get(land, LEADERS))

    def line(self) -> list[quick_battle.Group]:
        """They as `clash` wants them, with their leaders."""
        return [quick_battle.wild(k, round(self.crowd * share, 1)) for k, share in self.share.items()] + [quick_battle.chief(unit_strength.LEADER, self.leaders)]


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
