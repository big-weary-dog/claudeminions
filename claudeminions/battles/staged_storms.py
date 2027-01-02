"""Storms of forts, staged in the real game, and battles in the open with mages.

    stage = StormStage(Path("out/Forge_Test"), foe=57)
    us, them = Party(usual({65: 60, 218: 40})), Party(usual({62: 40}))
    for s in stage.storm([Storm(us, them, fort=2)], dice="a"):
        print(s.won, s.ours, s.our_dead, s.spells)

It takes two months. In the first our army walks in on a land without province defence, and the defenders wait in their fort; nobody fights. In the
second it has the order to storm. A fort that a map file puts there has its walls down until its owner has held it for a month, so they need no siege.
Whoever could mend them is outweighed by `SAPPER`s, who pull at the walls and take no part in the storm.

The log says that it was a storm: `castlemode 1`, the walls are built, archers are put on them. A fight without that is not given back. The fort's own
men depend on the nation that holds it and on the kind of fort, see docs/bot/findings.md, "Storming a fort".

In the open (`field`) there is no fort and the two armies meet in the first month.

Mages know the spells of the schools that their `Party` was taught, and carry the gems they are given. Both are written into the state of a game that this
stage made itself and throws away, and into the orders alike, so the game finds nothing amiss. What
a mage wears stands in the map.
"""
from __future__ import annotations

import math
import re
import struct
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from ..dominions import game_tables, order_codes, order_file
from ..dominions.order_file import SCHOOLS
from ..dominions.special_orders import GEMS_CARRIED, PATHS
from . import fort_sieges, garrison_lines, unit_roles
from .battle_log import LEFT as ATTACKER, RIGHT as DEFENDER, Battle
from .staged_battles import CAPTAIN, LEFT, RIGHT, TAXPAYERS, Squad, Stage, StageError

LEADS, SQUADS = 50, 4           # men and squads that a plain commander takes. A map file gives him no more than four types
GIFTS = {"undead": "#mag_death 3", "magic": "#mag_astral 3"}        # what a captain needs to lead undead and demons, or magic beings
CAPTAINS = 2                    # at least, so that one dead commander does not end the fight
SAPPER = 278                    # a Jotun Spearman, for his strength
MOST_SAPPERS = 100
HIGH = 30000                    # walls that no siege of a few months brings down. The game reads the number with a sign
KNOWN = struct.pack("<6h", 244, 245, 246, 247, 123, 249)        # how every nation's list of spells begins
STORM_MODE = re.compile(r" in lnr (\d+) \(castlemode 1\)")
LIMIT = 900                     # seconds for a month with many storms


@dataclass(frozen=True)
class Mage:
    kind: int
    script: tuple[int, ...] = ()                    # up to five spells by number
    gems: tuple[tuple[str, int], ...] = ()
    learnt: tuple[tuple[str, int], ...] = ()        # levels of magic that his type has only with luck
    x: int = -15
    y: int = 0
    items: tuple[int, ...] = ()                     # what he wears, by number


@dataclass(frozen=True)
class Party:
    squads: tuple[Squad, ...] = ()
    mages: tuple[Mage, ...] = ()
    taught: tuple[tuple[str, int], ...] = ()        # school and level. All parties of a nation share what any of them was taught


@dataclass(frozen=True)
class Storm:
    us: Party
    them: Party = Party()
    fort: int = 1                                   # palisade, fortress, castle, citadel


@dataclass
class Fought:
    """A storm or a battle in the open, as it went."""
    battle: Battle
    won: bool
    ours: Counter = field(default_factory=Counter)          # soldiers by type, without commanders and mounts
    theirs: Counter = field(default_factory=Counter)        # without the fort's own men
    our_dead: Counter = field(default_factory=Counter)
    their_dead: Counter = field(default_factory=Counter)
    spells: Counter = field(default_factory=Counter)        # what was cast, by name


def usual(men: Mapping[int, int]) -> tuple[Squad, ...]:
    """So many of each type, with the orders that the bot gives them."""
    return tuple(Squad(k, n, o.formation, o.x, o.y, o.order, o.target) for k, n in men.items() for o in [unit_roles.ORDERS[unit_roles.role(k)]])


def shared_out(squads: Sequence[Squad]) -> list[list[Squad]]:
    """The squads of each captain. One too large for a single captain is divided."""
    out: list[list[Squad]] = []
    for s in squads:
        left = s.count
        while left > 0:
            n = min(left, LEADS)
            own = next((h for h in out if len(h) < SQUADS and sum(q.count for q in h) + n <= LEADS), None)
            if own is None:
                out.append(own := [])
            own.append(Squad(s.kind, n, s.formation, s.x, s.y, s.order, s.target))
            left -= n
    return out + [[] for _ in range(CAPTAINS - len(out))]


def sappers(storm: Storm) -> int:
    lacking = 1.5 * fort_sieges.mending(storm.fort, _men(storm.them)) - fort_sieges.pull(_men(storm.us))
    return min(MOST_SAPPERS, max(0, math.ceil(lacking / fort_sieges.pull({SAPPER: 1}))))


