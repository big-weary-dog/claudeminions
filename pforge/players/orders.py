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
from dataclasses import dataclass
from pathlib import Path

from ..arena.save import MAGIC, MASK, VERSION

UNIT = 173                      # bytes per unit, its number included
AFTER_NAME = 205                # bytes of a commander after the name
ORDER, TARGET = 164, 116        # from the end of a commander's name
SQUADS = 4                      # five squad numbers, -1 for none
SQUAD, KIND, OWNER = 28, 32, 64 # in a unit
QUEUE = 28                      # from the end of a province's names: how many units are queued there
END = b"\xff\xff\xff\xff"

# What Middle Age Ulm pays, as written by the game itself when a queue repeats. The game takes the
# price in an order file at its word, so a player must use these and pay them. See docs/PLAYERS.md.
COMMANDER_GOLD = {114: 95, 115: 95, 116: 95, 117: 95, 325: 185, 1591: 80, 1973: 145, 1974: 65}
TROOP_GOLD = {66: 20, 67: 10, 68: 10, 69: 60, **{k: 10 for k in range(71, 81)}, 417: 10}

DEFEND, MOVE, HIDE, PATROL, RESEARCH, PROPHET = 0, 1, 2, 3, 4, 10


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


@dataclass
class Commander:
    number: int
    name: str
    unit: Unit
    order: int
    target: int
    at: int                     # where the fields after the name start


def _opened(data: bytes) -> bytes:
    if data[:6] != MAGIC or struct.unpack_from("<I", data, 10)[0] != VERSION:
        raise OrderError(f"Not a player's file of save version {VERSION}.")
    if checksum(data[:-2]) != struct.unpack("<H", data[-2:])[0]:
        raise OrderError("The file is damaged.")
    return data[:-2]


def _is_unit(b: bytes, at: int) -> bool:
    kind, _, province = struct.unpack_from("<3h", b, at + KIND)
    return 0 < struct.unpack_from("<I", b, at)[0] < 600000 and 0 < kind < 20000 and -3000 < province < 3000


def _commanders_from(b: bytes, at: int):
    """The commander list that starts here as [(number, name, spot after the name)], or None."""
    out = []
    while b[at:at + 4] != END:
        stop = b.find(MASK, at + 4, at + 80)
        name = bytes(c ^ MASK for c in b[at + 4:stop])
        if stop < at + 6 or not all(32 <= c for c in name) or stop + 1 + AFTER_NAME > len(b):
            return None
        out.append((struct.unpack_from("<i", b, at)[0], name.decode("latin-1"), stop + 1))
        if out[-1][0] < 0:
            return None
        at = stop + 1 + AFTER_NAME
    return out or None


def armies(b: bytes) -> list[tuple[list[Unit], list[Commander]]]:
    """The lists of units and commanders in a turn or order file.

    The first is the map. In a turn file, each battle fought last turn follows with its own
    list: everyone who took part, as they were when it started.
    """
    at, found = 0, []
    while (at := b.find(END, at)) >= 0:
        last = at - UNIT
        if last > 0 and _is_unit(b, last) and (coms := _commanders_from(b, at + 4)):
            units, p = [], last
            while p > 0 and _is_unit(b, p):
                units.append(Unit(*struct.unpack_from("<I", b, p), *struct.unpack_from("<3h", b, p + KIND),
                                  *struct.unpack_from("<i", b, p + SQUAD), *struct.unpack_from("<h", b, p + OWNER), p))
                p -= UNIT
            by = {u.number: u for u in units}
            heads = [struct.unpack_from("<I", b, spot)[0] for _, _, spot in coms]
            if all(h in by for h in heads if h):            # someone who just died is still listed, without a unit
                found.append((units[::-1], [
                    Commander(n, name, by[h], b[spot + ORDER], struct.unpack_from("<h", b, spot + TARGET)[0], spot)
                    for (n, name, spot), h in zip(coms, heads) if h]))
                at = coms[-1][2] + AFTER_NAME
                continue
        at += 1
    if not found:
        raise OrderError("The units and commanders could not be found, so nothing was changed.")
    return found


def _provinces(b: bytes) -> dict[int, bytes]:
    """Province number -> its record, number included. They are stored in order and end in the same two bytes."""
    m = re.search(rb"\x01\0\0\0(?:[^\0\x4f]{2,60}\x4f){2}", b[:6000])
    if not m:
        raise OrderError("The provinces could not be found.")
    out, start, number = {}, m.start(), 1
    while True:
        stop = b.find(b"\x1a\x02" + struct.pack("<I", number + 1), start)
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


