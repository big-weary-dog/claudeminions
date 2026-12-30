"""Somebody as he stands on the field: his type, with what he wears, what he cast on himself and how he is blessed.

    as_he_stands(1230, items=(230,), spells=("Personal Stoneskin",), blessings=("Fortitude",), health=140)      # a type's number, for any forecast

Spells and blessings are read from the game's own tables: a list of abilities with amounts, and marks for states such as a stone skin. A mark says
which state it is, not what it does. That stands below, in the words of the game's help. What has no mark here changes nothing.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from functools import lru_cache

from . import game_tables, pretender

STATS = {"att": "attack", "def": "defence", "str": "strength", "hp": "health", "mr": "resistance", "prec": "precision", "morale": "morale"}
SKINS = {1 << 28: (13, 20, 5), 1 << 16: (10, 15, 3), 1 << 4: (7, 10, 1)}      # iron, stone, bark: so much on top, up to so much, or else at least this
HARD_SKIN, HARDER = 1 << 46, 5
QUICK, QUICKER = 1 << 18, 2                 # two blows for one, and this much on attack and defence
LUCKY, REGROWS, REGROWN = 1 << 1, 1 << 5, 10
ETHEREAL, ETHEREAL_FLAG = 1 << 27, 25
FORTITUDE = 1 << 36
ONTO_ONE, ONTO_ONE_TOO = 10, 23             # the two effects of spells that set marks
MISTY, FIRE_SHIELD, SHIELDED = 1 << 16, 1 << 15, 7
BLURRED = {1 << 43: 5, 1 << 42: 2}          # displaced, blurred: so much is an attacker worse


@lru_cache(1)
def _by_name() -> dict[str, game_tables.Spell]:
    return {s.name: s for s in reversed(game_tables.spells()) if not s.ritual}


def _skin(natural: int, marks: int) -> int:
    """Only the hardest skin counts."""
    for mark, (more, most, least) in SKINS.items():
        if marks & mark:
            natural = max(natural + least, min(natural + more, most))
            break
    return natural + HARDER * bool(marks & HARD_SKIN)


@lru_cache(None)
def _stands(number: int, items: tuple[int, ...], spells: tuple[str, ...], blessings: tuple[str, ...], paths: tuple[tuple[str, int], ...],
            now: tuple[tuple[str, int], ...]) -> int:
    k, now = game_tables.kind(number), dict(now)
    other = k.abilities.get("shapechange", 0)
    if other > 0 and (stronger := game_tables.kind(other)).health > k.health:       # when the weaker shape dies he goes on in the other
        now["health"] = round(stronger.health * now.get("health", k.health) / k.health)
        items = tuple(i for i in items if stronger.slots.get({"shield": "hand", "one-handed weapon": "hand", "two-handed weapon": "hand"}.get(
            game_tables.item(i).slot, game_tables.item(i).slot), 0))
        k = stronger
    k = game_tables.kind(game_tables.changed(k.number, items, **now))
    known, gives = pretender.blessings(), {name: 0 for name in STATS}
    first = second = 0
    values = dict(k.values)
    for b in (known[name] for name in blessings):
        first, second = first | b.marks[0], second | b.marks[1]
        for key, amount in b.gives:
            name = game_tables.ability_names().get(key)
            if name not in STATS:
                values[key] = values.get(key, 0) + amount
            elif name != "hp" or "health" not in now:         # his health as we see it has the blessing in it
                gives[name] += amount
    for s in (_by_name()[name] for name in spells):
        first |= s.amount * (s.effect == ONTO_ONE)
        second |= s.amount * (s.effect == ONTO_ONE_TOO)
    keys = {name: key for key, name in game_tables.ability_names().items()}
    magic = tuple((game_tables.PATHS.index(path), level) for path, level in paths) or k.magic
    if first & REGROWS:
        values[game_tables.REGENERATES] = values.get(game_tables.REGENERATES, 0) + REGROWN
    if second & FIRE_SHIELD:
        values[keys["fireshield"]] = values.get(keys["fireshield"], 0) + SHIELDED
    quick = bool(first & QUICK)
    new = {field: getattr(k, field) + gives[name] for name, field in STATS.items()}
    new["attack"] += QUICKER * quick
    new["defence"] += QUICKER * quick + next((n for mark, n in BLURRED.items() if second & mark), 0)
    spirit = "spiritform" in k.abilities
    return game_tables.changed(k.number, (), **new, magic=magic, values=tuple(values.items()), quick=k.quick or quick, misty=bool(second & MISTY),
                               lucky=bool(first & LUCKY), fortified=bool(first & FORTITUDE),
                               protection=max(k.protection if spirit else _skin(k.protection, first), values.get(keys["invulnerable"], 0)),
                               flags=k.flags | ({ETHEREAL_FLAG} if first & ETHEREAL else set()))


def as_he_stands(number: int, items: Iterable[int] = (), spells: Iterable[str] = (), blessings: Iterable[str] = (),
                 paths: Mapping[str, int] | None = None, **now: int) -> int:
    """The number of a type that is this one with all of it. *paths* is his magic, if it is not his type's, and *now* what we know better than the table, such as his health."""
    return _stands(number, tuple(sorted(items)), tuple(sorted(spells)), tuple(sorted(blessings)), tuple(sorted((paths or {}).items())), tuple(sorted(now.items())))