def _men(party: Party) -> Counter:
    out: Counter = Counter()
    for s in party.squads:
        out[s.kind] += s.count
    return out


def taught(data: bytes, nation: int, levels: Mapping[str, int], orders: bool = False) -> bytes:
    """The state of a game, or with *orders* the opened order file of a nation, in which the nation has these levels in the schools of magic."""
    at = data.index(KNOWN) if orders else data.index(b"\x02\x01\xff\xff" + struct.pack("<i", nation) + KNOWN) + 8
    end, spells = at, []
    while (number := struct.unpack_from("<h", data, end)[0]) != -1:
        spells.append(number)
        end += 2
    now = {s: max(n, levels.get(s, 0)) for s, n in zip(SCHOOLS, struct.unpack_from("<7H", data, end + 2))}
    spells += [s.number for s in game_tables.spells() if 0 < s.level <= now.get(s.school, 0) and s.number not in spells and s.open_to(nation)]
    return data[:at] + struct.pack(f"<{len(spells)}h", *spells) + b"\xff\xff" + struct.pack("<7H", *now.values()) + data[end + 16:]


def _hand_out(state: Path, gems: Mapping[int, Sequence[tuple[str, int]]]) -> None:
    data = bytearray(state.read_bytes())
    for spot in garrison_lines._lists(bytes(data))[1]:
        for path, n in gems.get(struct.unpack_from("<I", data, spot)[0], ()):
            data[spot + GEMS_CARRIED + PATHS.index(path)] = n
    state.write_bytes(bytes(data))


def _raise_walls(state: Path, lands: Sequence[int]) -> None:
    data = bytearray(state.read_bytes())
    for land, record in order_file._provinces(bytes(data)).items():
        if land in lands:
            struct.pack_into("<H", data, data.index(record) + order_file._names_end(record) + order_file.WALLS, HIGH)
    state.write_bytes(bytes(data))


class StormStage(Stage):
    def __init__(self, world: Path, foe: int = RIGHT, folder: Path | None = None, pairs: list[tuple[int, int]] | None = None):
        """*foe* is the nation whose forts are stormed."""
        super().__init__(world, folder, pairs=pairs, nations=(LEFT, foe))

    def storm(self, storms: Sequence[Storm], dice: str = "", wait: int = 0, walls: bool = False) -> list[Fought | None]:
        """All of them in one game, None for one that did not come about as ordered. The same *dice* with the same storms give fights that are
        alike, not the same (11 of 80 ended otherwise), probably because the game is made before its dice are fixed. *wait* so many months before
        the fort first. With *walls* they still stand when the storm begins."""
        places, match, idle, scripts, spoiled = self._staged([(s.us, s.them, sappers(s), (f"#fort {s.fort}",)) for s in storms], dice)
        state = match.save_folder / "ftherlnd"
        early = {b.province for b in match.host(LIMIT, replays=False).everywhere}
        for _ in range(wait):
            match.host(LIMIT, replays=False)
        if walls:
            _raise_walls(state, [b for _, b in places])

        def storms_too(view, c) -> None:
            if view.orders.nation == LEFT and c.unit.number not in idle and view.orders.besieges(c.unit.province):         # with walls the host takes it too
                view.orders.order(c, order_codes.STORM)
        self._script(match, scripts, storms_too)
        hosted = match.host(LIMIT, replays=False)
        stormed = {int(land) for land in STORM_MODE.findall(hosted.log)} - spoiled - early
        fights = {b.province: b for b in hosted.everywhere if b.province in stormed and b.certain}
        self._tidy(match)
        return [_told(fights[b]) if b in fights else None for _, b in places]

    def field(self, battles: Sequence[tuple[Party, Party]], dice: str = "") -> list[Fought | None]:
        """Battles in the open, all in one game: the first of each two marches in, the second holds the land. That gives its men one point
        more morale: of 79 battles between equal armies without mages they won 68. None for one that did not come about as ordered."""
        places, match, _, scripts, spoiled = self._staged([(us, them, 0, ()) for us, them in battles], dice)
        self._script(match, scripts)
        fights = {b.province: b for b in match.host(LIMIT, replays=False).everywhere if b.province not in spoiled and b.certain}
        self._tidy(match)
        return [_told(fights[b]) if b in fights else None for _, b in places]

    def _staged(self, fights: Sequence[tuple[Party, Party, int, Sequence[str]]], dice: str) -> tuple:
        """A game in which both sides have their orders for the first month: its pairs of lands, the match, whose the sappers' captains are, the
        scripts by commander, and the lands where somebody did not appear. Each fight has the attackers, the defenders, sappers and more map lines."""
        if len(fights) > len(self.pairs):
            raise StageError(f"There is room for {len(self.pairs)} fights in a game, not for {len(fights)}.")
        places = self.pairs[:len(fights)]
        match = self._game([line for (a, b), (us, them, more, land) in zip(places, fights)
                            for line in (*_lines(a, LEFT, us, more), *_lines(b, self.nations[1], them), *land)])
        match.dice, state = dice, match.save_folder / "ftherlnd"
        lore = {n: _lore(f[n != LEFT] for f in fights) for n in self.nations}
        data = state.read_bytes()
        for n, levels in lore.items():
            data = taught(data, n, levels) if levels else data
        state.write_bytes(data)
        spoiled, scripts, idle, gems = set(), {}, set(), {}
        for n in self.nations:
            view = match.view(n)
            if lore[n]:
                view.orders.body = bytearray(taught(bytes(view.orders.body), n, lore[n], orders=True))
                view.orders._read()
            for (a, b), (us, them, more, _) in zip(places, fights):
                if not (_line_up(view.orders, a, us, b, more, scripts, idle, gems) if n == LEFT else _line_up(view.orders, b, them, 0, 0, scripts, idle, gems)):
                    spoiled.add(b)
            match.save(view)
        _hand_out(state, gems)
        return places, match, idle, scripts, spoiled

    def _script(self, match, scripts: Mapping[int, Sequence[int]], also=lambda view, c: None) -> None:
        for n in self.nations:
            view = match.view(n)
            for c in view.orders.commanders:
                also(view, c)
                if script := scripts.get(c.unit.number):
                    view.orders.script(c, list(script))
            match.save(view)