@dataclass
class Province:
    number: int
    name: str
    commanders: list[tuple[int, int]]       # what is queued there: (monster type, gold)
    troops: list[tuple[int, int]]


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
    name = bytes(c ^ MASK for c in record[4:record.index(MASK, 4)]).decode("latin-1")
    return Province(struct.unpack_from("<I", record)[0], name, both[:heads], both[heads:])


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
    units, coms = armies(b)[0]
    units = [u for u in units if u.owner == me]
    mine = {u.number for u in units}
    coms = [c for c in coms if c.unit.number in mine]
    out = bytes(head) + b"".join(land) + END + b[start:stop] + b[more:over]
    out += b"".join(b[u.at:u.at + UNIT] for u in units) + END
    out += b"".join(b[c.at - len(c.name.encode("latin-1")) - 5:c.at + AFTER_NAME] for c in coms)
    out += END * 2 + b"\0\x02\x31\0\0"
    return out + struct.pack("<H", checksum(out))


def scene(data: bytes) -> tuple[dict[int, int], list[Unit]]:
    """What a player's turn file shows of the world: who holds each province as far as they know, and every unit seen."""
    b = _opened(data)
    return {n: _holder(r) for n, r in _provinces(b).items()}, armies(b)[0][0]


class OrderFile:
    def __init__(self, data: bytes):
        self.body = bytearray(_opened(data))
        self.turn, = struct.unpack_from("<I", data, 14)
        self.nation, = struct.unpack_from("<I", data, 26)
        self._read()

    def _read(self) -> None:
        try:
            self._parse()
        except (struct.error, IndexError) as exc:
            raise OrderError(f"The file is not laid out as expected: {exc}.") from None

    def _parse(self) -> None:
        units, self.commanders = armies(bytes(self.body))[0]
        self.units = {u.number: u for u in units}
        self._land: dict[int, tuple[int, int]] = {}
        self.provinces: dict[int, Province] = {}
        b, at = bytes(self.body), self.body.index(b"\x02\x31\0\0", 38) + 4
        while b[at:at + 4] != END:
            number, stop = struct.unpack_from("<I", b, at)[0], at
            while True:                         # the next record is a later province, or the list ends
                stop = b.index(b"\x1a\x02", stop) + 2
                after = b[stop:stop + 4]
                if after == END or number < struct.unpack("<I", after)[0] < 3000:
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

    def army(self, who: Commander) -> list[Unit]:
        squads = {s for s in struct.unpack_from("<5i", self.body, who.at + SQUADS) if s >= 0}
        return [u for u in self.units.values() if u.squad in squads]

    def assign(self, who: Commander, troops: list[Unit]) -> None:
        """Put garrison troops standing in the same province under *who*, as one more squad or in the first one."""
        if any(u.province != who.unit.province or u.squad != -1 for u in troops):
            raise OrderError("Only garrison troops in the commander's own province can join.")
        squads = struct.unpack_from("<5i", self.body, who.at + SQUADS)
        taken = [u.squad for u in self.units.values()]
        squad = squads[0] if squads[0] >= 0 else max([1_000_000, *taken]) + 1
        struct.pack_into("<i", self.body, who.at + SQUADS, squad)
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
            new = [(k, COMMANDER_GOLD[k]) for k in commanders], [(k, TROOP_GOLD[k]) for k in troops]
        except KeyError as exc:
            raise OrderError(f"The price of monster {exc} is not known, so it cannot be paid for.") from None
        bill = sum(c for part in new for _, c in part)
        if bill > self.gold:
            raise OrderError(f"That costs {bill} gold and there is {self.gold}.")
        struct.pack_into("<i", self.body, self._page + 6, self.gold - bill)
        start, stop = self._land[province]
        record = bytes(self.body[start:stop])
        old = self.provinces[province]
        counts, at = _queue_spot(record)
        heads, bodies = old.commanders + new[0], old.troops + new[1]
        both = heads + bodies
        entries = struct.pack(f"<{2 * len(both)}h", *(k for k, _ in both), *(c for _, c in both))
        after = at + 4 * (len(old.commanders) + len(old.troops))
        self.body[start:stop] = (record[:counts] + struct.pack("<2H", len(heads), len(bodies))
                                 + record[counts + 4:at] + entries + record[after:])
        self._read()

    def data(self) -> bytes:
        return bytes(self.body) + struct.pack("<H", checksum(self.body))

    def write(self, path: str | Path) -> None:
        Path(path).write_bytes(self.data())
