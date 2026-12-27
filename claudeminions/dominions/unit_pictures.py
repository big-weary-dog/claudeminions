"""The game's own pictures of units, read from the installed game when they are needed. None are kept in this project.

``monster.trs`` holds them packed: a table of sizes and places, the names of its sections, then each picture as runs. A run is a
count of 16 bit pixels, those pixels, and how many bytes to go on along a sheet that is 800 pixels wide.
"""
from __future__ import annotations

import struct
from functools import lru_cache
from io import BytesIO

from . import game_tables
from .install import find_install

SHEET, NOTHING = 800, 0xF81F            # how wide the sheet is, and the colour that is not drawn
SPRITE_AT = 36                          # in a unit's record: section * 1000 + place in it. The next picture strikes.


@lru_cache(maxsize=1)
def _pack() -> tuple[bytes, int, list[int]]:
    """The file, how many pictures there are, and where each section starts."""
    install = find_install()
    file = install.exe.parent / "data" / "monster.trs" if install else None
    if not file or not file.exists():
        return b"", 0, []
    b = file.read_bytes()
    many, = struct.unpack_from(">H", b, 4)
    at, starts = 12 + 12 * many, [0]
    while True:
        first, = struct.unpack_from(">I", b, at)
        if first == 0xFFFFFFFF:
            return b, many, starts
        starts.append(first)
        at = b.index(0, at + 4) + 1


def _place(b: bytes, n: int) -> int:
    return struct.unpack_from(">I", b, 12 + 12 * n + 8)[0]


def _picture(n: int):
    """Picture *n* without its empty edges, or None."""
    from PIL import Image
    b, many, _ = _pack()
    if not 0 <= n < many:
        return None
    at, stop = _place(b, n), _place(b, n + 1) if n + 1 < many else len(b)
    spot, dots = struct.unpack_from(">I", b, at)[0] // 2, {}
    at += 4
    while at + 2 <= stop:
        run = struct.unpack_from(">H", b, at)[0] + 1 & 0xFFFF          # none, when only the way on was too long for one step
        if at + 2 + 2 * run > stop:
            break
        for i, colour in enumerate(struct.unpack_from(f">{run}H", b, at + 2)):
            if colour != NOTHING:
                dots[spot + i] = colour
        spot, at = spot + run, at + 2 + 2 * run
        if at + 2 <= stop:
            spot, at = spot + struct.unpack_from(">H", b, at)[0] // 2, at + 2
    if not dots:
        return None
    start = min(dots) - SHEET // 2                  # some lie across the edge of the sheet
    dots = {s - start: c for s, c in dots.items()}
    xs, ys = [s % SHEET for s in dots], [s // SHEET for s in dots]
    left, top = min(xs), min(ys)
    out = Image.new("RGBA", (max(xs) - left + 1, max(ys) - top + 1))
    for s, c in dots.items():
        r, g, blue = c >> 11, c >> 5 & 63, c & 31
        out.putpixel((s % SHEET - left, s // SHEET - top), (r * 255 // 31, g * 255 // 63, blue * 255 // 31, 255))
    return out


def number(kind: int, strikes: bool = False) -> int:
    sprite, = game_tables._read("i", game_tables._units() + kind * game_tables.UNIT + SPRITE_AT)
    starts = _pack()[2]
    section, place = divmod(sprite, 1000)
    return starts[section] + place + strikes if 0 <= section < len(starts) else -1


@lru_cache(maxsize=2000)
def unit(kind: int, strikes: bool = False) -> bytes:
    """A unit as a PNG, or nothing when the game has no picture of it."""
    picture = _picture(number(kind, strikes))
    if picture is None:
        return b""
    out = BytesIO()
    picture.save(out, "PNG")
    return out.getvalue()
