"""How the game itself lines up the independents of a land, and the same for garrisons that we put on a map.

The game gives each of their commanders one squad, side by side and close together, the commander a few squares behind it. That was read from the start
of the battles of 120 whole games: the rules in `post` are right for 3,900 of 3,948 squads, and in 97 of 100 for the order. But whoever comes out of a
map file stands anywhere, up to 19 squares off, with every commander in the middle at 0, 0. So a stage has to put them where they belong
(`line_up`), which it writes into the state of a game that it made itself and throws away. Whoever comes out of a map file also has no life to spare,
where a recruit of a type marked so has one at least: that is written there too (`spare_lives`). So is the experience of soldiers whom a fight wants
older or younger than the stage made them (`set_experience`). Nothing else may be changed like that.
"""
from __future__ import annotations

import random
import re
import struct
from collections import Counter
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from ..dominions import game_tables
from ..dominions.order_codes import BATTLE, FORMATIONS
from ..dominions.order_file import AFTER_NAME, END, KIND, MASK, OWNER, RIDER, SQUAD, SQUADS, UNIT
from ..dominions.special_orders import EXPERIENCE, FORMATION, PLACE_X, PLACE_Y, SQUAD_ORDER, STAND
from .unit_roles import LED_FROM_THE_FRONT

ACROSS = 6                              # a commander stands at most so far to either side, every place as often as the others
FRONT, BACK = 2, -3                     # how far forward a squad stands, the second if it has something to throw or shoot
BEHIND, FAR_BEHIND = -1, -6             # and its commander
AHEAD = 4                               # who leads Barbarians goes first (`unit_roles.LED_FROM_THE_FRONT`)
WARLIKE = ("Barbarian Chief", "Knight Commander")       # commanders who stay close even to those who shoot
ATTENDED = frozenset((240, 302, 312, 339, 3489))        # a Priest and four sorts of wizards have next to nobody with them
ATTENDANTS = 2
HEAD = 4                                # squads to a commander: of a fifth type under one commander the game puts nobody on the map
GUARD = 5                               # so few with discipline guard their commander
LIVES = 85                              # in a unit: how many lives it has to spare
LIST = re.compile(rb"(?s)(?=\xff\xff\xff\xff\0\0\0\0)")         # the list of units ends, and commander 0 follows


@dataclass(frozen=True)
class Post:
    chief: int                          # how far forward the commander stands
    squad: int
    order: str
    formation: str


def post(kind: int, count: int, chief: int) -> Post:
    """Where so many of a type stand under a *chief* of that type."""
    k = game_tables.kind(kind)
    far, rough = any(w.far for w in k.arsenal), "undisciplined" in k.abilities
    stand = AHEAD if kind in LED_FROM_THE_FRONT else FAR_BEHIND if far and game_tables.kind(chief).name not in WARLIKE else BEHIND
    order = "none" if rough else "guard commander" if count <= GUARD else "fly and attack" if k.flies else "fire" if far else "attack"
    return Post(stand, BACK if far else FRONT, order, "skirmish" if rough else "box")


