"""The game's own tables, read from the installed Dominions 6 program file: units, spells, items, sites, nations.

Nothing here is typed in from a guide. The program is only read, never run or changed for this. Each table
is found by what it contains, not by a fixed position, so an update that moves it does no harm; an update
that changes the shape of the records is noticed and refused.

The meaning of many fields was learned from the open extractor behind the community's mod inspector
(github.com/larzm42/dom6utils). We checked the results against the game itself: see docs/bot/findings.md.
"""
from __future__ import annotations

import re
import struct
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from functools import cached_property, lru_cache

from .constants import SEA

PATHS = ("fire", "air", "water", "earth", "astral", "death", "nature", "glamour", "blood", "holy")
SCHOOL_NAMES = ("Conjuration", "Alteration", "Evocation", "Construction", "Enchantment", "Thaumaturgy", "Blood", "Divine")
SLOTS = {1: "one-handed weapon", 2: "two-handed weapon", 3: "missile weapon", 4: "shield", 5: "armor", 6: "helmet",
         7: "boots", 8: "misc", 9: "barding"}
HANDS = {"shield": 1, "one-handed weapon": 1, "two-handed weapon": 2}           # how many hands it takes

UNIT, SPELL, ITEM, WEAPON, ARMOR, SITE, NATION = 888, 280, 528, 152, 104, 312, 3000
# leadership: which flag gives how many troops a commander can lead
LEADS = {88: 0, 89: 10, 90: 100, 91: 150, 92: 200}
MAGIC_LEADS = {67: 10, 68: 50, 69: 100, 70: 150, 71: 200}            # the same for magic beings, and for undead and demons
UNDEAD_LEADS = {72: 10, 73: 50, 74: 100, 75: 150, 76: 200}
MAGIC_LED_BY = {"fire": 10, "air": 10, "water": 10, "earth": 10, "astral": 20, "nature": 10, "glamour": 10, "blood": 10}    # more for each level, manual p. 75
UNDEAD_LED_BY = {"death": 50, "blood": 10}
LED = {214: 25, 2660: 20}                   # Beast Trainer and Mallqui, whose flags say 50: seen in staged fights
LEAD_GOLD = {10: 15, 50: 30, 100: 60, 150: 100, 200: 150}
TOP_PATH = (0, 15, 30, 60, 90, 120, 150, 180, 210, 240, 270, 300)       # by half levels
OTHER_PATH = (0, 10, 20, 40, 60, 80, 100, 120, 140, 160, 180, 200)
PRIEST = (0, 10, 20, 30, 40, 60, 100, 100, 140, 160)
# keys in a unit's list of special values
INSPIRES, RESEARCH_BONUS, SEDUCES, HEALS, MOUNT, RIDERS, CO_RIDER = 368, 121, 298, 354, 1015, 1019, 1018


SLOT_MASK = 182
COLD_ONLY = 491                             # 10 and the cold it takes where it is hired, season included (`View.chill`)
PEOPLE = 168                                 # the size of a row in the table of local peoples
REGION = 289                                 # in a nation: a part of the world it belongs to; one may have several
LIMIT = 381                                 # how many can be recruited in a month; below 0: only where a magic site offers it
ARMOR_BURDEN = 64                           # how much each piece of armour slows whoever wears it
UNHAMPERED, MAP_SPEED, FLIGHT = 583, 426, 230   # of a type: armour does not slow it on the map, moves that much farther, its map move in flight
MAGIC_ARMOR, MARCH_LOSS = 557, 582          # of a piece of armour: it is magic, takes that much map move instead of what its weight says
WEAPON_ARMS, ARMOR_ARMS = 94, 68             # resources each weapon and each piece of armour costs
BODY_PLACES, WHOLE_BODY = {"head": 1, "chest": 2, "arms": 3, "legs": 4}, 6     # what a piece of armour covers
OLDEST, START_DOMINION, PATH_COST, REGENERATES, DIVINE = 284, 242, 243, 1065, 1130     # of a type: the age it lives to, and what lengthens it
MAGIC_BEING, ANIMAL, UNDEAD, DEMON, SPIRIT, COLD_BLOODED, INANIMATE = 0, 2, 5, 20, 25, 29, 30     # marks of a type that decide how old it gets
RESISTS, HEATED, CHILLED = {"fire": 9, "cold": 6, "shock": 18, "poison": 10}, 7, 16               # marks of a type for what does it little harm
AGEING = ((3, 6), (2, 5), (1.6, 4), (1.4, 3), (1.2, 2), (1, 1))     # this many times the age it lives to -> how many times old age counts
OWN_BURDEN = 52                             # in a unit type: its encumbrance without any armour
WEAPONS_AT, ARMOR_AT = 832, 852             # in a unit type: the numbers of what it wears
ITEM_WEAPON, ITEM_ARMOR = 44, 46            # in an item: the weapon or the armour it is
SLOT_BITS = {"hand": range(1, 9), "missile weapon": range(9, 13), "helmet": range(13, 16), "armor": range(16, 17),
             "boots": range(17, 18), "misc": range(18, 24)}
DEFAULT_SLOTS = 2 | 4 | 1 << 9 | 1 << 13 | 1 << 16 | 1 << 17 | 1 << 18 | 1 << 19
CHANGED = 100_000                       # from here on the numbers belong to types that `changed` made
_CHANGED: list[Kind] = []
FORGE_BONUS, REBATE, COST_1, COST_2, NO_FORGE_BONUS = 453, 574, 1400, 1401, 1402
BERSERK_AT_ONCE = 1129                      # of an item: the manual's "Instant Berserk"


class DataError(RuntimeError):
    """The game's tables are not where or what we expect."""


@lru_cache(1)
def _exe() -> bytes:
    from .run_game import find_install

    found = find_install()
    if not found:
        raise DataError("Dominions 6 was not found, and its tables are needed for this.")
    # Steam ships the Windows program on every system. The tables are read from it, as compilers lay programs out differently.
    windows = found.folder / "Dominions6.exe"
    return (windows if windows.exists() else found.exe).read_bytes()


