"""What a player may know: the fair view of a turn file.

A turn file holds more than the game's window shows. We found every rival's exact treasury, the
place of every capital, and the exact position of pretenders and mercenaries across the map. Those
are never read here.

Which provinces our scouts reach, how well, and what stands there comes from the reports the game itself
wrote for this player (monthly_news.py), so its own rules decide. What else a seen province shows follows the
table in the game's manual (page 30), and anything it does not grant is left as None.
"""
from __future__ import annotations

import re
import struct
from dataclasses import dataclass

from . import game_tables, order_file as o
from .monthly_news import News, Sighting, find_news, read_news, sightings
from .special_orders import LEVELS, SQUADS

OWN = tuple(("holder fort_holder lab temple fort defence unrest population resources people faith strength scales "
             "building months").split())
GRANTS = {                      # why a province is seen -> what that shows
    "own": OWN,
    "dominion": ("holder", "population", "resources", "faith", "strength"),
    "commander": ("holder", "fort", "building"),
    "priest": ("holder", "fort", "building", "faith", "strength"),
    "spy": ("holder", "fort", "building", "population", "resources", "unrest", "defence", "lab", "temple"),
    "border": ("holder",),
    "fort": ("holder", "fort", "fort_holder"),      # a fort of ours, also while somebody besieges it and the land counts as his
}
GLOBAL = 81                     # the effect of spells that lie over the whole world, which everyone is told about


@dataclass
class Report:
    number: int
    seen: tuple[str, ...]       # keys of GRANTS; empty when nothing is known
    holder: int | None = None   # 0 for independents
    fort_holder: int | None = None
    lab: bool | None = None
    temple: bool | None = None
    fort: int | None = None     # 0 none, 1 palisade, 2 fortress, 3 castle, 4 citadel
    defence: int | None = None
    unrest: int | None = None
    population: int | None = None
    resources: int | None = None
    people: int | None = None           # which sort of local people live there: see game_tables.locals_of
    faith: int | None = None    # whose dominion it is
    strength: int | None = None
    scales: dict[str, int] | None = None
    cold: int | None = None         # the same as in scales, but seen from farther away; the season comes on top of it
    ground: int | None = None       # the bits of a map file as the game has them now: it gives a capital the ground its nation comes from
    building: int | None = None     # the fort going up, 0 for none
    months: int | None = None       # already spent on it
    sites: tuple[int, ...] = ()     # magic sites known to this player; the game leaves the others out of the file
    throne: int = 0                 # ascension points of a throne that stands here
    scouted: Sighting | None = None     # enemy units, as the game reports them. None for independents who look like nobody: illusions hide them


@dataclass
class Company:
    """Mercenaries for hire."""
    number: int                 # what OrderFile.bid takes
    name: str
    employer: int               # the nation they work for now, or -1
    months: int                 # left of that contract
    troop: int                  # unit type
    troops: int | None          # how many, where the file lists them
    leader: int | None
    men: int = 0                # how many soldiers by the company's own count, without horses and crews
    price: int = 0              # the gold they ask of us, as the window for hiring shows it: half while they work for us
    chief: int = 0              # the number of their commander, while they work for us


@dataclass
class Enchantment:
    spell: int                  # 0 for something an event started
    owner: int
    months: int
    province: int               # 0 when it lies over the whole world


