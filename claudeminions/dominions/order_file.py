"""Read and write a player's order file (.2h) for games hosted on this computer.

The format is undocumented. This was worked out from our own games, and every piece was
confirmed by hosting a changed file and reading what the game then did. The file is a header,
the player's provinces, their units, then their commanders, each list closed by -1.

The last two bytes are a corruption check: a running sum over a fixed table. Turn files have
the same one. It has no key and nothing to do with the game's licence: the number in the header
that says which copy of the game wrote the file is left exactly as we found it.
"""
from __future__ import annotations

import re
import struct
from contextlib import contextmanager
from copy import copy
from dataclasses import astuple, dataclass, replace
from functools import lru_cache
from pathlib import Path

from ..ai_wars.save_file import MAGIC, MASK, VERSION  # noqa: F403 - the order names
from . import fort_types, game_tables  # noqa: F403 - the order names
from .constants import FOREST
from .order_codes import *  # noqa: F403 - the order names
from .special_orders import Actions  # noqa: F403 - the order names

UNIT = 173                      # bytes per unit, its number included
AFTER_NAME = 205                # bytes of a commander after the name
ORDER, TARGET = 164, 116        # from the end of a commander's name
SQUADS = 4                      # five squad numbers, -1 for none
DOMINION = 153                  # likewise from the end of the name: what a god was made with, 0 for anybody else
SQUAD, KIND, OWNER = 28, 32, 64 # in a unit
RIDER = 81                      # in a unit: whose horse or crew it is. The two highest numbers stand for nobody
QUEUE = 28                      # from the end of a province's names: how many units are queued there
UNREST, DEFENCE = 24, 44        # likewise
WALLS = 72                      # likewise: what a siege has left of the fort's walls, 0 once they are breached
BUILDING = 22                   # from the end of the queue: which fort is going up
MARK = b"\x4f\x4f" + b"\xff" * 18
NAMES = rb"(?:[^\x40-\x5f]{0,60}\x4f){2}"    # masked: a zero byte is a capital O, 0x40 to 0x5f are not letters
GOD, PRETENDER, GEMS_AFTER_NAME = 10, 630, 3193             # in the nation's page
GOAL = 48                       # from the school levels: what is being studied
GROUND = 24                     # from the end of a province's queue: its ground, as the bits of a map file. What the map file said follows 8 later
COMMANDERS_QUEUED = 10          # in one province; with an eleventh the game stops when it is hosted
QUEUED = 5                      # places in the research queue, the last one always empty
END = b"\xff\xff\xff\xff"
LIST_ENDS = re.compile(rb"(?s)\xff\xff\xff\xff...[\x00-\x7f]")     # the end of a list, and a number that is not below zero, as a commander's is

SCHOOLS = ("Conjuration", "Alteration", "Evocation", "Construction", "Enchantment", "Thaumaturgy", "Blood")
GEMS = ("fire", "air", "water", "earth", "astral", "death", "nature", "glamour", "blood")
SCALES = ("turmoil", "sloth", "cold", "death", "misfortune", "drain")       # below zero is the opposite


class OrderError(ValueError):
    """The file is not one we can safely change."""


def _table() -> list[int]:
    r = [1]
    for _ in range(30):
        r.append(16807 * r[-1] % 0x7FFFFFFF)
    r += r[:3]
    for i in range(34, 344 + 256):
        r.append((r[i - 31] + r[i - 3]) & 0xFFFFFFFF)
    return [v >> 1 & 0xFFFF for v in r[344:]]


TABLE = _table()


def checksum(data: bytes) -> int:
    return _checksum(bytes(data))


@lru_cache(maxsize=16)                      # whoever writes a file has the sum that its reader asks for next
def _checksum(data: bytes) -> int:
    total = 0
    for x in data:
        total = total + TABLE[(total + x) & 255] & 0xFFFF
    return total


@dataclass
class Unit:
    number: int
    kind: int
    health: int
    province: int
    squad: int                  # -1 while in the garrison
    owner: int
    at: int
    rider: int = 0              # for a horse, or the crew of a mammoth: the number of the unit in the saddle


@dataclass
class Commander:
    number: int
    name: str
    unit: Unit
    order: int
    target: int
    at: int                     # where the fields after the name start
    start: int = 0              # where the whole record starts