def shared_out(chiefs: Sequence[int], troops: Iterable[tuple[int, int]], dice: random.Random) -> list[tuple[int, list[tuple[int, int]]]]:
    """Each chief with his squads of (type, number). Those who lead the same type have unlike numbers, as in games: of two, the larger squad has 60% of
    the men, often 70%. Even squads were harder to beat. The attended have only a few men: a type of `GUARD` or fewer if there are more types than
    other chiefs, or else `ATTENDANTS`. No attended one led more than `GUARD` in the games. Types left over go to the others as second squads, and with
    fewer soldiers than chiefs some chiefs have none. Only types that the others have no room for go to the attended, who then have no `ATTENDANTS`,
    so that nobody gets more than `HEAD`."""
    men: Counter = Counter()
    for kind, n in troops:
        men[kind] += n
    men = Counter(dict((+men).most_common()))
    plain = [(k, []) for k in chiefs if k not in ATTENDED]
    attended = [(k, []) for k in chiefs if k in ATTENDED]
    if not plain:
        plain, attended = attended, []
    for _, squads in attended:
        least = min(men, key=lambda k: men[k], default=0)
        if len(men) > len(plain) and men[least] <= GUARD:
            squads.append((least, men.pop(least)))
        elif len(men) <= HEAD * len(plain) and men and (some := min(ATTENDANTS, max(men.values()) // 2)):
            kind = max(men, key=lambda k: men[k])
            men[kind] -= some
            squads.append((kind, some))
    parts = dict.fromkeys(men, 1)
    while parts and sum(parts.values()) < len(plain):
        kind = max(men, key=lambda k: men[k] / parts[k])
        if parts[kind] == men[kind]:
            break
        parts[kind] += 1
    for i, squad in enumerate((kind, some) for kind, n in men.items() for some in _unlike(n, parts[kind], dice)):
        chief = plain[i % len(plain)] if i < HEAD * len(plain) else min(attended, key=lambda c: len(c[1]))
        chief[1].append(squad)
    return plain + attended


def _unlike(men: int, squads: int, dice: random.Random) -> list[int]:
    """So many men in so many squads, nobody left out and no squad empty."""
    weights = [dice.uniform(0.2, 1) for _ in range(squads)]
    ends = [round((men - squads) * sum(weights[:i]) / sum(weights)) + i for i in range(squads + 1)]
    return [b - a for a, b in zip(ends, ends[1:])]


def line_up(state: Path, lands: Collection[int], dice: random.Random) -> Counter:
    """Puts the independents of these *lands* where the game would have. *state* is the file with the whole game. Gives how many squads it placed in each."""
    data, placed = bytearray(state.read_bytes()), Counter()
    units, chiefs = _lists(bytes(data))
    men: dict[int, list[int]] = {}
    for at in units.values():
        squad = struct.unpack_from("<i", data, at + SQUAD)[0]
        if squad >= 0 and struct.unpack_from("<I", data, at + RIDER)[0] not in units:        # a horse is no man more
            men.setdefault(squad, []).append(struct.unpack_from("<h", data, at + KIND)[0])
    for spot in chiefs:
        at = units.get(struct.unpack_from("<I", data, spot)[0])
        if at is None or struct.unpack_from("<h", data, at + OWNER)[0] != 0:
            continue
        kind, _, land = struct.unpack_from("<3h", data, at + KIND)
        if land not in lands:
            continue
        y = dice.randint(-ACROSS, ACROSS)
        for i, squad in enumerate(struct.unpack_from("<5i", data, spot + SQUADS)):
            if not (some := men.get(squad)):
                continue
            here = post(max(set(some), key=some.count), len(some), kind)
            for field, value in ((PLACE_X, here.squad), (PLACE_Y, y), (SQUAD_ORDER, BATTLE[here.order]), (FORMATION, FORMATIONS[here.formation])):
                struct.pack_into("b", data, spot + field + i, value)
            if not i:
                struct.pack_into("2b", data, spot + STAND, here.chief, y)
            placed[land] += 1
    state.write_bytes(bytes(data))
    return placed


def spare_lives(state: Path) -> None:
    """One life to spare for all in *state* whose type has that (`Kind.stands_up`) and who have none. One is the least that a recruit has,
    and what the forecast counts."""
    data = bytearray(state.read_bytes())
    for at in _lists(bytes(data))[0].values():
        kind = struct.unpack_from("<h", data, at + KIND)[0]
        if kind > 0 and game_tables.kind(kind).stands_up and not data[at + LIVES]:
            data[at + LIVES] = 1
    state.write_bytes(bytes(data))


def set_experience(state: Path, of: Mapping[tuple[int, int], int | Mapping[int, int]]) -> None:
    """Gives the units of a (land, owner) in *state* this much experience, commanders too: one number for all of them, or by type, and then other types
    keep what they have."""
    data = bytearray(state.read_bytes())
    for at in _lists(bytes(data))[0].values():
        kind, _, land = struct.unpack_from("<3h", data, at + KIND)
        side = of.get((land, struct.unpack_from("<h", data, at + OWNER)[0]))
        if kind > 0 and side is not None and (value := side if isinstance(side, int) else side.get(kind)) is not None:
            struct.pack_into("<h", data, at + EXPERIENCE, value)
    state.write_bytes(bytes(data))


def _lists(data: bytes) -> tuple[dict[int, int], list[int]]:
    """Unit number -> where its record is, and where the fields of each commander after the name start. Those who are gone keep an empty record."""
    for m in LIST.finditer(data):
        chiefs, at = _chiefs(data, m.start() + len(END)), m.start() - UNIT
        if not chiefs:
            continue
        units: dict[int, int] = {}
        last = 1 << 32
        while at > 0 and (number := struct.unpack_from("<I", data, at)[0]) < last:
            units[number] = at
            last, at = number, at - UNIT
        if sum(struct.unpack_from("<I", data, spot)[0] in units for spot in chiefs) > 1:
            return units, chiefs
    raise ValueError("The units and commanders could not be found, so nothing was changed.")


def _chiefs(data: bytes, at: int) -> list[int]:
    """The commander list that starts here, numbered from 0 without a gap, or nothing. The dead may have lost their name."""
    out: list[int] = []
    while data[at:at + 4] != END:
        stop = data.find(MASK, at + 4, at + 80)
        if stop < 0 or struct.unpack_from("<i", data, at)[0] != len(out) or stop + 1 + AFTER_NAME > len(data):
            return []
        out.append(stop + 1)
        at = stop + 1 + AFTER_NAME
    return out