def look(turn_file: bytes, links: dict[int, list[int]], news: list[News] | None = None) -> dict[int, Report]:
    """A report on every province, holding only what its player is entitled to see."""
    b = o._opened(turn_file)
    me, turn = int.from_bytes(b[26:30], "little"), int.from_bytes(b[14:18], "little")
    records = o._provinces(b)
    known = {n: o.facts(r) for n, r in records.items()}
    own = {n for n, f in known.items() if f["holder"] == me}
    ours = [c for c in o._rolls(b, True)[0][1] if c.unit.owner == me]
    present = {c.unit.province for c in ours}
    priests = {c.unit.province for c in ours if b[c.at + LEVELS + 9]}
    spies = {c.unit.province for c in ours if game_tables.kind(c.unit.kind).spy}
    scouted = sightings(read_news(b) if news is None else news)
    # nothing is reported on the first turn, but the neighbours can be seen
    border = set(scouted) - present if scouted or turn > 1 else {n for p in own for n in links.get(p, [])}
    # the manual (page 30): whoever owns a land or stands in it feels how cold its neighbours are as well
    felt = own | present | {q for p in own | present for q in links.get(p, ())}
    # somebody always holds an independent land, so if it looks empty nobody has really seen it
    scouted = {n: s for n, s in scouted.items() if s.units or known[n]["holder"]}
    out = {}
    for n, f in known.items():
        seen = ("own",) if n in own else tuple(why for why, true in (
            ("dominion", f["faith"] == me and f["strength"] > 0), ("commander", n in present),
            ("priest", n in priests), ("spy", n in spies), ("border", n in border),
            ("fort", f["fort"] and f["fort_holder"] == me)) if true)
        shown = {key for why in seen for key in GRANTS[why]}
        sites = tuple(v for v in struct.unpack_from("<12h", records[n], o._names_end(records[n])) if v > 0)
        cold = f["scales"]["cold"] if n in felt or "dominion" in seen else None
        out[n] = Report(n, seen, **{key: f[key] for key in shown}, sites=sites, cold=cold, ground=f["ground"] if seen else None,
                        throne=sum(map(_points, sites)), scouted=scouted.get(n))
    return out


def _points(site: int) -> int:
    try:
        return game_tables.site(site).throne
    except game_tables.DataError:
        return 0


_COMPANY = re.compile(rb"([\0-\x09])\0\0\0([^\x40-\x5f\xff]{0,60})\x4f(.{48})\xbc\x68", re.S)


def _after_map(b: bytes) -> int:
    return max(c.at for c in o._rolls(b, True)[0][1]) + o.AFTER_NAME


def _asked(rest: list[int], employer: int, nation: int) -> int:
    """What a company asks of this nation. It can have a price of its own for a few nations, in percent, and some nations pay more to all."""
    own = {rest[k]: rest[k + 1] for k in range(1, 15, 2) if rest[k] > 0}
    price = rest[0] * max(10, own.get(nation) or 100 + game_tables.nation(nation).surcharge) // 100
    return price // 2 if employer == nation else price


def _company_list(b: bytes) -> tuple[list[Company], int]:
    units, commanders = o._rolls(b, True)[0]
    by, me = {c.number: c for c in commanders}, int.from_bytes(b[26:30], "little")
    start = re.compile(rb"\xff{4}(?=" + _COMPANY.pattern + rb")", re.S).search(b, _after_map(b))
    out, at = [], start.end() if start else 0
    while start and (m := _COMPANY.match(b, at)):
        chief, employer, *rest = struct.unpack("<i22h", m[3])
        lead = by.get(chief)
        squads = {n for n in struct.unpack_from("<5i", b, lead.at + SQUADS) if n >= 0} if lead else set()
        out.append(Company(m[1][0], o.readable(bytes(c ^ o.MASK for c in m[2])), employer, max(0, rest[16]), rest[18],
                           sum(u.squad in squads for u in units) if lead else None, lead and lead.unit.kind,
                           rest[19], _asked(rest, employer, me), chief if employer == me else 0))
        at = m.end()
    return out, at


def companies(turn_file: bytes) -> list[Company]:
    """The mercenaries on offer, as in the game's window for hiring them."""
    return _company_list(o._opened(turn_file))[0]


def enchantments(turn_file: bytes) -> list[Enchantment]:
    """Lasting magic this player knows of: their own, what lies on their land, and what covers the whole world."""
    b = o._opened(turn_file)
    me = int.from_bytes(b[26:30], "little")
    mine = {n for n, r in o._provinces(b).items() if o._holder(r) == me}
    _, at = _company_list(b)
    out: list[Enchantment] = []
    if at:
        at += 4                                             # the end of the list of companies
    else:                                                   # nobody for hire: count back from the news, past the hall of fame
        _, news = find_news(turn_file)
        at = next((e for h in (10, *range(5, 16)) if b[(e := news - 4 * h - 4):e + 4] == o.END), 0) if news else 0
        if not at:
            return out
        while b[at - 42:at - 40] == b"\x02\x31":
            at -= 46
    while b[at:at + 4] != o.END and b[at + 4:at + 6] == b"\x02\x31":
        _, _, spell, owner, where, months = struct.unpack_from("<i5h", b, at + 6)
        world = spell > 0 and game_tables.spell(spell).effect == GLOBAL
        if world or owner == me or where in mine:
            out.append(Enchantment(spell, owner, months, 0 if world else max(0, where)))
        at += 46
    return out


