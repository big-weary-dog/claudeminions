"""Our god as a fighter, once he is awake.

    fights(view, who)      # whether this commander is our god, alive, and can walk
    in_front(view, team)   # him, if he goes without men: then a forecast counts him as a soldier. Beside men he stays behind them and casts, a leader
    awake(view)            # him, if he stands in one of our lands, else None
    dead(view)             # whether he has fallen: then priests can call him back. He is not dead while he has yet to awaken
    spells(view, god)      # what he casts on himself before he goes in, by number
    dies(alone, together, health)      # the chance that he falls in a fight, won or lost, behind men or by himself
    stands(view, who)      # the type a forecast is asked about: a god as he stands there, anybody else as his type says
    ranks(view, team)      # the commanders by that type: who fights in front, and who leads from behind
"""
from __future__ import annotations

import math
from collections import Counter

from ...dominions import game_tables, pretender
from ...dominions.as_he_stands import as_he_stands
from ...dominions.order_file import Commander
from .spells import castable

PRICE = 500                     # gold that his death costs us besides the lands he would win, a guess: he studies and spreads our faith, and calling him back takes months
WON = 0.005                     # so often he falls behind men who win
FALLS, ALONE, SHIELDED = 5.245, 0.31, 1.117      # and behind men who lose, fitted on 1,655 lost staged fights: docs/bot/findings.md, gods with an army
FRONT, BEHIND = 19, -10         # where he stands by himself, and with men
ON_HIMSELF = ("Body Ethereal", "Personal Ironskin", "Personal Stoneskin", "Personal Regeneration")      # docs/bot/awake-gods.md, spells on himself


def fights(view, who: Commander) -> bool:
    return who.name == view.gods.get(view.orders.nation) and who.unit.health > 0 and game_tables.kind(who.unit.kind).map_move >= pretender.MOVES


def in_front(view, team: list[Commander], more: Counter = Counter()) -> list[Commander]:
    """*more* are soldiers who join them."""
    return [] if more or any(view.orders.army(c) for c in team) else [c for c in team if fights(view, c)]


def awake(view) -> Commander | None:
    return next((c for c in view.orders.commanders if c.unit.province in view.mine and fights(view, c)), None)


def dead(view) -> bool:
    return any(c.name == view.gods.get(view.orders.nation) and c.unit.health <= 0 for c in view.orders.commanders)


def _log_odds(chance: float) -> float:
    chance = min(max(chance, 0.003), 0.997)
    return math.log(chance / (1 - chance))


def dies(alone: float, together: float | None = None, health: float = 0) -> float:
    """*alone* is his chance to win without anybody, *together* the chance of the army he goes with, and *health* what all the soldiers of that army have.
    Behind men who win he hardly ever falls. If they lose, the few leave him to the enemy and the many give him time to get away."""
    if together is None:
        return 1 - alone
    lost = 1 / (1 + math.exp(-(FALLS - ALONE * _log_odds(alone) - SHIELDED * math.log1p(health))))
    return together * WON + (1 - together) * lost


def spells(view, god: Commander) -> list[int]:
    known = {s.name: s.number for s in castable(view, god)}
    return [known[n] for n in ON_HIMSELF if n in known and not (n == "Personal Stoneskin" and "Personal Ironskin" in known)]


def stands(view, who: Commander, items: tuple[int, ...] = (), casts: tuple[str, ...] = (), men: bool = False) -> int:
    """*items* and *casts* are what he might get beside what he has. Behind *men* he has no orders to cast on himself, and the staged fights that taught
    the forecast how he does there had none either, so those spells do not count."""
    if not fights(view, who):
        return who.unit.kind
    known = set() if men else {game_tables.spell(n).name for n in spells(view, who)} | {*casts}
    return as_he_stands(who.unit.kind, (*view.orders.worn(who).values(), *items), known, pretender.named(view.blessings), view.orders.levels(who), health=who.unit.health)


def ranks(view, team: list[Commander], more: Counter = Counter()) -> tuple[Counter, Counter]:
    front = in_front(view, team, more)
    men = bool(more) or any(view.orders.army(c) for c in team)
    return Counter(stands(view, c) for c in front), Counter(stands(view, c, men=men) for c in team if c not in front)
