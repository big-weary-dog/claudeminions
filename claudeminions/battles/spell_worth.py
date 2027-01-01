"""What a mage of ours should be told to cast against exactly this enemy, out of all he knows.

    worth(spell, 2, {22: 40}, {65: 60})                         # gold in enemies that one cast is good for
    script(known, {"fire": 2}, {"fire": 3}, enemy, ours)        # up to five spells, as far as his gems and his strength last

Strikes count by the harm they do to these enemies (`spell_effects`), creatures by how they fare against them (`matchups`). A spell that does neither has
no worth here, and a mage without anything of worth is told nothing: he chooses for himself, and does that well.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping

from ..dominions import game_tables
from . import matchups, spell_effects

STEPS = 5                               # as long as a script goes
SUMMONS = (1, 43)                       # effects that bring creatures: beside the mage, or at the edge of the field
CROWDS = {-2: 191, -3: 197}             # the game picks one of many kinds; these stand for them: longdead, soulless
CLOSE = 3                               # soldiers on one square of a line of battle
FIELD = {662: 0.5, 663: 0.25, 664: 0.1, 665: 0.05, 666: 1.0}            # areas that are a part of the whole field
MISSES = 0.5                            # of what is not sure to land where it is meant to
REACH = 30                              # squares: with less he has nobody to strike at while his script runs, as long as he stands behind the foot
TIRED = 99                              # a mage with 100 fatigue falls asleep
SLAVE = 1 << 58                         # what "Communion Slave" does to its caster
Army = Mapping[int, float]


def worth(spell: game_tables.Spell, level: int, enemy: Army, ours: Army) -> float:
    many, needed = sum(enemy.values()), next(iter(spell.needs.values()), level)
    if not many or not ours:
        return 0.0
    if spell.effect in SUMMONS:
        kind = CROWDS.get(spell.amount, spell.amount)
        if kind <= 0:
            return 0.0
        lot = max(1, spell_effects.at_level(spell.shots, level, needed))
        theirs = sum(n * matchups.value(k, ours) for k, n in enemy.items())
        return lot * matchups.value(kind, enemy) / theirs * _gold(enemy)
    if spell.effect not in spell_effects.DAMAGE or spell.area not in FIELD and spell_effects.at_level(spell.distance, level, needed) % 5000 < REACH:
        return 0.0
    lost = 0.0
    for k, n in enemy.items():
        strike, health = spell_effects.hits(spell, game_tables.kind(k), level), game_tables.kind(k).endures
        lost += n / many * strike.chance * min(1.0, strike.harm / health) * game_tables.gold(k)
    return lost * reached(spell, level, many)


def reached(spell: game_tables.Spell, level: int, many: float) -> float:
    """How many enemies one cast takes hold of."""
    if spell.area in FIELD:
        return FIELD[spell.area] * many
    needed = next(iter(spell.needs.values()), level)
    squares, shots = spell_effects.at_level(spell.area, level, needed), max(1, spell_effects.at_level(spell.shots, level, needed))
    return min(many, shots * max(1, squares * CLOSE) * (1 if spell_effects.aimed(spell) else MISSES))


def tires(spell: game_tables.Spell, level: int) -> float:
    """The fatigue of one cast. The game counts a hundred for every gem, and a stronger mage bears it better. What he wears comes on top."""
    return (100 * spell.gems + spell.fatigue) / (1 + max(0, level - next(iter(spell.needs.values()))))


def gem_bill(spell: game_tables.Spell, levels: Mapping[str, int]) -> dict[str, int] | None:
    """The gems that one cast takes him: the spell's own, and one in each path where he is a level short. None if he can't cast it with any number:
    gems lift nobody by more than a level, or in a path he does not have, or in holy magic, and nobody can use more at once than his level."""
    bill = {}
    for i, (path, need) in enumerate(spell.needs.items()):
        have = levels.get(path, 0)
        if not have or need > have + (path != "holy"):
            return None
        bill[path] = (0 if i else spell.gems) + (need > have)
        if bill[path] > have and need > have:
            return None
    return bill


def script(known: Iterable[game_tables.Spell], levels: Mapping[str, int], gems: Mapping[str, int], enemy: Army, ours: Army) -> list[game_tables.Spell]:
    """What is worth most, step by step, as far as his gems go and he stays awake: enough strength is left for the cheapest spell in every later step.
    Creatures come first: strikes wait until the enemy is near."""
    left, strength, steps = dict(gems), TIRED, []
    offers = []
    for s in known:
        path = next(iter(s.needs))
        if (good := worth(s, max(levels.get(path, 0), s.needs[path]), enemy, ours)) > 0:
            offers.append((good, -s.number, s, gem_bill(s, levels) or {path: s.gems}, tires(s, levels.get(path, 0))))
    offers.sort(key=lambda x: x[:2], reverse=True)
    least = min((x[4] for x in offers if not x[2].gems), default=0.0)
    for later in range(STEPS - 1, -1, -1):
        can = [x for x in offers if all(left.get(p, 0) >= n for p, n in x[3].items()) and x[4] <= strength - later * least]
        if not can:
            break
        _, _, s, bill, tired = can[0]
        steps.append(s)
        for path, n in bill.items():
            left[path] = left.get(path, 0) - n
        strength -= tired
    return sorted(steps, key=lambda s: s.effect not in SUMMONS)


def gives_himself_up(spell: game_tables.Spell) -> bool:
    """Whether the mage lends his strength to others with it. Left to themselves mages do that in every battle, and nearly all of them die of it."""
    return spell.effect == 23 and spell.amount == SLAVE


def _gold(army: Army) -> float:
    return sum(n * max(1, game_tables.gold(k)) for k, n in army.items())