@lru_cache(None)
def _start(size: int, *names: tuple[int, str]) -> int:
    """Where record 0 of a table is, given a few records we know by number and name."""
    d, at = _exe(), -1
    (first, name), *rest = names
    while (at := d.find(b"\0" + name.encode("latin-1") + b"\0", at + 1)) >= 0:       # many times faster than a pattern
        zero = at + 1 - first * size
        if zero > 0 and all(_text(zero + i * size) == other for i, other in rest):
            return zero
    raise DataError(f"The game's table with {name} was not found. The game may have been updated.")


def _text(at: int, most: int = 36) -> str:
    raw = _exe()[at:at + most].split(b"\0")[0]
    try:
        return raw.decode("utf-8")              # the accent in Pyrène
    except UnicodeDecodeError:
        return raw.decode("latin-1")


def _read(fmt: str, at: int) -> tuple:
    return struct.unpack_from("<" + fmt, _exe(), at)


def _pairs(at: int) -> list[tuple[int, int]]:
    out = []
    while (key := _read("I", at)[0]):
        out.append((key, _read("q", at + 8)[0]))
        at += 16
    return out


@lru_cache(1)
def ability_names() -> dict[int, str]:
    """What the numbers in a unit's or an item's list of special values mean, in the game's own modding words.

    The program's mod reader compares each command with a word and hands over the number it stands for.
    One routine receives them all, so it is the one called most often in that way.
    """
    d = _exe()
    head, = struct.unpack_from("<I", d, 60)
    count, skip = struct.unpack_from("<H", d, head + 6)[0], struct.unpack_from("<H", d, head + 20)[0]
    parts = [struct.unpack_from("<8s4I", d, head + 24 + skip + 40 * i) for i in range(count)]
    _, _, base, length, raw = parts[0]              # the program's instructions
    calls = defaultdict(list)
    for m in re.finditer(rb"\x48\x8d\x15", d[raw:raw + length]):
        at = m.start()
        spot = base + at + 7 + struct.unpack_from("<i", d, raw + at + 3)[0]
        where = next((spot - va + r for _, _, va, n, r in parts if va <= spot < va + n), None)
        word = where and re.match(rb"([a-z][a-z0-9_]{1,24})\0", d[where:where + 26])
        if not word:
            continue
        after = d[raw + at + 7:raw + at + 75].split(m[0])[0]
        key = re.search(rb"(?s)\xb8(..\0\0)", after)
        call = key and re.search(rb"(?s)\xe8(....)", after[key.end():])
        if call:
            to = at + 7 + key.end() + call.end() + struct.unpack("<i", call[1])[0]
            calls[to].append((struct.unpack("<I", key[1])[0], word[1].decode()))
    best = max(calls.values(), key=len, default=[])
    names: dict[int, str] = {}
    for key, word in best:
        names.setdefault(key, word)
    if names.get(574) != "nationrebate" or names.get(132) != "alchemy":
        raise DataError("The game's list of ability names was not found. The game may have been updated.")
    return names


def _named(values) -> dict[str, int]:
    names = ability_names()
    return {names[k]: v for k, v in values if k in names}


def _units() -> int:
    return _start(UNIT, (114, "Commander of Ulm"), (325, "Master Smith"), (1973, "Black Priest"))


@lru_cache(1)
def _magic() -> dict[int, list[tuple[int, int]]]:
    """Unit -> [(path or mask of paths, level or chance)]: 12 bytes each, in one long list."""
    d = _exe()
    known = struct.pack("<9i", 325, 3, 2, 325, 0, 1, 325, 3456, 20)         # the Master Smith
    at = d.find(known)
    if at < 0:
        raise DataError("The list of magic paths was not found. The game may have been updated.")

    def entry(at: int):
        u, path, level = _read("3i", at)
        return (u, path, level) if 0 < u < 9000 and 0 <= path < 200000 and 0 < level < 1000 else None

    while entry(at - 12):
        at -= 12
    out = defaultdict(list)
    while (e := entry(at)):
        out[e[0]].append(e[1:])
        at += 12
    return dict(out)


@dataclass(frozen=True)
class Arm:
    """One weapon in the hands of one type of unit."""
    name: str
    damage: int                                 # with the strength of whoever swings it, where that counts
    attack: int
    defence: int
    pace: float                                 # strikes in a round
    length: int
    shots: int                                  # 0 for what stays in the hand
    once: bool                                  # a lance: only the first charge
    pierces: bool                               # half of the armour counts
    negates: bool                               # none of it does
    stabs: float = 0                            # the shares of piercing, crushing and cutting: a weapon can be more than one
    crushes: float = 0
    cuts: float = 0
    both: int = 0                               # the strength behind a weapon that takes both hands
    reach: int = 0                              # squares it flies
    charges: bool = False                       # a lance of any sort: the first blow does more

    @property
    def far(self) -> bool:
        return self.shots > 0


