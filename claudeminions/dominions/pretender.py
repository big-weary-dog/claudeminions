"""A god for any nation, made from the pretender you saved in the game's own menu.

Only our own private test games use these. The copy gets another nation and a form that nation may have,
with that form's own magic. A `Build` can buy more levels, and blessings with them. The game checks gods when it starts a game, and `Match` asks it.
"""
from __future__ import annotations

import json
import re
import struct
import zlib
from dataclasses import dataclass, field, fields, replace
from functools import lru_cache
from pathlib import Path

from . import game_tables
from .game_tables import PATHS
from .order_file import DOMINION, KIND, MASK, UNIT, checksum

NATION, REALMS, EXTRA = 26, 289, 314      # where a file says whose it is; a nation's keys for the gods it may have
CLIMATE = 705                              # a nation's key for the cold it likes, heat below zero
ATTUNED = {"order": 640, "production": 641, "heat": 642, "growth": 643, "luck": 644, "magic": 645}      # a nation's keys for scales it takes further
FORM_ATTUNED = {"order": "moreorder", "production": "moreprod", "heat": "moreheat", "growth": "moregrowth", "luck": "moreluck", "magic": "moremagic"}
MOST = 10                                  # of dominion and of levels in a path
STEPS = 2                                  # how far a scale goes either way when neither nation nor form is attuned to it
BLESS_POINTS = 329                         # a nation's key for bless points it has for nothing
BLESSING_SIZE = 192                        # bytes for each effect in the game's table of blessings
AWAKE_FROM = 5                             # an effect that needs this level in a path works only while the god is awake, says the manual
MOVES = 1
FOUND = Path(__file__).resolve().parents[2] / "out" / "gods.json"          # what the game accepted before: {"nation god builds": [form, build]}
MAGIC, SCALES, WAKES, BLESSING = 154, 207, 214, 226    # counted from the end of the god's name
AWAKE, DORMANT, IMPRISONED = 0, 1, 2       # as the file says when the god wakes. To the game's 600 points: 150 more, nothing, 200 back
POINTS = {AWAKE: 450, DORMANT: 600, IMPRISONED: 800}
STEP, LEVEL, DOMINION_POINT = 40, 8, 7     # what a step of a scale costs, and the first level or point; the second costs twice as much, and so on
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
    cold: int | None = None                # heat below zero; None leaves it as in the saved god, but `Match.create` gives a designed one his nation's
    wakes: int = AWAKE                     # ours stay at home in any case, so an early god only studies there
    paths: dict[str, int] = field(default_factory=dict, hash=False)     # levels he has all told, such as {"earth": 4}; the others as his form has them
    blessing: tuple[str, ...] = ()         # names from `blessings()`. The levels pay for them, see `bless_points`. One named twice counts twice

    def __repr__(self) -> str:
        """Without empty paths and blessing: the names of kept first turns are made from this."""
        said = [f for f in fields(self) if f.name not in ("paths", "blessing") or getattr(self, f.name)]
        return f"Build({', '.join(f'{f.name}={getattr(self, f.name)!r}' for f in said)})"


@dataclass(frozen=True)
class Blessing:
    number: int                            # as a god's file names it
    name: str
    needs: dict[str, int] = field(hash=False)       # levels in paths; their sum is the price in bless points
    scales: dict[str, int] = field(hash=False)      # what our scale has to be at least, or at most where it is below zero
    gives: tuple[tuple[int, int], ...] = ()         # abilities and how much of each, as in a unit type's own list
    marks: tuple[int, int] = (0, 0)                 # the states it puts them into (as_he_stands.py)

    @property
    def awake_only(self) -> bool:
        return max(self.needs.values(), default=0) >= AWAKE_FROM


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


def nearest_climate(nation: int, form: game_tables.Kind) -> int:
    """The climate this nation likes, or as near as this form lets a player go."""
    least, most = limits(nation, form)["cold"]
    return min(max(climate(nation), least), most)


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


def faults(nation: int, form: game_tables.Kind, build: Build) -> list[str]:
    """What no player could choose in the game's menu, whether or not the game would notice. What the god costs is for the game to judge."""
    ranges = limits(nation, form) | {"dominion": (form.value(game_tables.START_DOMINION), MOST), "wakes": (AWAKE, IMPRISONED)}
    chosen = {name: getattr(build, name) for name in ranges} | {p: n for p, n in build.paths.items() if p in PATHS}
    ranges |= {p: (form.levels.get(p, 0), MOST) for p in PATHS}
    wrong = [f"{name} {n}, may be {ranges[name][0]} to {ranges[name][1]}" for name, n in chosen.items()
             if n is not None and not ranges[name][0] <= n <= ranges[name][1]]
    return wrong + [f"no path is called {p}" for p in build.paths if p not in PATHS] + [f"no blessing is called {b}" for b in build.blessing if b not in blessings()]


