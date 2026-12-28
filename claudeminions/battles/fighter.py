"""Everything about a unit that counts in a fight, as plain data, and what a buff makes of it.

    fighter(40)                                     # as the game's tables have it
    stronger(fighter(40), 3)                        # with 3 more strength
    regenerating(tougher(fighter(40), 5), 0.1)      # buffs can be put on top of each other

A `Fighter` is one soldier with his mount and whoever else sits on it. Each of them is a `Body` with a health, a skill and weapons of its own.
Nothing here says how good somebody is: that depends on who stands on the other side, and square_matchup.py tells.
"""
from __future__ import annotations

from collections.abc import Callable
from functools import lru_cache
from typing import NamedTuple

from ..dominions import game_tables
from . import matchups

ROOM = 10                               # points of size that find room on a square
MUNDANE, FLAIL, DRAINS = 21, 16, 103    # marks of a weapon: no magic in it; the number of the flail; an effect that heals whoever strikes
RESISTED = 12                           # the mark of what magic resistance can stop
DAMAGE, TIRES, POISONS = 2, 3, 7        # what a weapon, or what comes after its blow, does. Everything else is left out
AREA = 13                               # in a row of the table of weapons
SUPPLE = 40                             # no hide and armour together protect more than this
UNDEAD, INANIMATE, ANIMAL, MINDLESS = 5, 30, 2, 50
HOT, COLD = 7, 16                       # marks of types that give off heat or cold without a word for it,
AURA = 3                                # over so many squares
CLOUDS = ("poisoncloud", -1), ("heat", HOT), ("cold", COLD)


class Weapon(NamedTuple):
    """One weapon in these hands."""
    name: str
    damage: float                       # with the strength behind it
    strength: float                     # how much of a point of strength arrives in the blow
    attack: int
    length: int
    pace: float                         # strikes in a round
    pierces: bool                       # half of the armour counts
    negates: bool                       # none of it does
    stabs: float                        # the shares of its three sorts
    cuts: float
    crushes: float
    charges: bool                       # a lance: the first blow does more
    once: bool                          # and is the only one
    both: bool                          # takes both hands
    magic: bool
    drains: bool
    flail: bool                         # better against shields
    after: tuple[int, int, bool, bool]  # what else it does: which effect, how much, past all armour, and whether a hit without a wound is enough


class Body(NamedTuple):
    """Somebody with a health of his own: a soldier, his horse, or one of a crew."""
    health: int
    size: int
    strength: int
    attack: int
    defence: int                        # with all he wears and holds, but without what a shield stops
    parry: int
    guard: int                          # the armour of the shield
    hide: int
    worn: tuple[int, ...]               # the armour on the head, chest, arms and legs
    tiring: int                         # what a round of blows takes out of him
    morale: int
    resistance: int
    speed: int
    weapons: tuple[Weapon, ...]
    regrows: float = 0.0                # the share of full health that comes back in a round
    recovers: int = 0                   # fatigue that goes by itself in a round
    ethereal: bool = False
    awe: int = 0                        # 0 for none, else how hard it is to dare strike him
    awe_of_beasts: int = 0
    rage: int = 0
    beast: bool = False
    poison_proof: int = 0
    invulnerable: int = 0               # hide against weapons without magic
    burns: int = 0                      # what the fire around him does to whoever strikes him
    fire_proof: int = 0
    cold_proof: int = 0
    open_ground: int = 0                # how hard he is to surround

    @property
    def armour(self) -> tuple[int, ...]:
        """Hide and armour together, place by place."""
        return tuple(int(self.hide + w * max(0, SUPPLE - self.hide) / SUPPLE) for w in self.worn)


class Fighter(NamedTuple):
    bodies: tuple[Body, ...]            # himself, the mount, and the others on it
    size: int                           # of the largest of them
    mounted: bool = False
    stays: bool = False                 # the mount fights on when its rider is dead
    tramples: bool = False
    flies: bool = False
    fear: int = 0                       # squares round him where the enemy loses heart
    poison_cloud: int = 0               # and squares full of poison, of heat and of cold
    heat: int = 0
    cold: int = 0
    quick: bool = False                 # does everything twice as often
    lives: int = 0                      # to spare: so often he stands up again as he was
    second: Fighter | None = None       # what stands up in his place when he falls for good
    fits: int = 1                       # how many find room on a square
    skirmishes: bool = False


Buff = Callable[[Fighter], Fighter]


# from the game's tables

def _weapons(k: game_tables.Kind) -> tuple[Weapon, ...]:
    table = game_tables._start(game_tables.WEAPON, (1, "Spear"), (2, "Pike"))
    numbers = [n for n in game_tables._read("10h", game_tables._units() + k.number * game_tables.UNIT + game_tables.WEAPONS_AT) if n > 0]
    out = []
    for n, arm in zip(numbers, k.arsenal, strict=True):
        if arm.far:
            continue
        at = table + n * game_tables.WEAPON
        row, (bits,) = game_tables._read("15h", at + 36), game_tables._read("Q", at + 64)
        out.append(Weapon(arm.name, arm.damage + 0.25 * arm.both, bool(bits & 1) * (1.25 if arm.both else 1.0), arm.attack, arm.length + (k.size >= 6), arm.pace,
                          arm.pierces, arm.negates, arm.stabs, arm.cuts, arm.crushes, arm.charges, arm.once, bool(arm.both), not bits >> MUNDANE & 1,
                          row[8] == DRAINS, "flail" in arm.name.lower() or "morning" in arm.name.lower(), _after(table, game_tables._read("h", at + 80)[0])))
    return tuple(out)


