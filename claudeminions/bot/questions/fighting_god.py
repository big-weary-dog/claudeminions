"""Our god as a fighter, once he is awake.

    fights(view, who)      # whether this commander is our god and can walk: a forecast counts him as a soldier in front, not as a leader behind
    awake(view)            # him, if he stands in one of our lands, else None
    spells(view, god)      # what he casts on himself before he goes in, by number
    stands(view, who)      # the type a forecast is asked about: a god as he stands there, anybody else as his type says
"""
from __future__ import annotations

from ...dominions import game_tables, pretender
from ...dominions.as_he_stands import as_he_stands
from ...dominions.order_file import Commander
from .spells import castable

PRICE = 500                     # gold that his death costs us, a guess: he studies and spreads our faith, and calling him back takes priests months
ON_HIMSELF = ("Body Ethereal", "Personal Ironskin", "Personal Stoneskin", "Personal Regeneration")      # docs/bot/awake-gods.md, spells on himself


def fights(view, who: Commander) -> bool:
    return who.name == view.gods.get(view.orders.nation) and game_tables.kind(who.unit.kind).map_move >= pretender.MOVES


def awake(view) -> Commander | None:
    return next((c for c in view.orders.commanders if c.unit.province in view.mine and fights(view, c)), None)


def spells(view, god: Commander) -> list[int]:
    known = {s.name: s.number for s in castable(view, god)}
    return [known[n] for n in ON_HIMSELF if n in known and not (n == "Personal Stoneskin" and "Personal Ironskin" in known)]


def stands(view, who: Commander) -> int:
    if not fights(view, who):
        return who.unit.kind
    casts = [game_tables.spell(n).name for n in spells(view, who)]
    return as_he_stands(who.unit.kind, view.orders.worn(who).values(), casts, pretender.named(view.blessings), health=who.unit.health)
