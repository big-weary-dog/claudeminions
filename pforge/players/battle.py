"""What happened in each battle of a hosted turn, from the log the game writes with ``-d``.

The log has every melee strike, volley and spell in order, and names each unit as it dies on
the line after whatever killed it. So kills can be credited exactly. The log does not say which
side a unit is on: with the player's turn file that is looked up, without it, it is worked out
from who hits whom. Dice, hit places and armour rolls are not in the log.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from math import log

from .orders import OrderError, armies

START = re.compile(r"\s*createvcr to-?\d+ lnr(\d+) .*?def(-?\d+) att(-?\d+)")
FIGHT = re.compile(r"\s*(-?\d+) vs (-?\d+) in lnr (\d+) \(castlemode (\d+)\)")
FIELD = re.compile(r"initbattle lnr(\d+) ")
WINNER = re.compile(r"_+ the winner is (-?\d+)")
HEALTH = re.compile(r"(left|right)player teamhp (-?\d+)(?:-\d+)? max (\d+) \(batround (\d+)\)")
STRIKE = re.compile(r"realbatmelee (.+?) strikes (.+) with (.+?) \(reach -?\d+\)")
SHOT = re.compile(r"shootforreal2: (.+?) at (.+), fired (\d+), delaypart")
CASTER = re.compile(r"\s*=+ (.+?) cast spell \(")
SPELL = re.compile(r"castspell: cnr-?\d+ spl-?\d+ \((.+)\) vis")
GONE = re.compile(r"expirebattleenches (.+) \(unr (\d+), hp (-?\d+), lnr (-?\d+)( \[-1,-1\])?")
CHECK = re.compile(r"morale: squad (-?\d+) \((.+)\) check")
BREAK = re.compile(r"morale: break")
ROUT = re.compile(r"Army rout \(\d+\) for (.+)")
UNIT = re.compile(r"([^:(]+?) \(unr (\d+), hp")
SCENERY = re.compile(r"(Shrub|Bush|Stone|Boulder|Tree|Stump)$")      # breakable things on the field fight for nobody
# For working out sides without a turn file: usual health of a soldier, weight of the round by round shape, and how
# clear the answer must be. Below that a side is left open: checked against games where the truth is known.
TYPICAL, SHAPE, SURE = 12, 1.0, 1.0
LEFT, RIGHT, UNSURE = "attacker", "defender", ""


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

    @property
    def sides(self) -> tuple[int, int]:
        return self.attacker, self.defender

    def deaths(self) -> Counter:
        return Counter(name for r in self.rounds for name, *_ in r.deaths if not SCENERY.search(name))

    def lost(self, side: str) -> int:
        return sum(n for name, n in self.deaths().items() if self.side.get(name) == side)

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
    names, out = names or {}, []
    battle, act, caster, squad, ids = None, ("", ""), "", "", {}
    seen: list[dict[int, str]] = []
    pair: tuple[int, int, int] | None = None
    for line in log.splitlines():
        if m := FIGHT.match(line):
            pair = int(m[1]), int(m[2]), int(m[3])
        elif m := FIELD.match(line):
            where = int(m[1])
            if battle is None or battle.province != where or battle.winner is not None or battle.rounds:
                if pair and pair[2] == where:
                    battle, ids = Battle(where, names.get(where, f"province {where}"), pair[0], pair[1]), {}
                    out.append(battle)
                    seen.append(ids)
        if battle is None or battle.winner is not None:
            continue
        if m := UNIT.search(line):
            ids[int(m[2])] = m[1].replace("expirebattleenches ", "").replace("defender: landowner ", "").strip()
        if m := HEALTH.match(line):
            side, number = LEFT if m[1] == "left" else RIGHT, int(m[4])
            if not battle.rounds or battle.rounds[-1].number != number:
                battle.rounds.append(Round(number))
                act = "", ""
            battle.rounds[-1].health[side] = int(m[2])
            battle.full_health[side] = int(m[3])
        elif m := WINNER.match(line):
            battle.winner = int(m[1])
        if not battle.rounds:
            continue
        now = battle.rounds[-1]
        if m := STRIKE.match(line):
            now.strikes[m[1], m[2], m[3]] += 1
            act = m[1], m[3]
        elif m := SHOT.match(line):
            if int(m[3]):                                       # a horse "shoots" along with its rider, but nothing
                now.shots[m[1], m[2]] += int(m[3])
                act = m[1], "missiles"
        elif m := CASTER.match(line):
            caster = m[1]
        elif m := SPELL.match(line):
            now.spells.append((caster, m[1]))
            act = caster, m[1]
        elif m := GONE.match(line):
            if int(m[3]) <= 0 and m[5]:
                now.deaths.append((m[1], int(m[2]), *act))
            elif int(m[4]) < 0:
                battle.fled[m[1]] += 1
        elif m := CHECK.match(line):
            squad = m[2]
        elif BREAK.match(line):
            now.broke.append(squad)
        elif (m := ROUT.match(line)) and not any(m[1] in r.routed for r in battle.rounds):
            now.routed.append(m[1])
    out, seen = zip(*[(b, i) for b, i in zip(out, seen) if b.rounds]) if any(b.rounds for b in out) else ((), ())
    lists = _muster(turn) if turn else []
    for b, ids in zip(out, seen):
        match = [units for units in lists if units[0] == b.province and {u.owner for u in units[1]} <= {*b.sides, 0}
                 and {u.owner for u in units[1]} & set(b.sides)]
        if len(match) == 1 and sum(x.province == b.province for x in out) == 1 and b.attacker != b.defender:
            _from_turn(b, ids, match[0], kinds)
        else:
            _guess(b)
    return list(out)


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
        name = kinds.get(u.kind, f"monster {u.kind}")
        if u.number in leaders:
            name = titles.get(leaders[u.number], f"{leaders[u.number]} the {name}" if u.kind in kinds else leaders[u.number])
        if side:
            b.start[side][name] += 1
    b.certain = True
    _guess(b)
    for side, other in ((LEFT, RIGHT), (RIGHT, LEFT)):
        for name in b.start[side]:
            b.side[name] = UNSURE if name in b.start[other] else side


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