@lru_cache(maxsize=16)
def _opened(data: bytes) -> bytes:
    if data[:6] != MAGIC or struct.unpack_from("<I", data, 10)[0] != VERSION:
        raise OrderError(f"Not a player's file of save version {VERSION}.")
    if checksum(data[:-2]) != struct.unpack("<H", data[-2:])[0]:
        raise OrderError("The file is damaged.")
    return data[:-2]


def readable(name: bytes) -> str:
    """Text from the game's files. Most names have one byte per letter, but some, such as Skjöld, are UTF-8."""
    try:
        return name.decode("utf-8")
    except UnicodeDecodeError:
        return name.decode("latin-1")


def _is_unit(b: bytes, at: int) -> bool:
    kind, _, province = struct.unpack_from("<3h", b, at + KIND)
    return 0 < struct.unpack_from("<I", b, at)[0] < 600000 and 0 < kind < 20000 and -3000 < province < 3000


PLAIN = bytes(c ^ MASK for c in range(256))


def _commanders_from(b: bytes, at: int):
    """The commander list that starts here as [(number, name, spot after the name, spot of the number)], or None."""
    out = []
    while b[at:at + 4] != END:
        stop = b.find(MASK, at + 4, at + 80)
        name = b[at + 4:stop].translate(PLAIN)
        if stop < at + 6 or min(name) < 32 or stop + 1 + AFTER_NAME > len(b):
            return None
        out.append((struct.unpack_from("<i", b, at)[0], readable(name), stop + 1, at))
        if out[-1][0] < 0:
            return None
        at = stop + 1 + AFTER_NAME
    return out or None


def armies(b: bytes, only_map: bool = False) -> list[tuple[list[Unit], list[Commander]]]:
    """The lists of units and commanders in a turn or order file.

    The first is the map. In a turn file, each battle fought last turn follows with its own
    list: everyone who took part, as they were when it started. The caller gets a copy to change as it likes.
    """
    out = []
    for units, coms in _rolls(b, only_map):
        fresh = [copy(u) for u in units]
        again = {u.number: u for u in fresh}
        out.append((fresh, [replace(c, unit=again[c.unit.number]) for c in coms]))
    return out


@lru_cache(maxsize=16)
def _rolls(b: bytes, only_map: bool) -> list[tuple[list[Unit], list[Commander]]]:
    """The slow part of `armies`, done once for each file."""
    at, found = 0, []
    while m := LIST_ENDS.search(b, at):
        at = m.start()
        last = at - UNIT
        if last > 0 and _is_unit(b, last) and (coms := _commanders_from(b, at + 4)):
            units, p = [], last
            while p > 0 and _is_unit(b, p):
                units.append(Unit(*struct.unpack_from("<I", b, p), *struct.unpack_from("<3h", b, p + KIND),
                                  *struct.unpack_from("<i", b, p + SQUAD), *struct.unpack_from("<h", b, p + OWNER), p))
                p -= UNIT
            by = {u.number: u for u in units}
            for u in units:
                whose = struct.unpack_from("<I", b, u.at + RIDER)[0]
                u.rider = whose if whose in by and whose != u.number else 0
            heads = [struct.unpack_from("<I", b, spot)[0] for _, _, spot, _ in coms]
            # someone who just died is still listed, without a unit; if that is everybody, it only looks like a list
            if any(heads) and all(h in by for h in heads if h):
                found.append((units[::-1], [
                    Commander(n, name, by[h], b[spot + ORDER], struct.unpack_from("<h", b, spot + TARGET)[0], spot, start)
                    for (n, name, spot, start), h in zip(coms, heads) if h]))
                if only_map:
                    break
                at = coms[-1][2] + AFTER_NAME
                continue
        at += 1
    if not found:
        raise OrderError("The units and commanders could not be found, so nothing was changed.")
    return found


def _is_province(b: bytes, at: int) -> bool:
    """A record opens with its number and then two names, mostly the same one. Walls have none."""
    return bool(re.compile(rb"(?s)..\0\0" + NAMES).match(b, at))


