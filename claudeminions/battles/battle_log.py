"""What happened in each battle of a hosted turn, from the log the game writes with ``-d``.

The log has every melee strike, volley and spell in order, and names each unit as it dies soon
after whatever killed it. So most kills can be credited. The exceptions are those trampled: other
blows come in between, and a death after a blow at somebody else counts for whoever trampled such a
soldier in that round. In three staged battles that found 172 of 208 who were trampled, and took none of
248 others for one. battle_ledger.py knows every kill, where the blows were recorded. Every round it goes through
the squads of one player and then of the other, which tells the sides apart, and it gives the size
of every squad, so the local guard is known to a man. With the player's turn file each single unit
is known too. Dice, hit places and armour rolls are not in the log.
"""
from __future__ import annotations

import copy
import re
import struct
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from functools import lru_cache
from math import log

from ..dominions import game_tables
from ..dominions.order_file import OrderError, armies

START = re.compile(r"\s*createvcr to-?\d+ lnr(\d+) .*?def(-?\d+) att(-?\d+)")
FIGHT = re.compile(r"\s*(-?\d+) vs (-?\d+) in lnr (\d+) \(castlemode (\d+)\)")
FIELD = re.compile(r"initbattle lnr(\d+) ")
WINNER = re.compile(r"_+ the winner is (-?\d+)")
HEALTH = re.compile(r"(left|right)player teamhp (-?\d+)(?:-\d+)? max (\d+) \(batround (\d+)\)")
STRIKE = re.compile(r"realbatmelee (.+?) strikes (.+) with (.+?) \(reach -?\d+\)")
SHOT = re.compile(r"shootforreal2: (.+?) at (.+), fired (\d+), delaypart")
CASTER = re.compile(r"\s*=+ (.+?) cast spell \(")
SPELL = re.compile(r"castspell: cnr-?\d+ spl-?\d+ \((.+)\) vis")
TRAMPLE = re.compile(r"(.+?) trampling square with (.+) \(-?\d+,-?\d+\)")  # the rider, not the beast
GONE = re.compile(r"expirebattleenches (.+) \(unr (\d+), hp (-?\d+), lnr (-?\d+)( \[-1,-1\])?")
CHECK = re.compile(r"morale: squad (-?\d+) \((.+)\) check")
BREAK = re.compile(r"morale: break")
ROUT = re.compile(r"Army rout \(\d+\) for (.+)")
PLAYER = re.compile(r"ensuregoodorders p(\d+)")                          # whose squads the next lines are about
TOLD = re.compile(r"Get an order for (.+), ord ")
SQUAD_TOLD = re.compile(r"receiveorder (.+)")                           # only soldiers, not commanders
SQUAD = re.compile(r"Create squad size for (\d+) \(=(\d+)\)")
TICK = re.compile(r"Saving checksum (\d+) ")
BACK = re.compile(r"broken unit: (.+) \(unr (\d+), hp")                 # ran, but lives
THING = re.compile(r"destroying (.+) at -?\d+,-?\d+")                  # bushes and such fight for nobody
UNIT = re.compile(r"(?:eff_ben \S+ on )?([^:(]+?) \(unr (\d+), hp")
SCENERY = re.compile(r"(Shrub|Bush|Stone|Boulder|Tree|Stump)$")      # breakable things on the field fight for nobody
# For working out sides without a turn file: usual health of a soldier, weight of the round by round shape, and how
# clear the answer must be. Below that a side is left open: checked against games where the truth is known.
TYPICAL, SHAPE, SURE = 12, 1.0, 1.0
LEFT, RIGHT, UNSURE = "attacker", "defender", ""
TRAMPLING = "Trampling"                 # with what a trampler kills


@dataclass
class Round:
    number: int
    health: dict[str, int] = field(default_factory=dict)            # at its start
    strikes: Counter = field(default_factory=Counter)               # (who, whom, weapon)
    shots: Counter = field(default_factory=Counter)                 # (who, whom)
    spells: list[tuple[str, str]] = field(default_factory=list)     # (caster, spell)
    deaths: list[tuple[str, int, str, str]] = field(default_factory=list)   # (type, unit number, killer, with what)
    broke: list[str] = field(default_factory=list)
    routed: list[str] = field(default_factory=list)


