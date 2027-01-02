"""What one soldier counts for in battle, whoever he meets, and what it costs to lose him."""
from __future__ import annotations

import math
from functools import lru_cache

from ..dominions import game_tables

SPECIAL = {"regeneration": 0.3, "fear": 0.4, "awe": 0.4, "heat": 0.3, "cold": 0.3, "poisoncloud": 0.5, "invulnerable": 0.4,
           "damagerev": 0.3, "fireshield": 0.2, "berserk": 0.1, "stormpower": 0.3, "coldpower": 0.3, "iceprot": 0.1}

NATURE = {8: 0.1, 12: 0.3, 73: 0.4}     # flags: cold-blooded or otherworldly kinds, flyers, magic beings


def soft(x: float, width: float = 2.3) -> float:
    """x where it is well above zero, fading to nothing below: dice let a weak blow through good armour now and then."""
    return width * math.log1p(math.exp(max(-30.0, min(30.0, x / width))))


WORTH_OF_GOLD = 3.9             # `worth` for each gold piece: the median of 654 types that nations hire


LASTS, DEALS, MORALE, ODD = 0.32, 0.26, 0.43, 1.4       # how much of each quality counts when many fight many
SCALE = 16.2                   # so that the median hired type counts for as much gold as it costs


@lru_cache(None)
def worth(kind: int) -> float:
    """What one of these counts for in battle. Two of the same count double.

    It asks how many ordinary blows (damage 14) someone can take through their armour, and what their own blows do to ordinary
    armour (12.5), each with the chance to hit, times morale. Who lasts and strikes twice as well counts for only one and a half
    of the others: half of that is spent on men who were dead already, and a big one is alone among many. The powers were fitted
    to 4,797 staged fights (findings.md, "Many against few").
    """
    k = game_tables.kind(kind)
    (armour, shield), (strikes, shot) = k.cover, k.blows
    hit = lambda edge: 1 / (1 + math.exp(-edge / 5.2))                                              # noqa: E731
    lasts = k.endures / max(0.3, soft(14 - armour)) / max(0.05, hit(10 - k.defence - shield))
    deals = max(0.2, soft(strikes - 12.5)) * hit(k.attack - 10) + 0.6 * soft(shot - 12.5) * (shot > 0)
    has = k.abilities
    extra = sum(more for name, more in SPECIAL.items() if has.get(name, 0) > 0) + sum(more for bit, more in NATURE.items() if bit in k.flags)
    return SCALE * lasts ** LASTS * deals ** DEALS * (max(5, min(20, k.morale)) / 10) ** MORALE * math.exp(ODD * (extra - 0.3 * ("undisciplined" in has)))


def stake(kind: int) -> float:
    """The gold we lose with one of these: what it cost, or for a creature that nobody hires, what a soldier who counts for as much costs."""
    return game_tables.gold(kind) or worth(kind) / WORTH_OF_GOLD
