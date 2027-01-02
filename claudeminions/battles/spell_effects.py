"""What one cast of a battle spell does to one sort of soldier, by the rules of the manual and the game's own tables.

    strike = hits(spell, kind, 3)               # by a mage of level 3
    strike.chance, strike.harm                  # how often it takes hold of somebody whom it reaches, and the health it then costs

A sword can do nothing to somebody whom a bolt of lightning kills, and the other way round: so a spell has no worth of its own, only one against
these enemies. Whom it reaches is another question: `aimed` says whether it lands where it is meant to.
"""
from __future__ import annotations

from typing import NamedTuple

from ..dominions import game_tables
from . import matchups

PIERCES, NEGATES, MUNDANE, HALF_IF_RESISTED = 6, 7, 21, 61                  # marks of a spell, by the modding manual
RESISTED = {5: "fire", 9: "cold", 11: "shock", 13: "poison", 41: "acid"}
RESISTANCE = {12: 0, 24: -4, 44: 4, HALF_IF_RESISTED: 0}                    # magic resistance negates: what the caster adds to his roll
PENETRATION = 11
DAMAGE = {2: (), 7: (), 103: (), 109: (), 134: (), 24: ("undead", "demon"), 107: ("demon",), 124: ("undead",), 73: ("magical",)}
TIMES = {24: 3, 107: 2, 124: 2, 73: 2}                                      # effect -> how many times the harm to those named above
SURE = 100                                                                  # a precision that never misses
MINDLESS = 50                                                               # their morale


class Strike(NamedTuple):
    chance: float
    harm: float


def at_level(number: int, level: int, needed: int = 0) -> int:
    """The game writes 1003 for "3, and one more for each level of the caster", 2012 for two more, 505 for one more for every two levels he has to spare."""
    number, each = number % 1000, number // 1000
    return number - 500 + max(0, level - needed) // 2 + each * level if 500 < number < 662 else number + each * level


def is_(kind: game_tables.Kind, sort: str) -> bool:
    return {"undead": kind.undead, "demon": game_tables.DEMON in kind.flags, "magical": kind.magical, "mindless": kind.morale >= MINDLESS,
            "inanimate": game_tables.INANIMATE in kind.flags, "spirit": game_tables.SPIRIT in kind.flags, "sacred": kind.sacred,
            "animal": game_tables.ANIMAL in kind.flags}[sort]


def immune(spell: game_tables.Spell, kind: game_tables.Kind) -> bool:
    never = {2: "spirit", 17: "mindless", 19: "undead", 28: "demon", 29: "inanimate", 57: "animal"}
    only = {4: "magical", 15: "sacred", 48: "animal"}
    return any(m in spell.marks and is_(kind, sort) for m, sort in never.items()) or any(m in spell.marks and not is_(kind, sort) for m, sort in only.items()) \
        or 3 in spell.marks and not (is_(kind, "undead") or is_(kind, "demon")) or 42 in spell.marks and kind.size > 4


def takes_hold(spell: game_tables.Spell, kind: game_tables.Kind, level: int) -> float:
    """How often magic resistance does not save him. The caster wins ties."""
    for mark, more in RESISTANCE.items():
        if mark in spell.marks:
            spare = level - next(iter(spell.needs.values()), level)
            return matchups._chance(PENETRATION + more + spare / 2 - kind.resistance + 1)
    return 1.0


def hits(spell: game_tables.Spell, kind: game_tables.Kind, level: int) -> Strike:
    """Of a spell that costs health; no harm for any other."""
    if spell.effect not in DAMAGE or immune(spell, kind):
        return Strike(0.0, 0.0)
    solid = kind.cover[0]
    if MUNDANE in spell.marks:
        solid = max(solid, kind.value(382))                                 # invulnerable, but not to magic
    solid *= 0 if NEGATES in spell.marks else 0.5 if PIERCES in spell.marks else 1
    against = next((kind.resists[name] for mark, name in RESISTED.items() if mark in spell.marks), 0)
    more = max(0.0, 1 - 2 * against / 100) * (TIMES.get(spell.effect, 1) if any(is_(kind, sort) for sort in DAMAGE[spell.effect]) else 1)
    harm = matchups._hurt(round(at_level(spell.amount, level) - solid - against, 1), more, round(kind.endures))
    if MUNDANE in spell.marks and matchups.ETHEREAL in kind.flags:
        harm /= 4
    held = takes_hold(spell, kind, level)
    return Strike(1.0, harm * (1 + held) / 2) if HALF_IF_RESISTED in spell.marks else Strike(held, harm)


def aimed(spell: game_tables.Spell) -> bool:
    return spell.precision >= SURE