def _after(table: int, number: int) -> tuple[int, int, bool, bool]:
    """What comes after the blow is a row of its own in the table of weapons; its number is below 0 if a hit without a wound is enough."""
    if not number:
        return 0, 0, False, False
    at = table + abs(number) * game_tables.WEAPON
    row, (bits,) = game_tables._read("15h", at + 36), game_tables._read("Q", at + 64)
    if row[8] not in (DAMAGE, TIRES, POISONS) or bits >> RESISTED & 1:
        return 0, 0, False, False
    return row[8], row[2], bool(bits & 128), number < 0


def _body(k: game_tables.Kind) -> Body:
    has = k.abilities
    regrows = has.get("regeneration", 0) if INANIMATE not in k.flags and UNDEAD not in k.flags else has.get("undregen", 0) if UNDEAD in k.flags else has.get("reconst", 0)
    table = game_tables._start(game_tables.ARMOR, (1, "Buckler"), (3, "Kite Shield"))
    worn = dict.fromkeys(game_tables.BODY_PLACES, 0)
    for n in game_tables._read("5h", game_tables._units() + k.number * game_tables.UNIT + game_tables.ARMOR_AT):
        row = game_tables._read("12h", table + n * game_tables.ARMOR + 36) if n > 0 else ()
        for sort, solid in zip(row[::2], row[1::2]):
            for place, number in game_tables.BODY_PLACES.items():
                if sort in (number, game_tables.WHOLE_BODY):
                    worn[place] = max(worn[place], solid)
    return Body(k.health, k.size, k.strength, k.attack, k.nimble, k.cover[1], k.guard, k.protection, tuple(worn.values()), k.tiring, k.morale, k.resistance,
                k.pace, _weapons(k), regrows / 100, has.get("reinvigoration", 0), matchups.ETHEREAL in k.flags, has.get("awe", 0), has.get("animalawe", 0),
                has.get("berserk", 0), ANIMAL in k.flags, has.get("poisonres", 0), has.get("invulnerable", 0), has.get("fireshield", 0),
                has.get("fireres", 0), has.get("coldres", 0), has.get("unsurr", 0))


@lru_cache(None)
def fighter(number: int) -> Fighter:
    """A soldier of this type as the game's tables have him."""
    k = game_tables.kind(number)
    riding = [k, k.rides, *k.crew] if k.rides else [k]
    size = max(b.size for b in riding)
    return Fighter(tuple(_body(b) for b in riding), size, bool(k.rides), len(riding) > 2, any(b.tramples for b in riding), (k.rides or k).flies,
                   max(b.abilities.get("fear", 0) for b in riding),
                   *(max(max(b.abilities.get(word, 0), AURA * (flag in b.flags)) for b in riding) for word, flag in CLOUDS), fits=max(1, (ROOM + k.abilities.get("formationfighter", 0)) // size),
                   skirmishes="undisciplined" in k.abilities, lives=int(k.stands_up), second=fighter(then) if (then := k.abilities.get("secondshape", 0)) > 0 and then != number else None)


# what a buff changes

def each(one: Fighter, change: Callable[[Body], Body]) -> Fighter:
    """The same with everybody's body changed, horses too."""
    return one._replace(bodies=tuple(map(change, one.bodies)))


def himself(one: Fighter, change: Callable[[Body], Body]) -> Fighter:
    """The same with only the soldier changed, and not his mount."""
    return one._replace(bodies=(change(one.bodies[0]), *one.bodies[1:]))


def nimbler(one: Fighter, more: int) -> Fighter:
    return each(one, lambda b: b._replace(defence=b.defence + more))


def better_at_arms(one: Fighter, more: int) -> Fighter:
    return each(one, lambda b: b._replace(attack=b.attack + more))


def tougher(one: Fighter, more: int) -> Fighter:
    """With a thicker hide. It adds less to those in armour, as the game reckons it."""
    return each(one, lambda b: b._replace(hide=b.hide + more))


def stronger(one: Fighter, more: int) -> Fighter:
    return each(one, lambda b: b._replace(strength=b.strength + more,
                                          weapons=tuple(w._replace(damage=w.damage + more * w.strength) for w in b.weapons)))


def larger(one: Fighter, share: float) -> Fighter:
    """With this share of his health on top."""
    return each(one, lambda b: b._replace(health=round(b.health * (1 + share))))


def braver(one: Fighter, more: int) -> Fighter:
    return each(one, lambda b: b._replace(morale=b.morale + more))


def regenerating(one: Fighter, share: float) -> Fighter:
    return each(one, lambda b: b._replace(regrows=b.regrows + share))


def reinvigorated(one: Fighter, more: int) -> Fighter:
    return each(one, lambda b: b._replace(recovers=b.recovers + more))


def ethereal(one: Fighter) -> Fighter:
    return each(one, lambda b: b._replace(ethereal=True))


def awesome(one: Fighter, much: int) -> Fighter:
    return each(one, lambda b: b._replace(awe=b.awe + much))


def quickened(one: Fighter) -> Fighter:
    """Twice as fast in all he does, and 2 better at striking and at not being struck: the manual of mods says so of the item."""
    return better_at_arms(nimbler(one, 2), 2)._replace(quick=True)


def living_again(one: Fighter, times: int = 1) -> Fighter:
    """With so many more lives to spare. The tables give one to those who have any; how many it is depends on the dominion where he was raised."""
    return one._replace(lives=one.lives + times)