def builds(nation: int, god: str, form: game_tables.Kind | None = None) -> tuple[Build, ...]:
    """What a *god* of `GODS` in this form could give this nation, best first."""
    if god == "awake":
        return GODS[god]
    most = limits(nation, form)
    return tuple(replace(b, **{scale: min(max(getattr(b, scale), low), high) for scale, (low, high) in most.items()})
                 for b in (replace(b, cold=climate(nation)) for b in GODS[god]))


@lru_cache(1)
def blessings() -> dict[str, Blessing]:
    """All that a god can bless his sacred troops with, by name."""
    start, out = game_tables._start(BLESSING_SIZE, (0, "Increased Morale"), (40, "Larger"), (72, "Regeneration")), {}
    sides = [(scale, sign) for sign in (-1, 1) for scale in ("order", "production", "cold", "growth", "luck", "magic")]      # the bad sides come first
    while (name := game_tables._text(at := start + len(out) * BLESSING_SIZE)) != "end":
        first, n1, second, n2 = game_tables._read("4h", at + 32)
        scales = {}
        for side, steps in zip(*[iter(game_tables._read("8b", at + 176))] * 2):
            if side < 0:
                break
            scale, sign = sides[side]
            scales[scale] = steps * (-sign if scale == "cold" else sign)               # cold is the game's bad side, and above zero here
        out[name] = Blessing(len(out), name, {PATHS[p]: n for p, n in ((first, n1), (second, n2)) if p >= 0 and n > 0}, scales,
                             tuple(game_tables._pairs(at + 56)), game_tables._read("2Q", at + 40))
    return out


@lru_cache(None)
def named(numbers: tuple[int, ...]) -> tuple[str, ...]:
    """The names of blessings that a file gives by number."""
    names = {b.number: name for name, b in blessings().items()}
    return tuple(names[n] for n in numbers if n in names)


def bless_points(nation: int, form: game_tables.Kind, build: Build) -> int:
    """What this god can spend on blessings: one for each level above the first in a path, and what his nation has for nothing."""
    return dict(game_tables.nation(nation).values).get(BLESS_POINTS, 0) + sum(max(0, n - 1) for n in (form.levels | build.paths).values())


def cost(nation: int, form: game_tables.Kind, build: Build) -> int:
    """What a build costs of `POINTS`, all but the form itself. The game works that price out, and no file has it."""
    def rising(price: int, count: int) -> int:
        return price * count * (count + 1) // 2

    out = rising(DOMINION_POINT, build.dominion - form.value(game_tables.START_DOMINION))
    out += STEP * (build.order + build.production + build.growth + build.luck + build.magic)
    cold = nearest_climate(nation, form) if build.cold is None else build.cold
    out -= STEP * min(3, abs(cold - climate(nation)))
    for path, level in build.paths.items():                 # the first level of a new path has its own price, and the next goes on as if it had cost 8
        own = form.levels.get(path, 0)
        out += rising(LEVEL, max(0, level - own)) if own else form.value(game_tables.PATH_COST) - LEVEL + rising(LEVEL, level) if level else 0
    return out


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
    b[name_end + MAGIC:name_end + MAGIC + len(PATHS)] = bytes((form.levels | (build.paths if build else {})).get(p, 0) for p in PATHS)
    if build:
        b[name_end + DOMINION] = build.dominion
        struct.pack_into("<2b", b, name_end + SCALES, -build.order, -build.production)                       # the file counts the bad side
        struct.pack_into("<3b", b, name_end + SCALES + 3, -build.growth, -build.luck, -build.magic)       # between them: heat and cold
        if build.cold is not None:
            struct.pack_into("<b", b, name_end + SCALES + 2, build.cold)
        struct.pack_into("<i", b, name_end + WAKES, build.wakes)
    count, = struct.unpack_from("<i", b, name_end + BLESSING)      # paid for with the saved god's magic, which this one does not have
    effects = [blessings()[n].number for n in build.blessing] if build else []
    struct.pack_into("<i", b, name_end + BLESSING, len(effects))
    b[name_end + BLESSING + 8:name_end + BLESSING + 8 + 4 * count] = struct.pack(f"<{len(effects)}i", *effects)
    if name:                                    # it is there twice, for the god and for the commander
        old_name = bytes(b[unit + UNIT:name_end])
        b = bytearray(bytes(b).replace(old_name, bytes(c ^ MASK for c in name.encode("ascii")) + bytes([MASK])))
    return bytes(b) + struct.pack("<H", checksum(bytes(b)))