@lru_cache(maxsize=16)
def _provinces(b: bytes) -> dict[int, bytes]:
    """Province number -> its record, number included. They are stored in order and end in the same two bytes."""
    # the map file names just before the first one look much like it, so take the last that fits
    second = re.search(rb"\x1a\x02\x02\0\0\0" + NAMES, b)
    fits = [m for m in re.finditer(rb"(?=\x01\0\0\0" + NAMES.replace(b"{0,", b"{2,") + rb")", b[:second.start()])] if second else []
    m = fits[-1] if fits else None
    if not m:
        raise OrderError("The provinces could not be found.")
    out, start, number = {}, m.start(), 1
    while True:
        stop = b.find(b"\x1a\x02" + struct.pack("<I", number + 1), start)
        while stop >= 0 and not _is_province(b, stop + 2):
            stop = b.find(b"\x1a\x02" + struct.pack("<I", number + 1), stop + 1)
        last = b.find(b"\x1a\x02" + END, start)
        if stop < 0 or 0 <= last < stop:
            if last < 0:
                raise OrderError("The province list has no end.")
            out[number] = b[start:last + 2]
            return out
        out[number] = b[start:stop + 2]
        start, number = stop + 2, number + 1


def _names_end(record: bytes) -> int:
    return record.index(MASK, record.index(MASK, 4) + 1) + 1


def _holder(record: bytes) -> int:
    return struct.unpack_from("<h", record, _names_end(record) + QUEUE + 6)[0]


@dataclass(frozen=True)
class Given:
    """What the first in a queue has got in earlier months, when there was not enough for all he needs."""
    arms: int = 0                           # resources
    points: int = 0                         # places for a commander, recruitment points for a soldier
    holy: int = 0


@dataclass
class Province:
    number: int
    name: str
    commanders: list[tuple[int, int]]       # what is queued there: (monster type, gold)
    troops: list[tuple[int, int]]
    begun: tuple[Given, Given] = (Given(), Given())      # the first commander and the first soldier


def _queue_spot(record: bytes) -> tuple[int, int]:
    """Where the queue's counts and its entries are in a province record."""
    counts = _names_end(record) + QUEUE - 2
    at = counts + 30
    while struct.unpack_from("<h", record, at)[0] != -1:
        at += 4
    return counts, at + 2


def _read_province(record: bytes) -> Province:
    counts, at = _queue_spot(record)
    heads, bodies = struct.unpack_from("<2H", record, counts)
    n = heads + bodies
    kinds, costs = struct.unpack_from(f"<{n}h", record, at), struct.unpack_from(f"<{n}h", record, at + 2 * n)
    both = list(zip(kinds, costs))
    name = readable(bytes(c ^ MASK for c in record[4:record.index(MASK, 4)]))
    given = struct.unpack_from("<6H", record, at + 4 * n)                # commander and soldier by turns
    return Province(struct.unpack_from("<I", record)[0], name, both[:heads], both[heads:], (Given(*given[::2]), Given(*given[1::2])))


@lru_cache(maxsize=16)
def from_turn(data: bytes) -> bytes:
    """A blank order file made from a player's own turn file (.trn): what the game writes when you open a turn."""
    b = _opened(data)
    nation = b[26:30]
    me, = struct.unpack("<I", nation)
    names = b.find(b"\x02\x31\0\0", 38)
    head = bytearray(b[:names + 4])
    head[18:22] = bytes(4)                      # a turn file says 1 here
    head[30:34] = struct.pack("<I", 1)
    land = [r for r in _provinces(b).values() if _holder(r) == me]
    start = b.find(b"\x86\x22" + nation + b"\x02\x31") + 2
    stop = b.find(b"\x86\x22", start) + 2
    more = b.find(END + nation + b"\xf4\0", stop) + 8
    over = b.find(b"\x02\x01" + b"\xff" * 6, more) + 8
    if min(start - 2, stop - 2, more - 8, over - 8) < 0:
        raise OrderError("The nation's own page could not be found.")
    units, coms = _rolls(b, True)[0]
    units = [u for u in units if u.owner == me]
    mine = {u.number for u in units}
    coms = [c for c in coms if c.unit.number in mine]
    out = bytes(head) + b"".join(land) + END + b[start:stop] + b[more:over]
    out += b"".join(b[u.at:u.at + UNIT] for u in units) + END
    out += b"".join(b[c.start:c.at + AFTER_NAME] for c in coms)
    out += END * 2 + b"\0\x02\x31\0\0"
    return out + struct.pack("<H", checksum(out))


