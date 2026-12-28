"""Province ownership, read from the save of a game the arena itself is hosting.

The format is undocumented. What is here was found by lining up saves of our own games
with numbers the game prints openly, and only plain numbers are read. Text in the file is
masked; we leave it alone and take names from our own map.

Three guards keep it honest and narrow:
- it opens only the host's file, and only games the arena made or one you name yourself,
  so nothing is opened by accident. Name only games that are yours alone: the host's
  file knows what every player is hiding;
- it refuses any save version it was not checked against;
- every province record carries its neighbour list, and all of them must turn up in order
  and match our map, or nothing is returned.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass
from pathlib import Path

VERSION = 641                                   # the stamp in saves written by game version 6.40
MAGIC = b"\x01\x02\x04DOM"
ARENA_GAME = "claudearena"                      # what the arena calls every game it makes; a save header carries it
NAME_AT = 38
MASK = 0x4F                                     # the header stores the name with every byte flipped by this
LINKS = 20                                      # neighbour list, relative to the terrain field
POPULATION = -12                                # the same, in tens of people
OWNED = b"\x63\x01"                            # sits OWNER bytes after the owner in every record. One magic site has the same number: see SITE
SEARCHED = struct.Struct("<hBB")                # after OWNED, probably who searched for magic sites: a nation, the path (0 to 9), how deep (1 to 9)
END = b"\xff\xff"                               # closes that list; in a land nobody has searched it follows at once
SITE = (0, 1)                                   # what a magic site has where a province has its owner; no owner looked like it in 14,076 records
OWNER = 20                                      # three nation numbers follow each other there: owner first
LONGEST = 12000                                 # most bytes between records; about 350 is normal, 6,300 seen with many magic sites


class SaveError(ValueError):
    """The save is not one this reader can vouch for."""


@dataclass
class SavedLand:
    turn: int
    owners: dict[int, int]                      # province -> nation, 0 for nobody
    population: dict[int, int]


def game_name(name: str) -> bytes:
    """A game's name as a save header stores it, so a name you know can be compared with it."""
    return bytes(c ^ MASK for c in name.encode("latin-1") + b"\0")


def turn_of(path: str | Path) -> int:
    """The turn a save stands at. Needs nothing but the header."""
    with open(path, "rb") as f:
        head = f.read(18)
    if head[:6] != MAGIC or len(head) < 18:
        raise SaveError("This is not a Dominions save.")
    return struct.unpack_from("<I", head, 14)[0]


def read_save(path: str | Path, neighbours: dict[int, list[int]], nations: set[int],
              game: str | None = None) -> SavedLand:
    """*neighbours* is the map's own border list, in the game's order: by number, then gate partners.
    It is how records are recognised.
    *game* names one of your own single-player games; without it only arena games open.
    *nations* are the nation ids in the game: an owner who is not playing means a misread."""
    path = Path(path)
    if path.name != "ftherlnd":
        raise SaveError("Only the host's own save can be read, not a player's turn file.")
    data = path.read_bytes()
    if data[:6] != MAGIC:
        raise SaveError("This is not a Dominions save.")
    wanted = game_name(game or ARENA_GAME)
    if data[NAME_AT:NAME_AT + len(wanted)] != wanted:
        raise SaveError(f"This is not the game called {game}, so it stays closed." if game else
                        "This game was not made by the arena, so it stays closed.")
    version, turn = struct.unpack_from("<II", data, 10)
    if version != VERSION:
        raise SaveError(f"Save version {version} has not been checked; this reader knows only {VERSION}.")
    found = _records(data, neighbours)
    owners, people, floor = {}, {}, max(0, min(found.values(), default=0) - LONGEST)
    for number, at in found.items():
        owners[number] = _owner(data, floor, at, number, nations)
        people[number] = struct.unpack_from("<i", data, at + POPULATION)[0] * 10
        floor = at
    return SavedLand(turn, owners, people)


def _owner(data: bytes, floor: int, end: int, number: int, nations: set[int]) -> int:
    fits, at = [], data.find(OWNED, floor + OWNER, end)
    while at >= 0:
        trio = struct.unpack_from("<hhh", data, at - OWNER)
        if all(-1 <= n <= 4 or n in nations for n in trio[:2]) and trio[:2] != SITE \
                and _searches_end(data, at + len(OWNED), end, nations):
            fits.append(trio[0])
        at = data.find(OWNED, at + 1, end)
    if len(fits) != 1:
        raise SaveError(f"The owner of province {number} is unclear, so the save is not trusted.")
    return fits[0] if fits[0] > 4 else 0


def _searches_end(data: bytes, at: int, end: int, nations: set[int]) -> bool:
    """Whether a well-formed list of searches stands here: entries that make sense, then its end."""
    while at < end and data[at:at + len(END)] != END:
        nation, path, depth = SEARCHED.unpack_from(data, at)
        if nation not in nations or path > 9 or not 1 <= depth <= 9:
            return False
        at += SEARCHED.size
    return at < end


def _records(data: bytes, neighbours: dict[int, list[int]]) -> dict[int, int]:
    """Province number -> where its terrain field starts.

    A record is recognised by its whole neighbour list, and records are
    stored in province order. Terrain cannot be used: events and spells change it.
    """
    out: dict[int, int] = {}
    cursor = -LINKS
    for number in sorted(neighbours):
        row = neighbours[number]
        if not row:
            raise SaveError(f"Province {number} has no neighbours, so it cannot be recognised.")
        at = data.find(struct.pack(f"<{len(row) + 2}h", *row, 0, 0), max(cursor, 0))
        if at < 0:
            raise SaveError(f"Province {number} could not be recognised, so the save is not trusted.")
        if out and at - LINKS - cursor > LONGEST:
            raise SaveError(f"The gap before province {number} is too large, so the save is not trusted.")
        out[number] = cursor = at - LINKS
        cursor += LINKS + 2 * len(row)
    return out
