"""What a mage of ours should be told to cast against exactly this enemy, out of all he knows.

    worth(spell, 2, {22: 40}, {65: 60}, 14)                     # gold in enemies that one cast is good for, from so far forward
    script(known, {"fire": 2}, {"fire": 3}, enemy, ours, 14)    # up to five spells, as far as his gems and his strength last

Strikes count by the harm they do to these enemies (`spell_effects`), creatures by how they fare against them (`matchups`). A spell that does neither has
no worth here, and a mage without anything of worth is told nothing: he chooses for himself, and does that well.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import NamedTuple

from ..dominions import game_tables
from . import matchups, spell_effects

STEPS = 5                               # as long as a script goes
SUMMONS = (1, 43)                       # effects that bring creatures: beside the mage, or at the edge of the field
CROWDS = {-2: 191, -3: 197}             # the game picks one of many kinds; these stand for them: longdead, soulless
CLOSE = 3                               # soldiers on one square of a line of battle
FIELD = {662: 0.5, 663: 0.25, 664: 0.1, 665: 0.05, 666: 1.0}            # areas that are a part of the whole field
MISSES = 0.5                            # of what is not sure to land where it is meant to
REACH = 23                              # squares, from the middle of our side: with less he has nobody to strike at while his script runs. Every square forward saves one
TIRED = 99                              # a mage with 100 fatigue falls asleep
SLAVE = 1 << 58                         # what "Communion Slave" does to its caster
Army = Mapping[int, float]


def worth(spell: game_tables.Spell, level: int, enemy: Army, ours: Army, x: int) -> float:
    """*x* is how far forward the mage stands."""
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
    if spell.effect not in spell_effects.DAMAGE or spell.area not in FIELD and spell_effects.at_level(spell.distance, level, needed) % 5000 < REACH - x:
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


def script(known: Iterable[game_tables.Spell], levels: Mapping[str, int], gems: Mapping[str, int], enemy: Army, ours: Army, x: int) -> list[game_tables.Spell]:
    """What is worth most from his place *x*, as far as his gems and his strength go. He may fall asleep over the last step, if that is worth more than
    what he could cast awake instead. Creatures come first: strikes wait until the enemy is near."""
    offers = []
    for s in known:
        path = next(iter(s.needs))
        if (good := worth(s, max(levels.get(path, 0), s.needs[path]), enemy, ours, x)) > 0:
            offers.append(Offer(good, s, gem_bill(s, levels) or {path: s.gems}, tires(s, levels.get(path, 0))))
    offers.sort(key=lambda o: (-o.worth, o.spell.number))
    best: list[Offer] = []
    for awake in range(STEPS, -1, -1):
        steps, left = _awake(offers, gems, awake)
        last = next((o for o in offers if o.tires > TIRED and _pays(left, o)), None) if awake < STEPS else None
        steps = sorted(steps, key=lambda o: o.spell.effect not in SUMMONS) + [last] * (last is not None)
        if sum(o.worth for o in steps) > sum(o.worth for o in best):
            best = steps
    return [o.spell for o in best]


class Offer(NamedTuple):
    worth: float
    spell: game_tables.Spell
    gems: dict[str, int]
    tires: float


def _pays(left: Mapping[str, int], offer: Offer) -> bool:
    return all(left.get(p, 0) >= n for p, n in offer.gems.items())


def _awake(offers: list[Offer], gems: Mapping[str, int], many: int) -> tuple[list[Offer], dict[str, int]]:
    """Up to so *many* steps after which he is still awake, and the gems that he has left: enough strength is kept for the cheapest spell in every later step."""
    left, strength, steps = dict(gems), TIRED, []
    least = min((o.tires for o in offers if not o.spell.gems), default=0.0)
    for later in range(many - 1, -1, -1):
        step = next((o for o in offers if _pays(left, o) and o.tires <= strength - later * least), None)
        if step is None:
            break
        steps.append(step)
        for path, n in step.gems.items():
            left[path] = left.get(path, 0) - n
        strength -= step.tires
    return steps, left


def gives_himself_up(spell: game_tables.Spell) -> bool:
    """Whether the mage lends his strength to others with it. Left to themselves mages do that in every battle, and nearly all of them die of it."""
    return spell.effect == 23 and spell.amount == SLAVE


def _gold(army: Army) -> float:
    return sum(n * max(1, game_tables.gold(k)) for k, n in army.items())
