"""What the game tells a player each month: events, scouting reports, research, messages from others.

These records were written by the game for this one player when it hosted. In particular the scouting
reports already went through the game's own rules about who sees what and how well, so nothing here
depends on our reading of the manual.
"""
from __future__ import annotations

import re
import struct
from dataclasses import dataclass, field
from functools import lru_cache

from . import fort_types
from .order_file import readable

HEAD = struct.Struct("<i8iHhB")         # number, eight values, to whom, from whom, what sort
LETTER, EVENT, PERSONAL, BATTLE, SCOUTING, RESEARCHED, RETREAT, PEACE_OFFER, WAR_DECLARED = 0, 1, 2, 4, 5, 7, 10, 20, 21
EVERYONE = 0xFFFE


@dataclass
class News:
    sort: int
    text: str
    sender: int                 # another player, or -1 for the game itself
    values: tuple[int, ...] = field(repr=False)

    @property
    def province(self) -> int:
        return max(0, self.values[0])


@dataclass
class Sighting:
    """Enemy units in a province, as our scouts there report them. The game rounds and blurs the numbers itself. It takes 25 off for each
    Illusionist among them, below zero as well, and tells the player that nobody is there."""
    province: int
    accuracy: int               # percent
    units: int
    kinds: tuple[int, ...]      # the most common unit types
    text: str

    @property
    def powerful(self) -> bool:
        """Whether somebody there "radiates power", as the report puts it: nearly always a god."""
        return bool(re.search(r"radiate[sd] power|very powerful none the less", self.text))

    @property
    def alone(self) -> bool:
        """Whether a commander stands there without anybody else."""
        return "force appears to consist of only" in self.text

    @property
    def besieging(self) -> bool:
        """Whether they stand before a fort there that somebody else holds."""
        return "army is besieging a" in self.text

    @property
    def fort(self) -> int | None:
        """The kind of fort there: scouts name it, whether its men are at home or besieged. None if they name none, or one that we can't tell."""
        said = re.search(r"There is an? (.+?) located here|army is besieging an? (.+?)\.", self.text)
        return fort_types.NAMES.get(said[1] or said[2]) if said else None


def _unmasked(b: bytes, at: int) -> tuple[str, int] | None:
    key, out = 0x78, bytearray()
    while at < len(b) and len(out) < 6000:
        c = b[at] ^ key
        at += 1
        if not c:
            return readable(bytes(out)), at
        out.append(c)
        key = key + c & 255
    return None


def _list(b: bytes, at: int, me: int) -> list[News] | None:
    out = []
    while at + 4 <= len(b):
        if b[at:at + 4] == b"\xff" * 4:
            return out
        if at + HEAD.size > len(b):
            break
        number, *values, to, sender, sort = HEAD.unpack_from(b, at)
        said = _unmasked(b, at + HEAD.size) if 0 <= number < 5000 and to in (me, EVERYONE) and sender >= -2 else None
        if not said or re.search(r"[\x01-\x09\x0b-\x1f]", said[0]):
            return None
        # the first letters can carry codes for the window
        out.append(News(sort, re.sub(r"^[^A-Za-z0-9#]+", "", said[0]).strip(), max(-1, sender), tuple(values)))
        at = said[1]
    return None


def read_news(turn_file: bytes) -> list[News]:
    """Everything the game tells this player, from the bytes of a turn file."""
    return list(find_news(turn_file)[0])


@lru_cache(maxsize=16)
def find_news(turn_file: bytes) -> tuple[list[News], int]:
    """The news and where it starts, 0 if there is none."""
    me, = struct.unpack_from("<I", turn_file, 26)
    best: list[News] = []
    where = 0
    for m in re.finditer(rb"(?s)(?=.{36}(?:" + re.escape(struct.pack("<H", me)) + rb"|\xfe\xff)(?:\xff\xff|.\0))", turn_file):
        number, = struct.unpack_from("<i", turn_file, m.start())
        if 0 <= number < 5000 and (found := _list(turn_file, m.start(), me)) and len(found) > len(best):
            best, where = found, m.start()
    return best, where


def sightings(news: list[News]) -> dict[int, Sighting]:
    out = {}
    for n in news:
        if n.sort == SCOUTING:
            where, sure, units, first, _, _, _, second = n.values
            out[where] = Sighting(where, sure, max(units, 0), tuple(k for k in (first, second) if k > 0 and units > 0), n.text)
    return out