@dataclass
class Battle:
    province: int
    place: str
    attacker: int
    defender: int
    winner: int | None = None
    full_health: dict[str, int] = field(default_factory=dict)
    rounds: list[Round] = field(default_factory=list)
    fled: Counter = field(default_factory=Counter)
    side: dict[str, str] = field(default_factory=dict)              # unit type -> attacker, defender or "" when unsure
    start: dict[str, Counter] = field(default_factory=dict)         # only with a turn file: side -> type -> number
    certain: bool = False                                           # sides and numbers come from the turn file
    guards: Counter = field(default_factory=Counter)                # the province's own defence, by type
    told: dict[str, set] = field(default_factory=dict)              # unit type -> the sides that gave it orders
    owner: dict[int, str] = field(default_factory=dict)             # unit number -> side
    ran: Counter = field(default_factory=Counter)                   # (type, side) of those who ran and lived
    units: list = field(default_factory=list, repr=False)           # as in the turn file
    leaders: list = field(default_factory=list, repr=False)
    squads: list = field(default_factory=list, repr=False)          # (number, size) in the order they were set up
    lines: list = field(default_factory=list, repr=False)           # its part of the log
    places: dict[int, tuple] = field(default_factory=dict)    # squad number -> how far forward and across to stand, order, formation
    stands: dict[int, tuple] = field(default_factory=dict)    # commander number -> how far forward and across
    runaways: set = field(default_factory=set, repr=False)          # numbers of the units who ran and lived
    recorded: list | None = field(default=None, repr=False)         # what battle_recorder.py saw of it
    blows: dict | None = field(default=None, repr=False)            # its part of battle_recorder.Blows

    @property
    def sides(self) -> tuple[int, int]:
        return self.attacker, self.defender

    def deaths(self) -> Counter:
        return Counter(name for r in self.rounds for name, *_ in r.deaths if not SCENERY.search(name))

    def whose(self, name: str, number: int = 0) -> str:
        """The side of one unit. Both sides can have the same type, so its number counts first."""
        if number in self.owner:
            return self.owner[number]
        if name in self.guards:
            return RIGHT
        told = self.told.get(name, ())
        return next(iter(told)) if len(told) == 1 else self.side.get(name, UNSURE)

    def fallen(self) -> Counter:
        """(type, side) -> how many died."""
        return Counter((name, self.whose(name, n)) for r in self.rounds for name, n, *_ in r.deaths if not SCENERY.search(name))

    def lost(self, side: str) -> int:
        return sum(n for (_, whose), n in self.fallen().items() if whose == side)

    def kills(self) -> Counter:
        """(killer, with what, victim) -> how many."""
        return Counter((who, how, name) for r in self.rounds for name, _, who, how in r.deaths
                       if not SCENERY.search(name))


def read_battles(log: str, names: dict[int, str] | None = None, turn: bytes | None = None,
                 kinds: dict[int, str] | None = None) -> list[Battle]:
    """Every battle in a hosting log.

    *names* are the provinces'; *turn* is the turn file the same hosting wrote. Pass the same
    *kinds* dictionary for every turn of a game: it collects the names of monster types.
    """
    kinds = {} if kinds is None else kinds
    out, seen = copy.deepcopy(_follow(log))
    for b in out:
        b.place = (names or {}).get(b.province, f"province {b.province}")
    lists = _muster(turn) if turn else []
    for b, ids in zip(out, seen):
        match = [units for units in lists if units[0] == b.province and {u.owner for u in units[1]} <= {*b.sides, 0}
                 and {u.owner for u in units[1]} & set(b.sides)]
        if len(match) > 1:                                      # two battles in this land: the list with both sides of this one
            match = [units for units in match if {u.owner for u in units[1]} >= set(b.sides)]
        twins = sum(x.province == b.province and {*x.sides} == {*b.sides} for x in out) > 1
        if twins and len(match) > 1:                            # they fought twice, as when a fort is relieved in the month of a storm: whoever is in the log
            there = [len(ids.keys() & {u.number for u in units[1]}) for units in match]
            match = [units for units, n in zip(match, there) if n == max(there)]
            twins = len(match) != 1 or not max(there)
        b.guards = _guards(b, match[0] if len(match) == 1 else None)
        if len(match) == 1 and not twins and b.attacker != b.defender:
            _from_turn(b, ids, match[0], kinds)
            b.places, b.stands = _deployed(turn, b.leaders)
        else:
            _guess(b)
            b.start = {RIGHT: b.guards.copy(), LEFT: Counter()} if b.guards else {}
        for name, told in b.told.items():
            if len(told) == 1:
                b.side[name] = next(iter(told))
        ran, b.ran = b.ran, Counter()
        for (name, number), n in ran.items():
            b.ran[name, b.whose(name, number)] += n
    return out


