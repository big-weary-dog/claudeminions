"""After a lost battle: a garrison whose leaders all fell gives way to anybody, so somebody cheap goes and takes the land.

That they have no leader is a fact that ask/garrisons.py reads from the battle. It is forgotten when the land changes hands or a report says
that others stand there. Here it becomes plays for the war plan, which weighs them against everything else and sends nobody twice.
"""
from __future__ import annotations

from collections.abc import Callable

from .. import gamedata
from ..ask import captains, garrisons
from ..forecast import KNOWN
from ..orders import Commander
from . import forecast, war
from .marching import MARCHING
from .month import Month

WIN = 0.95                      # 79 of 79 in staged games, but games may hold surprises that those did not
ODDS = 5.0                      # nobody works out odds against those who do not fight. High, for those who read them
LOOKING = 10                    # gold that a month of a scout is worth to us elsewhere
LEADING = 40                    # and that of a captain, whom soldiers may be waiting for


def leaderless(m: Month) -> list[int]:
    """The lands we may attack where nobody leads the garrison."""
    seen = m.memory.get("seen", {})
    return sorted(int(n) for n, row in seen.items() if garrisons.leaderless(row) and int(n) not in m.claimed and int(n) in m.view.reports
                  and row["holder"] == m.view.holders.get(int(n)) and forecast.open_to_us(m, int(n)))


def spare(m: Month) -> list[Commander]:
    """Commanders without soldiers who could go: scouts and captains, no mages, priests or gods, and nobody with a letter to deliver."""
    f = m.f
    return [c for c in f.commanders if c.number not in m.moved and not f.army(c) and c.name != m.view.gods.get(f.nation) and c.unit.province > 0
            and not (k := gamedata.kind(c.unit.kind)).mage and not f.levels(c).get("holy") and (captains.scouting(k) or k.leads)]


def reaches(m: Month, team: list[Commander], land: int) -> bool:
    here = team[0].unit.province
    return here == land or land in MARCHING(m).near(team)


@war.FOLLOW.version("scout")
def scout(m: Month, parties: list[war.Party], options: list[war.Play], worth_of: Callable) -> tuple[list[war.Party], list[war.Play]]:
    """Whoever is in reach may take it alone: an army, or a scout or captain without soldiers. The plan prefers whom it costs least."""
    if not (lands := leaderless(m)):
        return parties, options
    alone, out = [war.Party((c,), c.unit.province) for c in spare(m)], []
    for i, p in enumerate(everybody := [*parties, *alone]):
        lone = i >= len(parties)
        late = (LOOKING if captains.scouting(gamedata.kind(p.team[0].unit.kind)) else LEADING) if lone else 0
        for land in lands if p.team else ():
            if not reaches(m, list(p.team), land):
                continue
            now, there = m.view.reports[land], p.land == land            # who hides in the land already has the shortest way
            t = forecast.Target(land, 0, ODDS, KNOWN.curve, m.view.holders.get(land), True, bool(now.throne))
            gold = worth_of(t)
            worth = WIN * gold - (1 - WIN) * war.price(m.view, p) * m.dials.blood - (late / 2 if there else late)
            if gold and worth > 0:
                out.append(war.Play(land, p.land, frozenset({i}), 0, ODDS, worth, WIN, gold))
    m.tried += out
    return everybody, sorted([*options, *out], key=lambda p: (-p.total, p.land, sorted(p.party)))