@dataclass(frozen=True)
class Kind:
    """A type of unit."""
    number: int
    name: str
    size: int
    health: int
    protection: int
    strength: int
    attack: int
    defence: int
    resistance: int
    morale: int
    precision: int
    speed: int                                  # in battle
    map_move: int
    base_gold: int
    resources: int
    slots_needed: int                           # commander points; 0 where the game works it out
    flags: frozenset = field(repr=False)
    values: tuple = field(repr=False)
    magic: tuple = ()                           # (path, level) and (mask of paths, chance)
    base: int = 0                               # the type in the game's table, for one that `changed` made
    items: tuple[int, ...] = ()                 # what such a one wears
    fortified: bool = False                     # whether a blessing halves what every weapon does to him
    misty: bool = False                         # whether every wound takes a single point of health
    lucky: bool = False                         # whether three deadly blows in four miss
    quick: bool = False                         # whether he strikes twice where others strike once

    @property
    def row(self) -> int:
        """Where the game's table has it."""
        return _units() + (self.base or self.number) * UNIT

    @cached_property
    def weapon_rows(self) -> tuple[int, ...]:
        """The weapons in its hands and of its body, by number. A weapon of its items takes the place of those it was born holding, a bow only that
        of its own bow."""
        table = _start(WEAPON, (1, "Spear"), (2, "Pike"))
        bits = lambda n: _read("Q", table + n * WEAPON + 64)[0]                    # noqa: E731
        far = lambda n: _read("h", table + n * WEAPON + 56)[0] != 0                 # noqa: E731
        given = [(item(i).slot, n) for i in self.items if (n := _read("h", _items() + i * ITEM + ITEM_WEAPON)[0]) > 0]
        bow, sword = (any(slot.endswith(sort) for slot, _ in given) for sort in ("missile weapon", "handed weapon"))
        shield = any(item(i).slot == "shield" for i in self.items)
        own = [n for n in _read("10h", self.row + WEAPONS_AT) if n > 0]
        kept = [n for n in own if bits(n) >> 27 & 1 or not (bow if far(n) else sword or shield and bits(n) & 2)]       # a shield leaves no hand for a pike
        return tuple(kept + [n for _, n in given])

    @cached_property
    def armour_rows(self) -> tuple[int, ...]:
        """What it wears, by number. A piece among its items takes the place of its own of that sort."""
        own = [n for n in _read("5h", self.row + ARMOR_AT) if n > 0]
        given = [n for i in self.items if (n := _read("h", _items() + i * ITEM + ITEM_ARMOR)[0]) > 0]
        sort = lambda n: _read("h", _start(ARMOR, (1, "Buckler"), (3, "Kite Shield")) + n * ARMOR + ARMOR_BURDEN + 2)[0]       # noqa: E731
        return tuple([n for n in own if sort(n) not in {sort(g) for g in given}] + given)

    def value(self, key: int, default: int = 0) -> int:
        return next((v for k, v in self.values if k == key), default)

    @cached_property
    def abilities(self) -> dict[str, int]:
        """Everything special about it, in the words mods use."""
        return _named(self.values)

    @cached_property
    def resists(self) -> dict[str, int]:
        """How well it withstands each sort of harm. The game's table lists only what is out of the ordinary: marks give 15 each, an aura of heat or
        cold 10 more, and undead and lifeless beings 10 more against poison. That is what the manual prints for its creatures."""
        more = {"fire": HEATED in self.flags, "cold": CHILLED in self.flags, "shock": False, "poison": UNDEAD in self.flags or INANIMATE in self.flags, "acid": False}
        return {sort: self.abilities.get(sort + "res", 0) + 15 * (RESISTS.get(sort) in self.flags) + 10 * extra for sort, extra in more.items()}

    @cached_property
    def stands_up(self) -> bool:
        """Whether it has a life to spare: when it falls it stands up again, with all its health. See "A second life" in docs/bot/findings.md."""
        return self.abilities.get("extralives", 0) > 0

    @cached_property
    def endures(self) -> float:
        """The health that has to be taken from it before it stays down."""
        return self.health * (1 + self.stands_up)

    @property
    def weapons(self) -> list[str]:
        table = _start(WEAPON, (1, "Spear"), (2, "Pike"))
        ids = self.weapon_rows
        return [name for n in ids if n > 0 and (name := _text(table + n * WEAPON))]

    @property
    def armour(self) -> list[str]:
        table = _start(ARMOR, (1, "Buckler"), (3, "Kite Shield"))
        ids = self.armour_rows
        return [name for n in ids if n > 0 and (name := _text(table + n * ARMOR))]

    @cached_property
    def burden(self) -> int:
        """What its armour weighs it down by."""
        table = _start(ARMOR, (1, "Buckler"), (3, "Kite Shield"))
        return sum(_read("h", table + n * ARMOR + ARMOR_BURDEN)[0] for n in self.armour_rows if n > 0)

    @cached_property
    def appearing(self) -> tuple[tuple[int, float], ...]:
        """The types that stand beside it when a battle starts, and how many of each on average, such as the stags of the Great Stag.
        Yllerion's come from a group that no table names, so they are missing here."""
        out = []
        for word, other in self.abilities.items():
            if other > 0 and (dice := re.fullmatch(r"batstartsum(\d)(?:d(\d))?", word)):
                out.append((other, int(dice[1]) * ((1 + int(dice[2])) / 2 if dice[2] else 1)))
        return tuple(out)

    @cached_property
    def rides(self) -> Kind | None:
        mount = self.value(MOUNT)
        return kind(mount) if mount > 0 and mount != self.number else None

    @cached_property
    def crew(self) -> tuple["Kind", ...]:
        """Who else sits on the mount, such as the two archers on a mammoth."""
        more = self.abilities.get("coridermnr", 0)
        return (kind(more),) * (self.abilities.get("nofriders", 1) - 1) if more else ()

    @property
    def pace(self) -> int:
        """Its speed on the battlefield: a step takes 10,000 ticks divided by this. Checked against logged steps of seven types.
        A rider goes at the speed of the mount."""
        if mount := self.rides:
            return mount.pace
        return max(2, self.speed - self.burden)

    @property
    def hampered(self) -> int:
        """What its body armour, or barding, takes from its map move. The game says 2 for each point of encumbrance and 6 at most, or a number
        of the armour's own; magic makes it a point lighter. Shields and helmets do not count, and what never tires feels only half."""
        if self.value(UNHAMPERED):
            return 0
        table, at, total = _start(ARMOR, (1, "Buckler"), (3, "Kite Shield")), self.row, 0
        for row in (table + n * ARMOR for n in self.armour_rows if n > 0):
            weight, sort = _read("2h", row + ARMOR_BURDEN)
            special = dict(zip(_read("4i", row + 72), _read("4i", row + 88)))
            if sort in (5, 9):                                              # as in SLOTS
                light = weight > 0 and special.get(MAGIC_ARMOR, 0) > 0
                total += special.get(MARCH_LOSS, min(6, 2 * (weight - light)))
        return int(total / 2) if total > 0 and _read("h", at + OWN_BURDEN)[0] == 0 else total

    def oldest(self, levels: dict[str, int]) -> int:
        """The age from which one with this magic is old, read out of the game's program. The magic that keeps it going adds half as much
        again for each level, counted on no more than 250 years; fire takes a twentieth."""
        age = self.value(OLDEST)
        if age <= 0:
            if DEMON in self.flags:
                age = 1000
            elif UNDEAD in self.flags:
                age = 1000 if SPIRIT in self.flags else 500
            elif INANIMATE in self.flags:
                age = 200 * self.size
            elif SPIRIT in self.flags:
                age = 150
            else:
                age = 90 if MAGIC_BEING in self.flags else 50 if ANIMAL not in self.flags else self.size * (8 if self.resistance > 5 else 4)
                age *= 3 if self.value(REGENERATES) > 0 else 1
            if COLD_BLOODED in self.flags:
                age += age // 2
            if self.value(START_DOMINION) > 1:
                age = max(age, 5000)
            elif self.value(START_DOMINION) > 0 or self.value(PATH_COST) > 0:
                age = max(age, 500 if self.size <= 7 else 1000)
            elif self.value(DIVINE):
                age = max(age, 1000)
        counted = min(age, 250)
        for mark, path in ((UNDEAD, "death"), (DEMON, "blood"), (INANIMATE, "earth")):
            if mark in self.flags:
                return age + counted * levels.get(path, 0) // 2
        return age + counted * levels.get("nature", 0) // 2 - (counted // 20 * levels.get("fire", 0) if age >= 40 else 0)

    def ageing(self, age: int, levels: dict[str, int]) -> int:
        """How many times old age counts for a commander of this age and magic: 0 while not old, 6 at most."""
        oldest = self.oldest(levels)
        return next((times for share, times in AGEING if age >= share * oldest), 0)

    @lru_cache(None)
    def march(self, leads: bool = False, ageing: int = 0, wound: str = "") -> int:
        """Its map move as the game counts it when armies march, which is not the number in the table: a commander (*leads*) goes 2 farther,
        armour slows, and riders go as far as their mount. Read out of the game's program and borne out by scripts/measure_marching.py. Of a commander
        *ageing* (see there) takes 2 each time and 6 at most, and *wound* is "limp" or "crippled"; neither slows flight. It leaves out items and
        spells."""
        if self.rides:
            return self.rides.march(leads)
        move = self.map_move
        if move <= 0 or move >= 100:                                        # stays where it is, or goes wherever it likes
            return max(0, move)
        if move <= 5:                                                       # still in lands a month, as in older versions of the game
            move = 6 * move + (8 if self.flies else 2)
        move += 2 * leads
        if move > 40:
            move = (move + 2) // 5 * 5
        move -= min(6, 2 * ageing) + self.hampered
        move = max(2, move // 4 if wound == "crippled" else move - 4 * (wound == "limp")) + self.value(MAP_SPEED)
        return max(move, 2, (self.value(FLIGHT) or 20) - self.hampered) if self.flies else move

    @property
    def arms(self) -> int:
        """Resources it takes to equip one, with mount and crew. Gear is dearer for the big and cheaper for the small: measured by
        hosting, a size 6 giant pays double and a size 2 dog two thirds."""
        weapon, armour = _start(WEAPON, (1, "Spear"), (2, "Pike")), _start(ARMOR, (1, "Buckler"), (3, "Kite Shield"))
        at = self.row
        gear = sum(_read("h", weapon + n * WEAPON + WEAPON_ARMS)[0] for n in self.weapon_rows if n > 0) \
            + sum(_read("h", armour + n * ARMOR + ARMOR_ARMS)[0] for n in self.armour_rows if n > 0)
        mount = self.value(MOUNT)
        fit = (self.abilities.get("ressize") or self.size) / 3
        return max(1, int(self.resources + gear * fit) + (kind(mount).arms if mount > 0 and mount != self.number else 0) + sum(k.arms for k in self.crew))

    @property
    def points(self) -> int:
        """Recruitment points it takes to raise one, as a soldier. An estimate.

        We hosted months with nothing but points in short supply and fitted this to 104 types of 15 nations. It is off by 14% on
        average. An ordinary soldier takes 9. The game goes by how dear one is for its kind, so a 7 gold slave takes 3
        and a 15 gold guard 20, while a giant is dear anyway and takes 17.
        """
        base = _read("i", self.row + 868)[0]
        if 0 < base < 1000:
            cost = float(base)
        else:
            usual = round(base / 1000) or 10
            dear = (self.base_gold % 10000) / usual - 1
            cost = 9.2 + min(6.3, 0.54 * max(0, usual - 16)) + base - 1000 * usual
            cost += 24.7 * dear / (1 + 0.31 * dear) if dear > 0 else 22 * dear
            cost = max(3.0, cost - 5 * ("undisciplined" in self.abilities))
        mount = self.value(MOUNT)
        return max(1, round(cost + (kind(mount).points if mount > 0 and mount != self.number else 0)))

    @property
    def cover(self) -> tuple[float, int]:
        """How well its armour covers it on average, and what its shield adds to not being hit."""
        table, body, head, shield = _start(ARMOR, (1, "Buckler"), (3, "Kite Shield")), 0.0, 0, 0
        for n in self.armour_rows:
            if n > 0:
                sort, *row = _read("16h", table + n * ARMOR + 36)       # body: chest, then arms and legs with a number before each
                if sort == 2:
                    body = max(body, (2 * row[0] + row[2] + row[4]) / 4)
                elif sort == 1:
                    head = row[0]
                elif sort == 5:
                    shield = max(shield, row[12])
        worn, skin = 0.85 * body + 0.15 * head, self.protection
        return skin + worn * (40 - skin) / 40, shield                   # the thicker the hide, the less mail adds: never over 40

    @cached_property
    def cover_by_place(self) -> dict[str, int]:
        """How well each place of the body is covered, hide and armour together, without the shield. The game's table says for every helmet,
        cuirass, pelt or barding which places it covers; how often a blow meets each is in battle-rules.md."""
        table, worn, skin = _start(ARMOR, (1, "Buckler"), (3, "Kite Shield")), dict.fromkeys(BODY_PLACES, 0), self.protection
        for n in self.armour_rows:
            row = _read("12h", table + n * ARMOR + 36) if n > 0 else ()
            for sort, solid in zip(row[::2], row[1::2]):
                for place, number in BODY_PLACES.items():
                    if sort in (number, WHOLE_BODY):
                        worn[place] = max(worn[place], solid)
        return {place: int(skin + solid * (40 - skin) / 40) for place, solid in worn.items()}

    @cached_property
    def tiring(self) -> int:
        """What a round of its blows tires it: its own encumbrance and that of its armour, and a point for every weapon wielded beside the first.
        What has none of its own never tires."""
        own = _read("h", self.row + OWN_BURDEN)[0]
        weapon, wielded = _start(WEAPON, (1, "Spear"), (2, "Pike")), 0
        for n in self.weapon_rows:
            if n > 0:
                far, bits = _read("h", weapon + n * WEAPON + 56)[0], _read("Q", weapon + n * WEAPON + 64)[0]
                wielded += far == 0 and not bits >> 27 & 1
        return own + self.burden + max(0, wielded - 1) if own > 0 else 0

    @property
    def tires(self) -> int:
        """What of `tiring` stays with it, a round."""
        return max(0, self.tiring - self.abilities.get("reinvigoration", 0))

    @cached_property
    def guard(self) -> int:
        """The armour of its shield, which counts only for a blow that lands on the shield."""
        table = _start(ARMOR, (1, "Buckler"), (3, "Kite Shield"))
        rows = [_read("2h", table + n * ARMOR + 36) for n in self.armour_rows if n > 0]
        return max((solid for sort, solid in rows if sort == 5), default=0)

    @property
    def blows(self) -> tuple[int, int]:
        """Damage of all its strikes together, and of its best shot."""
        table, strikes, shot = _start(WEAPON, (1, "Spear"), (2, "Pike")), 0, 0
        for n in self.weapon_rows:
            if n > 0:
                row = _read("11h", table + n * WEAPON + 36)
                if row[10] > 0:                                         # it has a range
                    shot = max(shot, row[2])
                else:
                    strikes += row[2] + self.strength
        return strikes, shot

    @cached_property
    def arsenal(self) -> tuple[Arm, ...]:
        """Each weapon it carries, with what it does in these hands."""
        table, out, held = _start(WEAPON, (1, "Spear"), (2, "Pike")), [], []
        for n in self.weapon_rows:
            if n > 0:
                at = table + n * WEAPON
                row = _read("15h", at + 36)
                bits, = _read("Q", at + 64)
                far, times, ammo = row[10] != 0, row[11] or 1, row[12]
                sorts = [bits >> 38 & 1, bits >> 39 & 1, bits >> 40 & 1]
                force = self.strength if bits & 1 else self.strength // 2 if bits >> 58 & 1 else self.strength // 3 if bits >> 62 & 1 else 0   # bows a half, crossbows a third
                out.append(Arm(_text(at), row[2] + force, row[6], row[7],
                               times if times > 0 else 1 / -times, row[9], max(1, ammo) if far else 0,
                               not far and ammo == 1, bool(bits & 64), bool(bits & 128),
                               *(s / max(1, sum(sorts)) for s in sorts), self.strength if bits & 3 == 3 and not far else 0,
                               row[10] if row[10] >= 0 else self.strength // -row[10], bool(bits >> 31 & 1)))
                held.append(not far and not bits >> 27 & 1)             # no hoof, bite or lance: those come on top
        if sum(held) > 1:                                               # two weapons get in each other's way, by how long they are
            hinder = max(0, sum(a.length for a, h in zip(out, held) if h) - self.abilities.get("ambidextrous", 0))
            out = [replace(a, attack=a.attack - hinder) if h else a for a, h in zip(out, held)]
        if self.quick:
            out = [replace(a, pace=2 * a.pace) if not a.far and not a.once else a for a in out]
        return tuple(out)

    @cached_property
    def nimble(self) -> int:
        """Its defence with everything it wears and holds, but not what a shield stops."""
        table = _start(ARMOR, (1, "Buckler"), (3, "Kite Shield"))
        worn = 0
        for n in self.armour_rows:
            if n > 0:
                row = _read("14h", table + n * ARMOR + 36)
                worn += 0 if row[0] == 5 else row[13]
        return self.defence + worn + sum(a.defence for a in self.arsenal if not a.far)

    @property
    def gear(self) -> list[str]:
        """The weapons and armour these come with."""
        return self.weapons + self.armour

    @property
    def slots(self) -> dict[str, int]:
        """How many items of each sort it can use."""
        mask = self.value(SLOT_MASK) or DEFAULT_SLOTS
        return {name: sum(mask >> b & 1 for b in bits) for name, bits in SLOT_BITS.items()}

    def can_wear(self, items: Iterable[Item]) -> bool:
        """Whether it has room for all of them at once."""
        used: dict[str, int] = defaultdict(int)
        for i in items:
            used["hand" if i.slot in HANDS else i.slot] += HANDS.get(i.slot, 1)
        return all(n <= self.slots.get(slot, 0) for slot, n in used.items())

    @property
    def levels(self) -> dict[str, int]:
        """Magic every one of these has. Random paths are not included."""
        out: dict[str, int] = defaultdict(int)
        for path, level in self.magic:
            if path < 10:
                out[PATHS[path]] += level
        return dict(out)

    @property
    def mage(self) -> bool:
        return any(p != 9 and (p < 10 or p & 0xFF80) for p, _ in self.magic)

    @property
    def priest(self) -> int:
        return self.levels.get("holy", 0)

    @property
    def holy(self) -> int:
        """Holy points it takes to raise one: most sacred troops take one, giants among them two or three."""
        return (self.abilities.get("holycost") or 1) if self.sacred else 0

    @property
    def sacred(self) -> bool:
        return 21 in self.flags

    @property
    def leads(self) -> int:
        """How many troops it can lead as a commander."""
        return LED.get(self.number, self.rank)

    @property
    def rank(self) -> int:
        """What its flags say it leads, which is what its price goes by."""
        return next((n for flag, n in LEADS.items() if flag in self.flags), 50)

    @property
    def needs_leader_for(self) -> str:
        """What its leader has to have a gift for: "undead", which goes for demons as well, "magic", or nothing. Who is both goes with the undead."""
        return "undead" if self.undead or DEMON in self.flags else "magic" if self.magical else ""

    def leads_summoned(self, sort: str, levels: dict[str, int]) -> int:
        """How many "undead" or "magic" soldiers it leads, with these levels of magic."""
        marks, paths = (UNDEAD_LEADS, UNDEAD_LED_BY) if sort == "undead" else (MAGIC_LEADS, MAGIC_LED_BY)
        return max((n for mark, n in marks.items() if mark in self.flags), default=0) + sum(paths.get(p, 0) * n for p, n in levels.items())

    @property
    def stealthy(self) -> bool:
        return 27 in self.flags or self.value(108) > 0

    @property
    def undead(self) -> bool:
        return 5 in self.flags

    @property
    def magical(self) -> bool:
        """A magic being. Like the undead, ordinary commanders cannot lead it."""
        return 64 in self.flags

    @property
    def slow(self) -> bool:
        """Slow to recruit: takes twice the place of another commander, and is a tenth cheaper."""
        return 35 in self.flags

    @property
    def place(self) -> int:
        """How much of a fort's month it takes to raise one as a commander: see forts.Fort.places. Hired out 84 types to see it.
        One for plain folk, two for sure magic, a high priest or a leader of many. The program sets a few itself."""
        magic = any(p < 9 or p > 9 and chance >= 100 for p, chance in self.magic)
        usual = 2 if magic or self.priest > 1 or self.leads >= 150 else 1
        return (self.slots_needed if 0 < self.slots_needed < 10 else usual) * (2 if self.slow else 1)

    @property
    def flies(self) -> bool:
        return 12 in self.flags

    @property
    def tramples(self) -> bool:
        """Walks over whoever is smaller."""
        return 13 in self.flags

    @property
    def spy(self) -> bool:
        return self.value(214) > 0

    @property
    def assassin(self) -> bool:
        return self.value(213) > 0


@lru_cache(None)
def kind(number: int) -> Kind:
    if number >= CHANGED:
        return _CHANGED[number - CHANGED]
    at = _units() + number * UNIT
    name = _text(at)
    if not 0 < number < 9000 or not name or name == "end":
        raise DataError(f"There is no unit type {number}.")
    speed, move, size, hp, prot, strength, _, prec, att, dfn, mr, mor = _read("12h", at + 40)
    rows = _read("6H", at + 872)
    return Kind(number, name, size, hp, prot, strength, att, dfn, mr, mor, prec, speed, move,
                _read("h", at + 862)[0], _read("h", at + 864)[0], _read("i", at + 868)[0] % 1000,
                frozenset(r * 16 + b for r in range(6) for b in range(16) if rows[r] >> b & 1),
                tuple(_pairs(at + 64)), tuple(_magic().get(number, ())))


@lru_cache(None)
def changed(number: int, items: tuple[int, ...] = (), **now) -> int:
    """The number of a type that is this one as it stands there: with these items, and with other values such as health or protection. It works
    wherever a type's number does, so nobody else has to know. The same change gives the same number."""
    _CHANGED.append(replace(kind(number), number=CHANGED + len(_CHANGED), base=kind(number).base or number, items=kind(number).items + items, **now))
    return _CHANGED[-1].number


@lru_cache(1)
def kinds() -> list[Kind]:
    """Every unit type in the game."""
    out = []
    for n in range(1, 9000):
        try:
            out.append(kind(n))
        except DataError:
            if out and n > out[-1].number + 200:
                break
    return out


@lru_cache(1)
def _peoples() -> int:
    """Where the game keeps what each sort of local people offers: a row each, troops, -2, commanders, -1."""
    barbarians, horse_tribe = struct.pack("<5i", 139, 140, -2, 141, -1), struct.pack("<4i", 137, -2, 136, -1)      # sorts 25 and 26
    at = _exe().find(barbarians)
    while at >= 0 and _exe()[at + PEOPLE:at + PEOPLE + 16] != horse_tribe:
        at = _exe().find(barbarians, at + 4)
    if at < 0:
        raise DataError("The table of local peoples was not found.")
    return at - 25 * PEOPLE


@lru_cache(None)
def locals_of(people: int) -> tuple[tuple[int, ...], tuple[int, ...]]:
    """Troops and commanders that this sort of local people offers to whoever holds their province."""
    if not 25 <= people < 120:
        return (), ()
    row = list(_read(f"{PEOPLE // 4}i", _peoples() + people * PEOPLE))
    if -1 not in row or -2 not in row or row.index(-2) > row.index(-1):
        return (), ()
    middle, end = row.index(-2), row.index(-1)
    troops, heads = row[:middle], row[middle + 1:end]
    return (tuple(troops), tuple(heads)) if all(0 < k < 9000 for k in troops + heads) else ((), ())


def _half_levels(k: Kind, best: bool) -> list[int]:
    half = [0] * 10
    for path, level in k.magic:
        if path < 10:
            half[path] += 2 * level
    for mask, chance in k.magic:
        if mask < 10:
            continue
        if chance % 100 == 0:
            chance = max(100, chance)
        among = [p for p in range(10) if mask >> 7 + p & 1]
        if chance <= 24 or not among or among == list(range(8)):
            continue
        pick = max if best else min
        half[pick(among, key=lambda p: half[p])] += (chance + 25) // 50
    return half


def _alone(k: Kind, commander: bool, best: bool = False) -> int:
    if k.base_gold < 5000:
        return k.base_gold
    cost = k.base_gold - 10000
    priest = 0
    if commander:
        half = _half_levels(k, best)
        lead = LEAD_GOLD.get(k.rank, 10) + (10 * max(k.value(INSPIRES), -2) if k.leads else 0)
        magic = half[:9]
        top = magic.index(max(magic))
        paths = sum((TOP_PATH if p == top else OTHER_PATH)[min(11, n)] for p, n in enumerate(magic)) if any(magic) else 0
        if paths:
            paths += 5 * max(-1, k.value(RESEARCH_BONUS))
        priest = PRIEST[min(9, half[9])]
        spying = 40 * k.assassin + 40 * k.spy + 60 * (k.value(SEDUCES) > 0)
        first, *others = sorted((lead, paths, priest, spying), reverse=True)
        cost += first + sum(v // 2 for v in others)
        cost += min(60, 10 * (k.value(HEALS) + 2)) if k.value(HEALS) else 0
        cost += 5 * (k.value(108) >= 40 or 27 in k.flags)
    cost += 10 * (1 in k.flags)
    if k.sacred or priest:
        cost = int(cost * 130 / 100)
    if k.slow or commander and 4 <= k.slots_needed <= 6:
        cost = int(cost * 90 / 100)
    return max(0, int(cost * 140 / 100) if commander else cost)


@lru_cache(None)
def gold(number: int, commander: bool = False) -> int:
    """What the game charges to recruit one of these."""
    k = kind(number)
    price = _alone(k, commander)
    if commander:
        price = (price + 3 * _alone(k, True, best=True)) // 4
    if (riders := k.value(RIDERS)) > 1:
        price += (riders - 1) * _alone(kind(k.value(CO_RIDER) or number), False)
    if k.value(MOUNT):
        price += _alone(kind(k.value(MOUNT)), False)
    return price - price % 5 if commander or price > 30 else price


UNDER_WATER, ONLY_UNDER_WATER = 23, 25          # among a spell's marks


@dataclass(frozen=True)
class Spell:
    number: int
    name: str
    school: str                     # empty for spells nobody can research
    level: int
    needs: dict[str, int] = field(hash=False)       # path -> level of the caster
    gems: int                       # of the first path; for a ritual this is always paid
    fatigue: int
    ritual: bool
    effect: int
    amount: int                     # a unit type, damage or something else, depending on the effect
    reach: int                      # a ritual's range in provinces, 0 for the caster's own
    nations: tuple[int, ...]        # who may research it, besides those of its regions; empty for everyone, if it has no region either
    regions: tuple[int, ...]        # parts of the world whose nations may research it, by the game's number
    barred: tuple[int, ...]         # nations that may not, whatever else holds
    area: int = 0                   # in battle: squares, 0 for a single target. From 1000 on more for a stronger caster, see `at_level`; 662 to 666 are parts of the field
    shots: int = 1                  # how many missiles or creatures, written in the same way
    distance: int = 0               # how far in battle, 5000 more where a stronger caster reaches farther
    precision: int = 0
    marks: frozenset = field(default=frozenset(), repr=False)       # its special attributes, by the numbers in the modding manual, "Spec bitmask"
    only_on: int = 0                # the kinds of ground from which alone it can be cast, as in a map file; 0 for any
    never_on: int = 0               # and those from which it cannot

    def castable_on(self, ground: int) -> bool:
        """Whether the game lets a mage cast it who stands on this kind of ground, given as in a map file. It takes the gems for others and nothing happens."""
        if UNDER_WATER not in self.marks if ground & SEA else ONLY_UNDER_WATER in self.marks:
            return False
        return not ground & self.never_on and (not self.only_on or bool(ground & self.only_on))

    def open_to(self, number: int) -> bool:
        """Whether this nation may research and cast it. The game refuses it to others without a word to the player."""
        if number in self.barred:
            return False
        return not (self.nations or self.regions) or number in self.nations or not _regions(number).isdisjoint(self.regions)


@lru_cache(None)
def _regions(number: int) -> frozenset[int]:
    """The parts of the world that a nation belongs to."""
    return frozenset(v for k, v in nation(number).values if k == REGION)


@lru_cache(None)
def spell(number: int) -> Spell:
    zero = _start(SPELL, (659, "Fireball"), (634, "Fire Darts"), (1283, "Augury"))
    at = zero + number * SPELL
    name = _text(at)
    if number <= 0 or not name or name == "end":
        raise DataError(f"There is no spell {number}.")
    school, level, first, second, n1, n2 = _read("6B", at + 36)
    cost, area, effect, distance, precision = _read("5h", at + 42)
    keys, values = _read("15i", at + 100), _read("15q", at + 160)
    special = [(k, v) for k, v in zip(keys, values) if k]
    needs = {PATHS[p]: n for p, n in ((first, n1), (second, n2)) if p < 10 and n}
    return Spell(number, name, SCHOOL_NAMES[school] if school < 8 else "", level, needs, cost // 100, cost % 100,
                 effect >= 10000, effect % 1000, _read("q", at + 56)[0],
                 next((v for k, v in special if k == 700), 0), *(tuple(v for k, v in special if k == key) for key in (278, 602, 279)),
                 area, _read("H", at + 64)[0], distance, precision, frozenset(i for i in range(64) if _read("Q", at + 80)[0] >> i & 1),
                 next((v for k, v in special if k == 702), 0), next((v for k, v in special if k == 703), 0))


@lru_cache(1)
def spells() -> list[Spell]:
    out = []
    while True:
        try:
            out.append(spell(len(out) + 1))
        except DataError:
            return out


@dataclass(frozen=True)
class Item:
    number: int
    name: str
    level: int                      # Construction needed; -1 for things nobody can forge
    needs: dict[str, int] = field(hash=False)
    slot: str
    nations: tuple[int, ...]        # who can forge it; empty for everyone
    values: tuple = field(repr=False, default=())

    @property
    def abilities(self) -> dict[str, int]:
        return _named(self.values)

    @property
    def frenzied(self) -> bool:
        """Whether its bearer goes berserk as the battle begins, and runs at the enemy whatever his orders are."""
        return bool(dict(self.values).get(BERSERK_AT_ONCE))

    @property
    def lifts(self) -> dict[str, int]:
        """By how many levels it raises its bearer in each path. Only paths count in which he has magic of his own."""
        out: dict[str, int] = defaultdict(int)
        for mark, n in self.values:
            for p in LIFTS.get(mark, ()):
                out[p] += n
        return dict(out)

    @property
    def battle_gems(self) -> dict[str, int]:
        """The gems that it gives its bearer in every battle."""
        return {p: n for p in PATHS[:9] if (n := self.abilities.get(f"tmp{p}gems", 0))}

    @property
    def gems(self) -> dict[str, int]:
        """What forging it costs, before any discount."""
        return self.price()

    def price(self, nation: int = 0, bonus: int = 0) -> dict[str, int]:
        """Gems to forge it for this nation, by a smith with this fixed forge bonus. The game's own prices agree."""
        has = dict(self.values)
        out = {}
        for (path, level), own in zip(self.needs.items(), (COST_1, COST_2)):
            cost = ITEM_GEMS[level] * (100 + has.get(own, 0)) / 100
            if (REBATE, nation) in self.values:
                cost *= 0.8
            if not has.get(NO_FORGE_BONUS):
                cost -= bonus / len(self.needs)
            out[path] = max(1, round(cost))
        return out


# Which paths an item raises: one of them, the elements, the sorceries, or all but holy. The manual's table of boosters agrees.
LIFTS = {10 + i: (p,) for i, p in enumerate(PATHS)} | {20: PATHS[:4], 21: PATHS[4:8], 22: PATHS[:9]}
ITEM_GEMS = {1: 5, 2: 10, 3: 15, 4: 25, 5: 40, 6: 60, 7: 80, 8: 100, 9: 120}


def _items() -> int:
    return _start(ITEM, (1, "Fire Sword"), (2, "Ice Sword"), (49, "Fire Brand"))


@lru_cache(None)
def item(number: int) -> Item:
    at = _items() + number * ITEM
    name = _text(at)
    if number <= 0 or not name or name == "end":
        raise DataError(f"There is no item {number}.")
    level, first, second, n1, n2, slot = _read("6b", at + 36)
    needs = {PATHS[p]: n for p, n in ((first, n1), (second, n2)) if 0 <= p < 9 and n > 0}
    return Item(number, name, 2 * level + 1 if 0 <= level < 5 else -1, needs, SLOTS.get(slot, ""),
                tuple(v for k, v in _pairs(at + 120) if k == 278), tuple(_pairs(at + 120)))


@lru_cache(1)
def items() -> list[Item]:
    out = []
    while True:
        try:
            out.append(item(len(out) + 1))
        except DataError:
            return out


@dataclass(frozen=True)
class Site:
    number: int
    name: str
    path: str
    level: int
    gems: dict[str, int] = field(hash=False)
    gold: int
    troops: tuple[int, ...]         # anyone who holds the site can hire these
    commanders: tuple[int, ...]
    home_troops: tuple[int, ...]    # only the nation whose capital it is
    home_commanders: tuple[int, ...]
    throne: int = 0                 # ascension points for whoever claims it; 0 if it is no throne
    arms: int = 0                   # resources a month


@lru_cache(None)
def site(number: int) -> Site:
    at = _start(SITE, (1, "The Smouldercone"), (2, "The Coral Towers")) + number * SITE
    name = _text(at)
    if number <= 0 or not name or name == "end":
        raise DataError(f"There is no magic site {number}.")
    path, level = _read("Bxh", at + 42)
    has = defaultdict(list)
    for k, v in _pairs(at + 48):
        has[k].append(v)
    return Site(number, name, PATHS[path] if path < 10 else "", level,
                {p: sum(has[i + 1]) for i, p in enumerate(PATHS[:9]) if has[i + 1]}, sum(has[659]),
                tuple(has[11]), tuple(has[12]), tuple(has[29]), tuple(has[30]),
                sum(has[277]) if has[276] else 0, sum(has[14] + has[384]))        # 384 is a mine's


@dataclass(frozen=True)
class Nation:
    number: int
    name: str
    title: str
    era: int
    troops: tuple[int, ...]             # in any fort
    commanders: tuple[int, ...]
    open_troops: tuple[int, ...]        # without a fort
    open_commanders: tuple[int, ...]
    coast_troops: tuple[int, ...]
    coast_commanders: tuple[int, ...]
    home_troops: tuple[int, ...]        # only in the capital
    home_commanders: tuple[int, ...]
    sites: tuple[int, ...]
    values: tuple = field(repr=False, default=())

    @property
    def surcharge(self) -> int:
        """How much more mercenaries ask of it than of others, in percent."""
        return sum(v for k, v in self.values if k == 271)

    @property
    def fort_arms(self) -> int:
        """By how many hundredths its forts raise the resources of their own land: Ulm's."""
        return sum(v for k, v in self.values if k == 136)

    @property
    def cave_arms(self) -> int:
        """And how much more on top of that in a cave."""
        return sum(v for k, v in self.values if k == 312)

    @property
    def temple_holy(self) -> int:
        """How many holy points each of its temples adds: one in Ind and Piconye."""
        return sum(v for k, v in self.values if k == 427)

    @property
    def lives_on_sacrifice(self) -> bool:
        """Early and late Mictlan: their faith spreads by blood sacrifice. Others with the gift (704) can do without."""
        return any(k == 703 for k, _ in self.values)


@lru_cache(None)
def nation(number: int) -> Nation:
    at = _start(NATION, (5, "Arcoscephale"), (60, "Ulm"), (80, "Jotunheim")) + number * NATION
    name = _text(at)
    if not 4 < number < 250 or not name or name == "end":
        raise DataError(f"There is no nation {number}.")
    lists = {0: [], -2: [], -3: [], -4: [], -5: [], -6: []}
    now = 0
    for v in _read("42i", at + 2576):
        if v == 0:
            break
        if v > 0:
            lists[now].append(v)
        elif v in lists:
            now = v
    keys, values = _read("200i", at + 176), _read("200q", at + 976)
    places = tuple(v for k, v in zip(keys, values) if k in (52, 100))
    home = [site(v) for v in places]
    return Nation(number, name, _text(at + 36, 38), _read("h", at + 172)[0], *(tuple(lists[k]) for k in (0, -2, -3, -4, -5, -6)),
                  tuple(k for h in home for k in h.home_troops + h.troops),
                  tuple(k for h in home for k in h.home_commanders + h.commanders), places,
                  tuple((k, v) for k, v in zip(keys, values) if k))