@lru_cache(1)                                                   # a month is read once for each nation that is played
def _follow(log: str) -> tuple[list[Battle], list[dict[int, str]]]:
    """What the log alone tells: the battles, and the unit numbers seen in each."""
    out: list[Battle] = []
    battle, act, caster, squad, ids = None, ("", ""), "", "", {}
    aimed, trodden = None, {}                                   # whom the last blow was meant for, if it was for one; and type -> who trampled one this round
    seen: list[dict[int, str]] = []
    pair: tuple[int, int, int] | None = None
    now_for, ran, lines, began = UNSURE, set(), log.splitlines(), 0
    things = {m[1] for line in lines if (m := THING.match(line))}
    for at, line in enumerate(lines):
        if m := FIGHT.match(line):
            pair = int(m[1]), int(m[2]), int(m[3])
        elif m := FIELD.match(line):
            where = int(m[1])
            if battle is None or battle.province != where or battle.winner is not None or battle.rounds:
                if pair and pair[2] == where:
                    battle, ids = Battle(where, "", pair[0], pair[1]), {}
                    now_for, ran, began = UNSURE, set(), max(0, at - 6)
                    out.append(battle)
                    seen.append(ids)
        if battle is None:
            continue
        if battle.winner is not None:                           # the last to be named are those who ran
            if (m := BACK.match(line)) and int(m[2]) not in ran:
                ran.add(int(m[2]))
                battle.ran[m[1], int(m[2])] += 1
                battle.runaways.add(int(m[2]))
            continue
        if m := PLAYER.match(line):
            now_for = {battle.attacker: LEFT, battle.defender: RIGHT}.get(int(m[1]), UNSURE) if battle.attacker != battle.defender else UNSURE
        elif (m := TOLD.match(line)) and now_for:
            battle.told.setdefault(m[1], set()).add(now_for)
        elif m := SQUAD.match(line):
            battle.squads.append((int(m[1]), int(m[2])))
        if "(unr " in line and (m := UNIT.search(line)):        # the pattern alone is slow on lines without one
            ids[int(m[2])] = m[1].replace("expirebattleenches ", "").replace("defender: landowner ", "").split(" -> ")[-1].strip()
        if m := HEALTH.match(line):
            side, number = LEFT if m[1] == "left" else RIGHT, int(m[4])
            if not battle.rounds or battle.rounds[-1].number != number:
                battle.rounds.append(Round(number))
                act, aimed, trodden = ("", ""), None, {}
            battle.rounds[-1].health[side] = int(m[2])
            battle.full_health[side] = int(m[3])
        elif m := WINNER.match(line):
            battle.winner = int(m[1])
            battle.lines = lines[began:at]
        if not battle.rounds:
            continue
        now = battle.rounds[-1]
        if m := STRIKE.match(line):
            now.strikes[m[1], m[2], m[3]] += 1
            act, aimed = (m[1], m[3]), m[2]
        elif m := TRAMPLE.match(line):
            act, aimed = (m[1], TRAMPLING), m[2]
            trodden[m[2]] = m[1]
        elif m := SHOT.match(line):
            if int(m[3]):                                       # a horse "shoots" along with its rider, but nothing
                now.shots[m[1], m[2]] += int(m[3])
                act, aimed = (m[1], "missiles"), None
        elif m := CASTER.match(line):
            caster = m[1]
        elif m := SPELL.match(line):
            now.spells.append((caster, m[1]))
            act, aimed = (caster, m[1]), None
        elif m := GONE.match(line):
            if m[1] in things:
                continue
            if int(m[3]) <= 0 and m[5]:
                other = aimed is not None and aimed != m[1] and m[1] in trodden
                now.deaths.append((m[1], int(m[2]), *((trodden[m[1]], TRAMPLING) if other else act)))
            elif int(m[4]) < 0:
                battle.fled[m[1]] += 1
        elif m := CHECK.match(line):
            squad = m[2]
        elif BREAK.match(line):
            now.broke.append(squad)
        elif (m := ROUT.match(line)) and not any(m[1] in r.routed for r in battle.rounds):
            now.routed.append(m[1])
    fought = [(b, i) for b, i in zip(out, seen) if b.rounds]
    return [b for b, _ in fought], [i for _, i in fought]


