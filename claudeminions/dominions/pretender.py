"""A god for any nation, made from the pretender you saved in the game's own menu.

Only our own private test games use these. The copy gets another nation and a form that nation may have,
with just that form's own magic. The game checks gods when it starts a game, and `Match` asks it.
"""
from __future__ import annotations

import json
import re
import struct
import zlib
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path

from . import game_tables
from .game_tables import PATHS
from .order_file import KIND, MASK, UNIT, checksum

NATION, REALMS, EXTRA = 26, 289, 314      # where a file says whose it is; a nation's keys for the gods it may have
CLIMATE = 705                              # a nation's key for the cold it likes, heat below zero
ATTUNED = {"order": 640, "production": 641, "heat": 642, "growth": 643, "luck": 644, "magic": 645}      # a nation's keys for scales it takes further
FORM_ATTUNED = {"order": "moreorder", "production": "moreprod", "heat": "moreheat", "growth": "moregrowth", "luck": "moreluck", "magic": "moremagic"}
STEPS = 2                                  # how far a scale goes either way when neither nation nor form is attuned to it
MOVES = 1
FOUND = Path(__file__).resolve().parents[2] / "out" / "gods.json"          # what the game accepted before: {"nation god builds": [form, build]}
DOMINION, MAGIC, SCALES, WAKES, BLESSING = 153, 154, 207, 214, 226    # counted from the end of the god's name
AWAKE, DORMANT, IMPRISONED = 0, 1, 2       # as the file says when the god wakes. To the game's 600 points: 150 more, nothing, 200 back
# for gods of scripted rivals
NAMES = ("Oshka", "Veldrun", "Ismene", "Tharkadd", "Quill", "Umbrael", "Sorrowgate", "Pip", "Anwyth", "Morrigault", "Yezzek",
         "Lady Ash", "Hollow King", "Brannoc", "Ninefold", "Ettal")


@dataclass(frozen=True)
class Build:
    """What a god gives its realm. Each scale runs from -3 to 3, and the good side is positive here."""

    dominion: int = 5
    order: int = 3
    production: int = 3
    growth: int = 0
    luck: int = 0
    magic: int = 0
    cold: int | None = None                # heat below zero; None leaves it as in the saved god, which may be the wrong one
    wakes: int = AWAKE                     # ours stay at home in any case, so an early god only studies there


# What most nations do well with, best first: money and resources pay for the armies. The game says which one a god can afford.
AWAKE_BUILDS = (Build(6, growth=2), Build(6, growth=1), Build(6), Build(5), Build(5, production=2), Build(5, luck=-1), Build(5, luck=-2),
                Build(5, luck=-2, magic=-1), Build(4, production=1, luck=-2, magic=-1), Build(3, 2, 1, luck=-2, magic=-1))
# A step of order, production, growth, luck or magic costs 40 of the 600 points. A nation in the climate it likes pays nothing for it; each step
# away pays 40 back, 120 at most, and costs 5% income. A step of order or production is worth 3% income and more men, one of growth 1% and
# more people every month, one of magic a point of research for each mage. A god who sleeps for years pays for all that a player may choose of
# these: 3 stands for "as far as `limits` lets him". What is left goes into dominion, which carries the scales into new lands, then into luck.
# No blessing. Each has to be cheaper than the one before, for `Offer` halves the list. The last two are for a form dearer than any we know.
RICH_BUILDS = (*(Build(d, growth=3, luck=luck, magic=3, wakes=IMPRISONED) for d, luck in
                 ((10, 3), (10, 2), (10, 1), (10, 0), (9, 1), (9, 0), (8, 0), (7, 0), (6, 0), (5, 0))),
               Build(5, growth=1, wakes=IMPRISONED), Build(5, growth=0, wakes=IMPRISONED))
USUAL_BUILDS = tuple(Build(d, 2, 2, wakes=IMPRISONED) for d in (6, 5))
# "awake": for rivals in a story, in the climate of the saved god. The sleeping ones are for games that test the bot, which must expand without
# any help, and hold only what a player may choose. "imprisoned" is the usual one, a middling build: nobody puts everything into income. What is
# left is not spent; a player would buy paths and a blessing with it. "imprisoned-rich" has the most income: only to measure what scales are worth.
GODS = {"awake": AWAKE_BUILDS, "imprisoned": USUAL_BUILDS, "imprisoned-rich": RICH_BUILDS}


@lru_cache(None)
def climate(nation: int) -> int:
    """The cold this nation likes, heat below zero."""
    return next((v for k, v in game_tables.nation(nation).values if k == CLIMATE), 0)


def limits(nation: int, form: game_tables.Kind | None = None) -> dict[str, tuple[int, int]]:
    """The least and the most of each scale that the game's menu lets a player choose, by the names in `Build`. The game does not check them when
    it starts, so a file could hold more. An attuned nation or form goes further to one side and less far to the other. Two
    that are attuned to the same side do not add up, and opposite ones cancel."""
    nations, out = dict(game_tables.nation(nation).values), {}
    for scale, key in ATTUNED.items():
        one, other = nations.get(key, 0), form.abilities.get(FORM_ATTUNED[scale], 0) if form else 0
        more = one + other if one * other < 0 else max(one, other, key=abs)
        out[scale] = (more - STEPS, more + STEPS)
    least, most = out.pop("heat")
    return out | {"cold": (-most, -least)}


def builds(nation: int, god: str, form: game_tables.Kind | None = None) -> tuple[Build, ...]:
    """What a *god* of `GODS` in this form could give this nation, best first."""
    if god == "awake":
        return GODS[god]
    most = limits(nation, form)
    return tuple(replace(b, **{scale: min(max(getattr(b, scale), low), high) for scale, (low, high) in most.items()})
                 for b in (replace(b, cold=climate(nation)) for b in GODS[god]))


