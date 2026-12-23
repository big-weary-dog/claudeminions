"""A god for any nation, made from the pretender you saved in the game's own menu.

Only our own private test games use these. The copy gets another nation and a form that nation may have,
with just that form's own magic. The game checks gods when it starts a game, and `Match` asks it.
"""
from __future__ import annotations

import re
import struct
from functools import lru_cache

from . import gamedata
from .gamedata import PATHS
from .orders import KIND, MASK, UNIT, checksum

NATION, REALMS, EXTRA = 26, 289, 314      # where a file says whose it is; a nation's keys for the gods it may have
MOVES = 1
# for gods of scripted rivals
NAMES = ("Oshka", "Veldrun", "Ismene", "Tharkadd", "Quill", "Umbrael", "Sorrowgate", "Pip", "Anwyth", "Morrigault", "Yezzek",
         "Lady Ash", "Hollow King", "Brannoc", "Ninefold", "Ettal")


@lru_cache(None)
def file_name(nation: int) -> str:
    """What the game calls this nation's files, such as mid_gath for Middle Age Ashdod."""
    at = gamedata._start(gamedata.NATION, (5, "Arcoscephale"), (60, "Ulm"), (80, "Jotunheim")) + nation * gamedata.NATION
    found = re.search(rb"(?:early|mid|late)_[a-z]+(?=\0)", gamedata._exe()[at:at + gamedata.NATION])
    if not found:
        raise gamedata.DataError(f"Nation {nation} has no file name.")
    return found[0].decode() + ".2h"


@lru_cache(None)
def forms(nation: int) -> list[gamedata.Kind]:
    """The forms a god of this nation can take, most magical first. Those that cannot move come last."""
    realm = next(k for k, word in gamedata.ability_names().items() if word == "homerealm")
    ours = {v for k, v in gamedata.nation(nation).values if k == REALMS}
    out = [u for u in gamedata.kinds() if any(k == realm and v in ours for k, v in u.values)]
    own = {v for k, v in gamedata.nation(nation).values if k == EXTRA}
    out += [u for u in map(gamedata.kind, sorted(own)) if u not in out]
    return sorted(out, key=lambda u: (u.map_move < MOVES, u.number not in own, -sum(u.levels.values()), -u.health, u.number))


def reseat(pretender: bytes, nation: int, form: gamedata.Kind, name: str = "") -> bytes:
    """The same saved pretender, for another nation, in another form and perhaps with another name."""
    b = bytearray(pretender[:-2])
    old, = struct.unpack_from("<I", b, NATION)
    unit = next(m.start() for m in re.finditer(rb"(?s)(?=\xff{4}..)", b) if m.start() > 60) - 28     # its unit record
    shape, = struct.unpack_from("<h", b, unit + KIND)
    struct.pack_into("<I", b, NATION, nation)
    struct.pack_into("<2h", b, unit + KIND, form.number, form.health)
    owner = b.index(struct.pack("<H", old), unit)
    struct.pack_into("<H", b, owner, nation)
    again = b.index(struct.pack("<h", shape), owner)
    struct.pack_into("<h", b, again, form.number)
    name_end = b.index(b"\x4f", unit + UNIT) + 1
    b[name_end + 154:name_end + 164] = bytes(form.levels.get(p, 0) for p in PATHS)
    if name:                                    # it is there twice, for the god and for the commander
        old_name = bytes(b[unit + UNIT:name_end])
        b = bytearray(bytes(b).replace(old_name, bytes(c ^ MASK for c in name.encode("ascii")) + bytes([MASK])))
    return bytes(b) + struct.pack("<H", checksum(bytes(b)))