@dataclass
class Score:
    """One nation in one month, as in the game's score graphs."""
    provinces: int
    forts: int
    income: int                 # gold
    gems: int
    slaves: int
    dominion: int
    research: int
    army: int
    points: int                 # ascension points: thrones claimed


def _score_table(b: bytes) -> tuple[int, int]:
    """Where the mark before the score table stands, and where the table starts. (0, 0) if there is none. Fights are told further down in the
    file, and the same bytes can turn up in them, so we ask for the start of the table as well: 1, the month, 500 and the number of lands
    on the map plus one. The last differs from map to map, so it is not asked for."""
    mark, month = len(b), b[14:18]
    while (mark := b.rfind(struct.pack("<i", 7761), 0, mark)) >= 0:
        at = b.find(b"\xff\xff", mark + 4) + 2         # after the last table of treaties
        if at >= 6 and b[at:at + 12] == struct.pack("<i4si", 1, month, 500):
            return mark, at
    return 0, 0


def scores(turn_file: bytes) -> dict[int, list[Score]]:
    """The score graphs, month by month: your own always, the others only if the game was set up to show them.

    The game itself blanks the rivals' numbers in the file when the graphs are off.
    """
    b = o._opened(turn_file)
    me, at = int.from_bytes(b[26:30], "little"), _score_table(b)[1]
    if not at:
        return {}
    months, out = struct.unpack_from("<i", b, at + 4)[0], {}
    at += 16
    while at + 22 <= len(b):
        month, nation, *row = struct.unpack_from("<11h", b, at)
        if not (0 <= month < months and 0 <= nation < 500):
            break
        out.setdefault(nation, []).append(Score(*row))
        at += 22
    return {n: rows for n, rows in out.items() if n == me or any(r.provinces for r in rows)}


@dataclass
class Hero:
    name: str
    kind: int
    nation: int                 # 0 for independents


def hall_of_fame(turn_file: bytes) -> list[Hero]:
    """The most famous commanders, which every player can look up. The first is the most famous."""
    b = o._opened(turn_file)
    _, news = find_news(turn_file)
    who = {c.number: c for c in o._rolls(b, True)[0][1]}
    if not news:
        return []
    return [Hero(who[n].name, who[n].unit.kind, who[n].unit.owner)
            for n in struct.unpack_from("<10i", b, news - 40) if n in who]


def gods(turn_file: bytes) -> dict[int, str]:
    """The name of each nation's god. Everyone can look those up, but nothing else about them is given."""
    b = o._opened(turn_file)
    records = o._provinces(b)
    start = b.find(records[max(records)]) + len(records[max(records)])
    out = {}
    for m in re.finditer(rb"(?s)(?=(..\0\0)\x02\x31)", b[start:o._rolls(b, True)[0][0][0].at]):
        nation, = struct.unpack("<I", m[1])
        at = start + m.start() + o.PRETENDER
        name = bytes(c ^ o.MASK for c in b[at:b.index(bytes([o.MASK]), at)])
        if 4 < nation < 500 and 0 < len(name) < 40:
            out[nation] = o.readable(name)
    return out


def blessings(turn_file: bytes) -> tuple[int, ...]:
    """The numbers of what our own god blesses the sacred with, himself among them. Names: pretender.py."""
    b = o._opened(turn_file)
    ours = re.search(rb"(?s)\xac\x0b" + re.escape(b[26:30]) + rb"\x02\x31.{6}[^\x4f]*\x4f.{12}(....)\0{4}", b)      # the words for what he is god of
    count = struct.unpack("<i", ours[1])[0] if ours else 0
    return struct.unpack_from(f"<{count}i", b, ours.end()) if 0 < count < 50 else ()


def treaties(turn_file: bytes) -> dict[int, int]:
    """How things stand with each nation we have dealt with: below zero for a non-aggression pact, above for war."""
    b = o._opened(turn_file)
    me = int.from_bytes(b[26:30], "little")
    at = b.rfind(struct.pack("<i", 7711), 0, _score_table(b)[0] or len(b)) + 4      # the mark before the table
    out = {}
    while 4 <= at < len(b) - 4 and b[at:at + 2] != b"\xff\xff":
        one, other, state = struct.unpack_from("<2hb", b, at)
        if one == me and other not in (me, 0):
            out[other] = state
        at += 5
    return out