@lru_cache(None)
def file_name(nation: int) -> str:
    """What the game calls this nation's files, such as mid_gath for Middle Age Ashdod."""
    at = game_tables._start(game_tables.NATION, (5, "Arcoscephale"), (60, "Ulm"), (80, "Jotunheim")) + nation * game_tables.NATION
    found = re.search(rb"(?:early|mid|late)_[a-z]+(?=\0)", game_tables._exe()[at:at + game_tables.NATION])
    if not found:
        raise game_tables.DataError(f"Nation {nation} has no file name.")
    return found[0].decode() + ".2h"


@lru_cache(None)
def forms(nation: int) -> list[game_tables.Kind]:
    """The forms a god of this nation can take, most magical first. Those that cannot move come last."""
    realm = next(k for k, word in game_tables.ability_names().items() if word == "homerealm")
    ours = {v for k, v in game_tables.nation(nation).values if k == REALMS}
    out = [u for u in game_tables.kinds() if any(k == realm and v in ours for k, v in u.values)]
    own = {v for k, v in game_tables.nation(nation).values if k == EXTRA}
    out += [u for u in map(game_tables.kind, sorted(own)) if u not in out]
    return sorted(out, key=lambda u: (u.map_move < MOVES, u.number not in own, -sum(u.levels.values()), -u.health, u.number))


class Offer:
    """Finds a nation the best build its god can afford, by asking the game: a few tries, each time halving what is left."""

    def __init__(self, nation: int, own: bool = False, god: str = "awake"):
        self.nation, self.kind = nation, god
        self.forms = [None, *forms(nation)] if own else list(forms(nation))      # None is the saved god just as it is
        self.best, self.fits = 0, len(self.builds)                               # the best build not ruled out, the best that fits
        form, build = _found().get(self.key, (0, 0))
        if not own and build < len(self.builds) and any(f.number == form for f in self.forms):
            self.forms = [*(f for f in self.forms if f.number == form), *(f for f in self.forms if f.number != form)]
            self.best = self.fits = build

    @property
    def builds(self) -> tuple[Build, ...]:
        """For the form that is offered now: as many for each form."""
        return builds(self.nation, self.kind, self.forms[0] if self.forms else None)

    @property
    def key(self) -> str:
        """Other builds are asked about anew."""
        return f"{self.nation} {self.kind} {zlib.crc32(repr(GODS[self.kind]).encode()):08x}"

    @property
    def settled(self) -> bool:
        return self.best >= self.fits

    @property
    def _next(self) -> int:
        return self.fits if self.settled else len(self.builds) - 1 if self.fits == len(self.builds) else (self.best + self.fits) // 2

    def god(self, saved: bytes, name: str = "") -> bytes:
        return reseat(saved, self.nation, self.forms[0], name, self.builds[self._next]) if self.forms[0] else saved

    def hear(self, accepted: bool) -> None:
        """What the game said to the last god."""
        at = self._next
        if self.settled:                                                         # it was fine once, and is no more
            self.best, self.fits = (0, len(self.builds)) if not accepted else (self.best, self.fits)
        elif accepted:
            self.fits = at if self.forms[0] else 0
        elif at < len(self.builds) - 1:
            self.best = at + 1
        else:                                                                    # not even with the poorest build
            self.forms, self.best, self.fits = self.forms[1:], 0, len(self.builds)


def _found() -> dict[str, list[int]]:
    try:
        return json.loads(FOUND.read_text("utf-8"))
    except (OSError, ValueError):
        return {}


def remember(offers: list[Offer]) -> None:
    """Keep what the game accepted, so that the next game with these nations starts at once."""
    new = {o.key: [o.forms[0].number, o.fits] for o in offers if o.settled and o.forms[0]}
    old = _found()
    if any(old.get(n) != x for n, x in new.items()):
        FOUND.parent.mkdir(parents=True, exist_ok=True)
        FOUND.write_text(json.dumps(old | new), "utf-8")


def reseat(pretender: bytes, nation: int, form: game_tables.Kind, name: str = "", build: Build | None = None) -> bytes:
    """The same saved pretender, for another nation, in another form and perhaps with another name and build."""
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
    b[name_end + MAGIC:name_end + MAGIC + len(PATHS)] = bytes(form.levels.get(p, 0) for p in PATHS)
    if build:
        b[name_end + DOMINION] = build.dominion
        struct.pack_into("<2b", b, name_end + SCALES, -build.order, -build.production)                       # the file counts the bad side
        struct.pack_into("<3b", b, name_end + SCALES + 3, -build.growth, -build.luck, -build.magic)       # between them: heat and cold
        if build.cold is not None:
            struct.pack_into("<b", b, name_end + SCALES + 2, build.cold)
        struct.pack_into("<i", b, name_end + WAKES, build.wakes)
    count, = struct.unpack_from("<i", b, name_end + BLESSING)      # paid for with the saved god's magic, which this one does not have
    struct.pack_into("<i", b, name_end + BLESSING, 0)
    del b[name_end + BLESSING + 8:name_end + BLESSING + 8 + 4 * count]
    if name:                                    # it is there twice, for the god and for the commander
        old_name = bytes(b[unit + UNIT:name_end])
        b = bytearray(bytes(b).replace(old_name, bytes(c ^ MASK for c in name.encode("ascii")) + bytes([MASK])))
    return bytes(b) + struct.pack("<H", checksum(bytes(b)))