def called(kind: int, kinds: dict[int, str] | None = None) -> str:
    """A unit type's name: as this game's log has it, else from the game's own table."""
    if kinds and kind in kinds:
        return kinds[kind]
    try:
        return game_tables.kind(kind).name or f"monster {kind}"
    except (LookupError, OSError, ValueError, game_tables.struct.error):
        return f"monster {kind}"


def first_orders(b: Battle, side: str) -> tuple[list[str], list[str]]:
    """The soldiers' types, squad by squad as they were set up, and the names of the commanders of one side."""
    number, now, squads, all_told = b.attacker if side == LEFT else b.defender, UNSURE, [], []
    for line in b.lines:
        if TICK.match(line):
            if TICK.match(line)[1] == "1" and side == RIGHT or TICK.match(line)[1] == "2":
                break
        elif m := PLAYER.match(line):
            now = int(m[1]) == number
        elif now is True and (m := SQUAD_TOLD.match(line)):
            squads.append(m[1])
        elif now is True and (m := TOLD.match(line)):
            all_told.append(m[1])
    return squads, [n for n in dict.fromkeys(all_told) if n not in squads]


def _listed(lines: list[str]) -> list[tuple[int, int]]:
    """The first types of the province defence, as the log lists them: (type, how many there are at this level)."""
    level, out = 0, []
    for line in lines[:400]:
        if m := re.search(r"crvcr: put land .*pd (\d+)", line):
            level = int(m[1])
        elif line.startswith("autodef: whatPD"):
            out = [(int(k), int(n)) for k, n in re.findall(r"\(-?\d+ (\d+) (\d+)\)", line) if int(k)]
    return [(k, n * level // 10) for k, n in out]


def _guards(b: Battle, muster: tuple | None) -> Counter:
    """The province defence. Its squads are not in any turn file, but the log has the size of each and, in the same order, its type."""
    _, units, coms = muster or (0, [], [])
    which = {b.attacker: LEFT, b.defender: RIGHT}
    ours = {u.squad: which.get(u.owner, RIGHT) for u in units if u.squad >= 0}
    names, heads = first_orders(b, RIGHT)
    if not muster or b.attacker == b.defender:
        return Counter()
    squads = [(n, size) for n, size in b.squads if ours.get(n) != LEFT]
    loose = Counter(u.owner for u in units if u.squad < 0 and u.number not in {c.unit.number for c in coms})
    out: Counter = Counter()
    if len(squads) == len(names):
        for (n, size), name in zip(squads, names):
            if n not in ours and loose[b.defender] != size:         # a garrison of its own is one squad without a number
                out[name] += size
    else:                                                       # then what the game lists: so many of each type for ten points of defence
        rest = Counter(size for n, size in squads if n not in ours)
        for kind, size in _listed(b.lines):
            if size and rest[size]:
                rest[size] -= 1
                out[called(kind)] += size
    if out:
        known = {c.name for c in coms}
        out.update({h: 1 for h in heads if h.split(" the ")[0] not in known})
    return out



def _muster(turn: bytes) -> list:
    try:
        lists = armies(turn[:-2])[1:]
    except OrderError:
        return []
    return [(Counter(u.province for u in units).most_common(1)[0][0], units, coms) for units, coms in lists]


def _from_turn(b: Battle, ids: dict[int, str], muster: tuple, kinds: dict[int, str]) -> None:
    """Sides and starting numbers from the turn file's own list of who took part."""
    _, units, coms = muster
    which = {b.attacker: LEFT, b.defender: RIGHT}
    leaders = {c.unit.number: c.name for c in coms}
    titles = {t.split(" the ")[0]: t for t in [*ids.values(), *(x for r in b.rounds for x, _ in r.spells)] if " the " in t}
    learned: dict[int, Counter] = defaultdict(Counter)
    for u in units:
        if u.number in ids and u.number not in leaders:
            learned[u.kind][ids[u.number]] += 1
        elif u.number in leaders and leaders[u.number] in titles:
            learned[u.kind][titles[leaders[u.number]].split(" the ", 1)[1]] += 1
    kinds.update({k: c.most_common(1)[0][0] for k, c in learned.items()})
    b.start = {LEFT: Counter(), RIGHT: Counter()}
    for u in units:
        side = which.get(u.owner, RIGHT if 0 in b.sides else UNSURE)
        name = called(u.kind, kinds)
        b.owner[u.number] = side
        if u.number in leaders:
            name = titles.get(leaders[u.number], f"{leaders[u.number]} the {name}")
        if side:
            b.start[side][name] += 1
    b.start[RIGHT].update(b.guards)
    b.units, b.leaders, b.certain = units, coms, True
    _guess(b)
    for side, other in ((LEFT, RIGHT), (RIGHT, LEFT)):
        for name in b.start[side]:
            b.side[name] = UNSURE if name in b.start[other] else side


def _deployed(turn: bytes, leaders: list) -> tuple[dict, dict]:
    """Where both armies were told to line up: squad number -> (forward, across, order, formation), and the first two by commander number."""
    from ..dominions.special_orders import FORMATION, PLACE_X, PLACE_Y, SQUAD_ORDER, SQUADS, STAND
    squads, stands = {}, {}
    for c in leaders:
        for i, number in enumerate(struct.unpack_from("<5i", turn, c.at + SQUADS)):
            if number >= 0:
                squads[number] = tuple(struct.unpack_from("b", turn, c.at + at + i)[0] for at in (PLACE_X, PLACE_Y, SQUAD_ORDER, FORMATION))
        stands[c.number] = struct.unpack_from("2b", turn, c.at + STAND)
    return squads, stands


def _alike(a: list[float], b: list[float]) -> float:
    """How closely two rows of numbers rise and fall together: 1 for the same shape, 0 for nothing in common."""
    size = (sum(x * x for x in a) * sum(x * x for x in b)) ** 0.5
    return sum(x * y for x, y in zip(a, b)) / size if size else 0.0


def _guess(b: Battle) -> None:
    """Units that strike or shoot each other are on opposite sides; health lost says which side is which."""
    foes: dict[str, Counter] = defaultdict(Counter)
    for r in b.rounds:
        for (who, whom, *_), n in [*r.strikes.items(), *r.shots.items()]:
            if who != whom:                                     # stray arrows hit friends, so strikes count for more
                foes[who][whom] += n
                foes[whom][who] += n
    colour: dict[str, int] = {}
    group: dict[str, int] = {}
    for first in sorted(foes, key=lambda n: -sum(foes[n].values())):
        if first in colour:
            continue
        colour[first], group[first], todo = 0, len(set(group.values())), [first]
        while todo:
            name = todo.pop(0)
            for other, _ in foes[name].most_common():
                if other not in colour:
                    colour[other], group[other] = 1 - colour[name], group[name]
                    todo.append(other)
    clash = {n for n in foes for m in foes[n] if colour[n] == colour[m]}
    # Which colour is the attacker? A side's deaths should fit its loss of health, both in size and in how they
    # rise and fall from round to round. Lean above zero: colour 0 is the attacker.
    lean: Counter = Counter()
    pairs = list(zip(b.rounds, b.rounds[1:]))
    fall = {s: [max(0, r.health[s] - n.health[s]) if s in r.health and s in n.health else 0 for r, n in pairs]
            for s in (LEFT, RIGHT)}
    for g in set(group.values()):
        for c, sign in ((0, 1), (1, -1)):
            died = [sum(n in colour and n not in clash and group[n] == g and colour[n] == c for n, *_ in r.deaths)
                    for r, _ in pairs]
            size = {s: abs(log((TYPICAL * sum(died) + 20) / (sum(fall[s]) + 20))) for s in fall}
            lean[g] += sign * (SHAPE * (_alike(died, fall[LEFT]) - _alike(died, fall[RIGHT])) + size[RIGHT] - size[LEFT])
    for name in foes:
        tilt = lean[group[name]]
        if name in clash or abs(tilt) <= SURE:
            b.side[name] = UNSURE
        else:
            b.side[name] = LEFT if (colour[name] == 0) == (tilt > 0) else RIGHT


def report(b: Battle, nations: dict[int, str] | None = None, rounds: bool = True) -> str:
    """The battle in words, for people."""
    def called(n: int | None) -> str:
        return (nations or {}).get(n, "independents" if n == 0 else f"nation {n}") if n is not None else "nobody"

    def tell(counts: Counter, most: int = 12) -> str:
        parts = [f"{n} {name}" for name, n in counts.most_common(most)]
        return ", ".join(parts) + (f" and {len(counts) - most} more kinds" if len(counts) > most else "")

    who = {LEFT: called(b.attacker), RIGHT: called(b.defender)}
    out = [f"{b.place}: {who[LEFT]} attacks {who[RIGHT]}. {called(b.winner).capitalize() if b.winner == 0 else called(b.winner)} won"
           f" after {len(b.rounds)} rounds."]
    dead = b.deaths()
    for side in (LEFT, RIGHT):
        lost = Counter({n: k for n, k in dead.items() if b.side.get(n) == side})
        line = f"  {who[side]} ({side}), {b.full_health.get(side, 0)} health"
        if b.start:
            line += f", {n} units: {tell(b.start[side])}" if (n := sum(b.start[side].values())) else ", province defence only"
        out.append(line + f". Lost {sum(lost.values())}" + (f": {tell(lost)}." if lost else "."))
    other = Counter({n: k for n, k in dead.items() if not b.side.get(n)})
    if other:
        out.append(f"  Died, side unclear: {tell(other)}.")
    if b.fled:
        out.append(f"  Left the field alive: {tell(b.fled)}.")
    if kills := b.kills():
        out.append("  Kills:")
        out += [f"    {n:3} {victim} by {killer or 'unknown'}" + (f" with {how}" if how else "")
                for (killer, how, victim), n in kills.most_common(12)]
    strikes, shots = Counter(), Counter()
    for r in b.rounds:
        strikes.update(r.strikes)
        shots.update(r.shots)
    if strikes:
        out.append("  Strikes: " + "; ".join(f"{a} on {v} with {w} {n}" for (a, v, w), n in strikes.most_common(10)) + ".")
    if shots:
        out.append("  Shots: " + "; ".join(f"{a} at {v} {n}" for (a, v), n in shots.most_common(8)) + ".")
    if rounds:
        out.append("  Round by round:")
        for r in b.rounds:
            bits = [f"{sum(r.strikes.values())} strikes"] if r.strikes else []
            bits += [f"{sum(r.shots.values())} shots"] if r.shots else []
            bits += [f"{caster} casts {spell}" + (f" x{n}" if n > 1 else "") for (caster, spell), n in Counter(r.spells).items()]
            bits += [f"dead: {tell(dead)}"] if (dead := Counter(n for n, *_ in r.deaths if not SCENERY.search(n))) else []
            bits += [f"{n} squad breaks" + (f" x{k}" if k > 1 else "") for n, k in Counter(r.broke).items()]
            bits += [f"{n}'s army routs" for n in r.routed]
            if bits:
                left, right = (r.health.get(s, "?") for s in (LEFT, RIGHT))
                out.append(f"    {r.number:2}  health {left} to {right}: {'; '.join(bits)}")
    return "\n".join(out)