def _lore(parties) -> dict[str, int]:
    out: dict[str, int] = {}
    for p in parties:
        for school, level in p.taught:
            out[school] = max(level, out.get(school, 0))
    return out


def _lines(land: int, nation: int, party: Party, more: int = 0) -> list[str]:
    """The map lines for one side. *more* sappers come under captains of their own, after the others."""
    out = [f"#land {land}", f"#owner {nation}", "#defence 0", f"#population {TAXPAYERS}"]
    for own in shared_out(party.squads) + _sapping(more):
        men: Counter = Counter()
        for s in own:
            men[s.kind] += s.count
        gifts = {GIFTS[need] for kind in men if (need := game_tables.kind(kind).needs_leader_for)}
        out += [f"#commander {CAPTAIN}", *sorted(gifts), *(f"#units {n} {kind}" for kind, n in men.items())]
    for m in party.mages:
        out += [f"#commander {m.kind}", *(f"#mag_{path} {n}" for path, n in m.learnt), *(f'#additem "{game_tables.item(i).name}"' for i in m.items)]
    return out


def _sapping(many: int) -> list[list[Squad]]:
    return shared_out([Squad(SAPPER, many)])[:-(-many // LEADS)]


def _line_up(orders, here: int, party: Party, to: int, more: int, scripts: dict, idle: set, gems: dict) -> bool:
    """Places and orders for one side, which goes *to* a land if there is one. False if somebody did not appear."""
    chiefs = sorted((c for c in orders.commanders if c.unit.province == here), key=lambda c: c.unit.number)
    heads = {c.unit.number for c in orders.commanders}
    free = sorted((u for u in orders.units.values() if u.province == here and u.owner == orders.nation and u.number not in heads), key=lambda u: u.number)
    riders = {u.number for u in free}
    captains, casters = [c for c in chiefs if c.unit.kind == CAPTAIN], [c for c in chiefs if c.unit.kind != CAPTAIN]
    lots = shared_out(party.squads)
    fighting, lots, whole = len(lots), lots + _sapping(more), True
    for i, (c, own) in enumerate(zip(captains, lots)):
        for place, s in enumerate(own):
            men = [u for u in free if u.kind == s.kind and u.rider not in riders][:s.count]
            whole &= len(men) == s.count or i >= fighting
            taken = {u.number for u in men}
            free = [u for u in free if u.number not in taken]
            orders.join(c, men + [u for u in orders.units.values() if u.rider in taken], place)
            orders.deploy(c, place, s.order, s.target, s.formation, s.x, s.y)
        orders.stand(c, "stay behind troops", "none", -order_codes.SQUAD_X, min(order_codes.SQUAD_Y, 4 * i - order_codes.SQUAD_Y))
        if i >= fighting:
            idle.add(c.unit.number)
    for m in party.mages:
        c = next((c for c in casters if c.unit.kind == m.kind), None)
        if c is None:
            return False
        casters.remove(c)
        scripts[c.unit.number], gems[c.unit.number] = m.script, m.gems
        orders.stand(c, "cast spells", "none", m.x, m.y)
        for path, n in m.gems:
            orders.body[c.at + GEMS_CARRIED + PATHS.index(path)] = n
    if to:
        for c in chiefs:
            orders.order(c, order_codes.MOVE, to)
    return whole and len(captains) >= len(lots)


def _told(b: Battle) -> Fought:
    heads, kinds = {c.unit.number for c in b.leaders}, {u.number: u.kind for u in b.units}
    men = {u.number for u in b.units if u.number not in heads and u.rider not in kinds}
    dead = {number for r in b.rounds for _, number, *_ in r.deaths} & men
    count = lambda some, side: Counter(kinds[n] for n in some if b.owner.get(n) == side)                 # noqa: E731
    return Fought(b, b.winner == LEFT, count(men, ATTACKER), count(men, DEFENDER), count(dead, ATTACKER), count(dead, DEFENDER),
                   Counter(name for r in b.rounds for _, name in r.spells))