def facts(record: bytes) -> dict:
    """Everything decoded in one province record. Not all of it is shown to a player: see player_knowledge.py."""
    n = _names_end(record)
    counts, at = _queue_spot(record)
    after = at + 4 * sum(struct.unpack_from("<2H", record, counts))
    mark = record.find(MARK, after)
    holder, fort_holder, faith = struct.unpack_from("<3h", record, n + 34)
    return {
        "unrest": struct.unpack_from("<H", record, n + UNREST)[0],
        "resources": struct.unpack_from("<H", record, n + 32)[0],
        "holder": holder, "fort_holder": fort_holder,
        "lab": bool(record[n + 41]), "temple": bool(record[n + 42]), "fort": record[n + 43], "defence": record[n + DEFENCE],
        "faith": faith, "strength": record[n + 53], "people": record[n + 51],
        "scales": dict(zip(SCALES, struct.unpack_from("<6b", record, n + 45))),
        "population": 10 * struct.unpack_from("<H", record, after + 12)[0],
        "ground": struct.unpack_from("<I", record, after + GROUND)[0],
        "building": record[after + BUILDING], "months": record[mark + 26] if mark >= 0 else 0,
    }


class OrderFile(Actions):
    def __init__(self, data: bytes):
        self.ground: dict[int, int] = {}                # the kind of ground of each province. View fills this in from the map
        self.body = bytearray(_opened(data))
        self.turn, = struct.unpack_from("<I", data, 14)
        self.nation, = struct.unpack_from("<I", data, 26)
        self._read()
        self._sent = self._count_messages()

    def _read(self) -> None:
        try:
            self._parse()
        except (struct.error, IndexError) as exc:
            raise OrderError(f"The file is not laid out as expected: {exc}.") from None

    def _count_messages(self) -> int:
        """How many messages are in the file already: none in one made from a turn, some in one saved earlier."""
        at = max((c.at + AFTER_NAME for c in self.commanders), default=0) + 4
        count = 0
        while at > 4 and at + 11 < len(self.body) and self.body[at:at + 4] != END:
            at, key = at + 11, 0x78
            while at < len(self.body) and (letter := self.body[at] ^ key):
                key, at = key + letter & 255, at + 1
            count, at = count + 1, at + 1
        return count

    def _parse(self) -> None:
        known = {c.number: c for c in getattr(self, "commanders", ())}
        units, found = armies(bytes(self.body), True)[0]
        for c in found:                         # a longer hiring list moves everybody in the file: whoever holds a commander must find them there
            vars(known.setdefault(c.number, c)).update(vars(c))
        self.commanders = [known[c.number] for c in found]
        self.units = {u.number: u for u in units}
        self._squads: dict[int, list[tuple[int, Unit]]] | None = None        # who is in which squad, see `army`
        self._land: dict[int, tuple[int, int]] = {}
        self.provinces: dict[int, Province] = {}
        b, at = bytes(self.body), self.body.index(b"\x02\x31\0\0", 38) + 4
        while b[at:at + 4] != END:
            number, stop = struct.unpack_from("<I", b, at)[0], at
            while True:                         # the next record is a later province, or the list ends
                stop = b.index(b"\x1a\x02", stop) + 2
                after = b[stop:stop + 4]
                if after == END or _is_province(b, stop) and number < struct.unpack("<I", after)[0]:
                    break
            self._land[number] = at, stop
            self.provinces[number] = _read_province(b[at:stop])
            at = stop
        self._page = at + 4                     # the nation's own page follows its provinces

    @classmethod
    def read(cls, path: str | Path) -> "OrderFile":
        return cls(Path(path).read_bytes())

    @classmethod
    def from_turn(cls, path: str | Path) -> "OrderFile":
        return cls(from_turn(Path(path).read_bytes()))

    def order(self, who: Commander, what: int, target: int = 0) -> None:
        """Give *who* an order. The game drops moves that are not legal when it hosts."""
        self.body[who.at + ORDER] = who.order = what
        struct.pack_into("<h", self.body, who.at + TARGET, target)
        who.target = target

    @property
    def leaders_land(self) -> int:
        """The land of our first commander who stands in one: on the first turn, the capital. The dead and a god who still sleeps are
        in no land, and such a god can be listed first. 0 if nobody stands anywhere."""
        return next((c.unit.province for c in self.commanders if c.unit.province > 0), 0)

    def army(self, who: Commander) -> list[Unit]:
        if not who.at:                      # not hired yet, see `assign_leaders.to_come`
            return []
        squads = {s for s in struct.unpack_from("<5i", self.body, who.at + SQUADS) if s >= 0}
        if self._squads is None:
            self._squads = {}
            for place, u in enumerate(self.units.values()):
                self._squads.setdefault(u.squad, []).append((place, u))
        return [u for _, u in sorted((x for s in squads for x in self._squads.get(s, ())), key=lambda x: x[0])]

    def new_squad(self) -> int:
        """A squad number nobody has or ever had. Companies change their employer and take theirs along, and the game stops
        when two commanders share one, so every nation has numbers of its own for every month."""
        first = 1_000_000 * (self.nation + 1) + 1000 * self.turn
        taken = {u.squad for u in self.units.values()} | {n for c in self.commanders for n in struct.unpack_from("<5i", self.body, c.at + SQUADS)}
        return next(n for n in range(first, first + 1000) if n not in taken)

    def assign(self, who: Commander, troops: list[Unit]) -> None:
        """Put garrison troops standing in the same province under *who*, as one more squad or in the first one."""
        if any(u.province != who.unit.province or u.squad != -1 for u in troops):
            raise OrderError("Only garrison troops in the commander's own province can join.")
        squads = struct.unpack_from("<5i", self.body, who.at + SQUADS)
        squad = squads[0] if squads[0] >= 0 else self.new_squad()
        struct.pack_into("<i", self.body, who.at + SQUADS, squad)
        self._squads = None
        for u in troops:
            u.squad = squad
            struct.pack_into("<i", self.body, u.at + SQUAD, squad)

    @property
    def gold(self) -> int:
        return struct.unpack_from("<i", self.body, self._page + 6)[0]

    def hire(self, province: int, commanders: list[int] = (), troops: list[int] = ()) -> None:
        """Queue these monster types in a province and pay for them, as the game's window does.

        When it hosts, the game drops anything that cannot be recruited there. What the province has
        no resources for stays in the queue, already paid.
        """
        try:
            new = [(k, game_tables.gold(k, True)) for k in commanders], [(k, game_tables.gold(k)) for k in troops]
        except game_tables.DataError as exc:
            raise OrderError(str(exc)) from None
        bill = sum(c for part in new for _, c in part)
        old = self.provinces[province]
        if commanders and len(old.commanders) + len(commanders) > COMMANDERS_QUEUED:
            raise OrderError(f"A province can queue {COMMANDERS_QUEUED} commanders at most, and {old.name} has {len(old.commanders)}.")
        self._pay(bill)
        self._queue(province, old.commanders + new[0], old.troops + new[1])

    def _queue(self, province: int, heads: list[tuple[int, int]], bodies: list[tuple[int, int]]) -> None:
        start, stop = self._land[province]
        record = bytes(self.body[start:stop])
        old = self.provinces[province]
        counts, at = _queue_spot(record)
        both = heads + bodies
        entries = struct.pack(f"<{2 * len(both)}h", *(k for k, _ in both), *(c for _, c in both))
        after = at + 4 * (len(old.commanders) + len(old.troops))
        given = [0] * 6                     # goes with whom it was given to, and is lost when somebody else stands first
        for i, (before, now) in enumerate(((old.commanders, heads), (old.troops, bodies))):
            if before and now and before[0][0] == now[0][0]:
                given[i::2] = astuple(old.begun[i])
        new = (record[:counts] + struct.pack("<2H", len(heads), len(bodies))
               + record[counts + 4:at] + entries + struct.pack("<6H", *given) + record[after + 12:])
        self.body[start:stop] = new
        self.provinces[province] = _read_province(new)
        self._shift(start, len(new) - len(record))

    def _shift(self, start: int, by: int) -> None:
        """The record that begins at *start* has become longer *by* so much: everything behind it has moved along."""
        self._land = {n: (a + by * (a > start), b + by * (b > start)) for n, (a, b) in self._land.items()}
        self._page += by * (self._page > start)
        for u in self.units.values():
            u.at += by * (u.at > start)
        for c in self.commanders:
            c.at, c.start = c.at + by * (c.at > start), c.start + by * (c.start > start)

    def line_up(self, province: int, troops: list[int]) -> None:
        """The same soldiers in the queue of a province, in this order: the game equips them one after another."""
        old = self.provinces[province]
        left, new = list(old.troops), []
        for k in troops:
            entry = next((e for e in left if e[0] == k), None)
            if not entry:
                raise OrderError(f"There is no {game_tables.kind(k).name} in the queue of {old.name}.")
            left.remove(entry)
            new.append(entry)
        if new != old.troops:
            self._queue(province, old.commanders, new + left)

    def unhire(self, province: int, commanders: list[int] = (), troops: list[int] = ()) -> int:
        """Take these monster types out of a province's queue again, and get back what was paid."""
        old = self.provinces[province]
        left, back = (list(old.commanders), list(old.troops)), 0
        for part, kinds in zip(left, (commanders, troops)):
            for k in kinds:
                entry = next((e for e in reversed(part) if e[0] == k), None)
                if not entry:
                    raise OrderError(f"There is no {game_tables.kind(k).name} in the queue of {old.name}.")
                part.remove(entry)
                back += entry[1]
        self._pay(-back)
        self._queue(province, *left)
        return back

    @contextmanager
    def only(self, gold: int):
        """While this is open, no more than *gold* can be spent. The rest of the treasury comes back afterwards."""
        hidden = max(0, self.gold - max(0, gold))
        self._pay(hidden)
        try:
            yield
        finally:
            self._pay(-hidden)

    def _pay(self, bill: int) -> None:
        if bill > self.gold:
            raise OrderError(f"That costs {bill} gold and there is {self.gold}.")
        struct.pack_into("<i", self.body, self._page + 6, self.gold - bill)

    def facts(self, province: int) -> dict:
        if province not in self._land:
            raise OrderError(f"Province {province} is not yours.")
        start, stop = self._land[province]
        return facts(bytes(self.body[start:stop]))

    def walls(self, province: int) -> int:
        """What is left of the walls of the fort there, 0 once it is breached and can be stormed. The file is exact also for a rival's fort that we
        besiege, but the game shows a besieger only whether it is breached: more than that is not ours to know."""
        if province not in self._land:
            raise OrderError(f"Province {province} is not yours.")
        start, stop = self._land[province]
        record = bytes(self.body[start:stop])
        return max(0, struct.unpack_from("<h", record, _names_end(record) + WALLS)[0])

    def besieges(self, province: int) -> bool:
        """Whether the land is ours and the fort on it a rival's."""
        here = self.facts(province) if province in self._land else None
        return bool(here and here["fort"] and here["fort_holder"] != self.nation)

    def defend(self, province: int, level: int) -> int:
        """Raise province defence to *level* and pay for it. Each level costs its own number, the first is free."""
        now = self.facts(province)
        most = min(100, now["population"] // 10)
        if not now["defence"] <= level <= most:
            raise OrderError(f"Defence there is {now['defence']}. It cannot be lowered, and {most} is the most it can hold.")
        bill = sum(range(max(2, now["defence"] + 1), level + 1))
        self._pay(bill)
        start, stop = self._land[province]
        self.body[start + _names_end(bytes(self.body[start:stop])) + DEFENCE] = level
        return bill

    def bill(self, province: int, what: int) -> int:
        """What a LAB, a TEMPLE or the next step of a FORT costs there. Nothing for a fort that is begun and paid for."""
        if what != FORT:
            return fort_types.house(self.nation, "lab" if what == LAB else "temple", bool(self.ground.get(province, 0) & FOREST))
        now = self.facts(province)
        return 0 if now["building"] else fort_types.price(self.nation, now["fort"])

    def build(self, who: Commander, what: int) -> int:
        """Have *who* build a LAB, a TEMPLE or a FORT where they stand. Returns the price paid.

        A fort takes months, and the builder has to stay: the order carries over by itself. Where a fort
        already stands it is raised one step, if that kind can be.
        """
        here = who.unit.province
        now = self.facts(here)
        if now["fort_holder"] != self.nation:
            raise OrderError("Nothing can be built while someone else holds the fort there.")
        if what in (LAB, TEMPLE):
            if reason := self.why_not(who, what):
                raise OrderError(f"{who.name} {reason}.")
            if now["lab" if what == LAB else "temple"]:
                raise OrderError("There is one already.")
            if any(c.order == what and c.unit.province == here for c in self.commanders):
                raise OrderError("Someone is already building it.")
            self._pay(bill := self.bill(here, what))
            self.order(who, what)
            return bill
        if what != FORT:
            raise OrderError("Only a laboratory, a temple or a fort can be built.")
        if now["building"]:                                 # begun and paid for already
            self.order(who, FORT, now["building"])
            return 0
        grows = fort_types.after(self.nation, now["fort"], who.unit.kind)
        if not grows:
            raise OrderError("That fort cannot be made any bigger.")
        self._pay(bill := self.bill(here, FORT))
        start, stop = self._land[here]
        counts, at = _queue_spot(bytes(self.body[start:stop]))
        after = start + at + 4 * sum(struct.unpack_from("<2H", self.body, start + counts))
        self.body[after + BUILDING] = grows
        self.order(who, FORT, grows)
        return bill

    def preach(self, who: Commander) -> None:
        self.do(who, PREACH)

    def search(self, who: Commander) -> None:
        """Look for magic sites."""
        self.do(who, SEARCH)

    @property
    def god_dominion(self) -> int:
        """The dominion our own god was made with, from his record as a commander. It is there while he is imprisoned, too. A nation without
        a god counts as 5."""
        name, number = self._page + PRETENDER, bytes(self.body[self._page + GOD:self._page + GOD + 2])
        if not any(number):
            return 5
        record = number + b"\0\0" + bytes(self.body[name:self.body.index(MASK, name) + 1])
        at = self.body.find(record, max((u.at for u in self.units.values()), default=name))
        return self.body[at + len(record) + DOMINION] if at >= 0 else 5

    @property
    def gems(self) -> dict[str, int]:
        name = self._page + PRETENDER
        return dict(zip(GEMS, struct.unpack_from("<9i", self.body, self.body.index(MASK, name) + GEMS_AFTER_NAME)))

    def _magic(self) -> int:
        """Where the school levels start: they follow the list of known spells, after the nation's page."""
        page = self.body.index(b"\x86\x22", self._page) + 2
        return self.body.index(b"\xff\xff", page) + 2

    @property
    def research(self) -> dict[str, int]:
        """The level reached in each school of magic."""
        return dict(zip(SCHOOLS, struct.unpack_from("<7H", self.body, self._magic())))

    @property
    def studying(self) -> str:
        return next(iter(self.study_plan), "")

    @property
    def study_plan(self) -> list[str]:
        """The research queue: which school comes next once the first has gone up a level."""
        out = []
        for school in struct.unpack_from(f"<{QUEUED}h", self.body, self._magic() + GOAL):
            if not 0 <= school < len(SCHOOLS):
                break
            out.append(SCHOOLS[school])
        return out

    def study(self, *schools: str) -> None:
        """Choose the school this month's research goes to, and up to four more to take up after it."""
        if not 0 < len(schools) <= QUEUED - 1:
            raise OrderError(f"Name between one and {QUEUED - 1} schools.")
        for school in schools:
            if school not in SCHOOLS:
                raise OrderError(f"There is no school called {school}. They are {', '.join(SCHOOLS)}.")
            if self.research[school] >= 9:
                raise OrderError(f"{school} is finished.")
        plan = [SCHOOLS.index(s) for s in schools]
        struct.pack_into(f"<{QUEUED}h", self.body, self._magic() + GOAL, *plan, *[-1] * (QUEUED - len(plan)))

    def data(self) -> bytes:
        return bytes(self.body) + struct.pack("<H", checksum(self.body))

    def write(self, path: str | Path) -> None:
        Path(path).write_bytes(self.data())
