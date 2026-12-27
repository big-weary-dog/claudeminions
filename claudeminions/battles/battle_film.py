"""A battle as a film: every step, blow and fall, for a page to draw.

A saved battle is the two armies and a seed, and the game's own replay fights it again. But it tells a lot while it hosts: who strikes whom,
who breaks and who dies, whom each squad goes for, and where every volley and spell comes down. The turn file has where both armies were told
to line up. This reads all of that, and walked_battle.py plays it through by the game's rules. So who, what and when are the game's; the line-up and
the march are by its own rules; and the squares in a melee are a way that it could have gone. film_checker.py checks that they are.
"""
from __future__ import annotations

import re
from base64 import b64encode
from collections import Counter, defaultdict
from functools import lru_cache
from zlib import compress

import numpy as np

from ..ai_wars.game_log import FIRST_NATION
from ..dominions import game_tables
from .battle_lines import ATTACK, FIRE, HOLD, LONG, STEP, TOLD, WIDE, deploy
from .battle_log import (
    BREAK, CASTER, CHECK, GONE, HEALTH, LEFT, PLAYER, RIGHT, ROUT, SCENERY, SHOT, SPELL, STRIKE, THING, TICK, Battle, called,
    first_orders)
from .walked_battle import CLOCK, MOMENT, Act, Walked, walk

STANDS = {LEFT: 24, RIGHT: 76}          # the middle of each side's own ground
CLOSEST = re.compile(r"Closest enemy \(for (.+), w -?\d+\) = (.+), dist (\d+),")
GROUP = re.compile(r"putgrouporder (\d+) (-?\d+) (-?\d+) (\d+)")
LANDS = re.compile(r"calcblastarea hb -?\d+, aoe (\d+), xy (-?\d+),(-?\d+)")
LARGE = 20_000                          # soldiers times moments: a battle this large is played only once
TRIES = 3                               # the starting delays are not known: play it this often and keep the one that fits the log best
RANGE = 28                              # how near a squad goes to shoot when nothing tells
LUCK = 1                                # the game adds 0, 1 or 2 to every distance
SQUARE = re.compile(r"\(unr (\d+), hp -?\d+, lnr -?\d+ \[(\d+),(\d+)\]\)")
NEARER = re.compile(r"advclose (.+) dist (\d+)  \(d (\d+)\)")
RUNS = 50                               # the game counts a foe who runs away as this much farther off, so that others are gone for first
CAST = re.compile(r"castspell: cnr-?\d+ spl(\d+) \(.+\) vis-?\d+ x(-?\d+) y(-?\d+) spldmg(-?\d+)")
CALLS, WAKES = {1, 43, 166}, 166         # effects of spells that bring creatures; one wakes whatever grows there
MOST, NEVER = 40, 10 ** 8               # creatures by one spell, and a time that never comes
CARRY = 12                              # how many lines after a spell its place can come


def film(b: Battle) -> dict | None:
    """The whole battle, or nothing when it cannot be told who took part. A recorded one is played as it was."""
    if not b.certain or not b.lines:
        return None
    if b.recorded:
        from .recorded_film import replay                              # which is made of parts of this module
        if (told := replay(b, b.recorded)):
            return told
    f = _Film(b)
    if {s["side"] for s in f.squads} != {LEFT, RIGHT}:          # an army that the turn file does not have
        return None
    return f.run()


class _Film:
    def __init__(self, b: Battle):
        self.b, self.squads, self.men, self.by_number, self.moments, self.gaps, self.pairs = b, [], [], {}, [], [], []
        self.cast, self.at_unit, self.spare = {}, {}, defaultdict(list)
        self.told, self.nearer = [], []
        self.casts, self.comes, self.mounts = [], {}, {}
        self._line_up()

    # who stands where

    def _kind(self, name: str, kind: int = 0) -> int:
        """A place in the list of types that the page draws from."""
        plain = _plain_name(name)
        kind = kind or next((k.number for k in _named(plain)), 0)
        return self.cast.setdefault((plain, kind), len(self.cast))

    def _squad(self, side: str, number: int, men: list[tuple[str, int, int]], x: float, y: float, chief: str = "", guard: bool = False,
               told: int = 1, formation: int = 0) -> None:
        i = len(self.squads)
        counts = Counter(name for name, *_ in men)
        self.squads.append({"side": side, "number": number, "x": x, "y": y, "names": set(counts), "alive": len(men), "chief": chief,
                            "guard": guard, "told": told, "formation": formation, "speed": min((_speed(k) for _, k, _ in men if k), default=12),
                            "title": chief or ", ".join(f"{n} {name}" for name, n in counts.most_common(3)), "broke": None, "half": 0.5 + 0.28 * len(men) ** 0.5})
        for name, kind, unit in men:
            if unit:
                self.at_unit[unit] = len(self.men)
            else:
                self.spare[name].append(len(self.men))          # guards have numbers too, but only the dead ones are told
            self.men.append([i, self._kind(name, kind)])
        self.by_number.setdefault(number, i)

    def _line_up(self) -> None:
        b, heads = self.b, {c.unit.number: c for c in self.b.leaders}
        groups: dict[tuple, list] = defaultdict(list)
        ridden = {}                                             # horse and rider are two units to the game, and one soldier to look at
        for u in b.units:
            if u.kind and (mount := game_tables.kind(u.kind).rides):
                ridden[b.owner.get(u.number), mount.number] = called(u.kind, None)
        for u in sorted(b.units, key=lambda u: u.number):
            if rider := ridden.get((b.owner.get(u.number), u.kind)):
                self.mounts[called(u.kind, None)] = rider
                continue
            if u.number not in heads and (side := b.owner.get(u.number)):
                groups[side, u.squad].append((called(u.kind, None), u.kind, u.number))        # by number: so they line up
        rows: dict[str, list] = {LEFT: [], RIGHT: []}
        for (side, number), men in groups.items():
            rows[side].append((number, men, "", False))
        guards = [(n, s) for n, s in b.squads if (LEFT, n) not in groups and (RIGHT, n) not in groups]
        names, chiefs = first_orders(b, RIGHT)
        todo = b.guards.copy()
        for name in names:
            size = next((s for n, s in guards if 0 < s <= todo[name]), 0)
            if size:
                number = next(n for n, s in guards if s == size)
                guards.remove((number, size))
                todo[name] -= size
                rows[RIGHT].append((number, [(name, 0, 0)] * size, "", True))
        for c in b.leaders:
            if side := b.owner.get(c.unit.number):
                name = next((t for t in b.start.get(side, {}) if t.split(" the ")[0] == c.name and " the " in t), c.name)
                rows[side].append((-c.number - 1, [(name, c.unit.kind, c.unit.number)], name, False))
        for name in chiefs:
            if name in b.guards:
                rows[RIGHT].append((0, [(name, 0, 0)], name, True))
        for side, all_of in rows.items():
            sign = 1 if side == LEFT else -1
            troops = sorted((r for r in all_of if not r[2]), key=lambda r: r[1][0][2])
            lead = [r for r in all_of if r[2]]
            for i, (number, men, chief, guard) in enumerate(troops):            # where they were told to stand, else the largest in the middle
                told, formation = 2 if _shoots(men[0][1] or self._number(men[0][0])) else 1, 0
                if number in b.places:
                    x, y, told, formation = b.places[number]
                elif guard:                                                     # the province's own defence: all in the middle, in boxes
                    x, y = 2, 0
                else:
                    shoots = told == 2
                    x, y = 4 - 5 * (i // 5) - (6 if shoots else 0), (i % 5 + 1) // 2 * (1 if i % 2 else -1) * 8.5
                self._squad(side, number, men, STANDS[side] + sign * x, WIDE // 2 + y, chief, guard, told, formation)
            for number, men, chief, guard in lead:              # those told to stand on one spot share it
                x, y = b.stands.get(-number - 1, (0, 0))
                self._squad(side, number, men, STANDS[side] + sign * x, WIDE // 2 + y, chief, guard)

    @staticmethod
    def _number(name: str) -> int:
        return next((k.number for k in _named(name)), 0)

    # what the log tells

    def _read(self) -> None:
        """Everything that happens, by moment, still with the names that the log uses."""
        t, now, hands, side_now, spell, reading, checked = 0, self._blank(0), {}, None, None, None, 0
        asker, recent = {}, {}
        for at, line in enumerate(self.b.lines):
            for unit, x, y in SQUARE.findall(line):
                if int(unit) in self.at_unit:
                    self.told.append((t, self.at_unit[int(unit)], int(x) + 0.5, int(y) + 0.5))
            if TICK.match(line):
                self.moments.append(now)
                now, reading, t = self._blank(now["round"]), None, t + 1
            elif m := HEALTH.match(line):
                now["round"] = int(m[4])
            elif m := PLAYER.match(line):
                side_now = LEFT if int(m[1]) == self.b.attacker else RIGHT
            elif m := CLOSEST.match(line):
                reading = m[1], int(m[3])
            elif m := GROUP.match(line):
                foe, who = self.by_number.get(int(m[4])), self.at_unit.get(int(m[1]))
                one = self.men[who][0] if who is not None else asker.get(int(m[1]))
                if one is None and reading:                       # a guard: known by type and side alone
                    fits = [i for i, s in enumerate(self.squads) if s["guard"] and s["side"] == side_now and reading[0] in s["names"]]
                    one = asker[int(m[1])] = fits[0] if len(fits) == 1 else None
                if one is not None and foe is not None and self.squads[one]["side"] != self.squads[foe]["side"]:
                    now["orders"][one] = int(m[2]), foe, self.at_unit.get(int(m[3]), -1)
                if reading and one is not None and foe is not None and self.squads[one]["side"] != self.squads[foe]["side"]:
                    gap, before = reading[1] - LUCK, recent.get((one, foe), 999)
                    broke = self.squads[foe]["broke"]
                    if gap >= RUNS and (broke is not None or gap - before >= RUNS - 8):
                        gap -= RUNS
                    recent[one, foe] = gap
                    self.gaps.append((t, one, foe, gap))
                    self.pairs.append((who, self.at_unit.get(int(m[3]))))
                reading = None
            elif m := NEARER.match(line):
                self.nearer.append((t, m[1], int(m[2]), int(m[3])))
            elif m := STRIKE.match(line):
                now["strikes"][m[1], m[2]] += 1
                now["acts"].append(Act(t, self.mounts.get(m[1], m[1]), self.mounts.get(m[2], m[2]), m[1] + m[3], swing=at + 1))
            elif m := LANDS.match(line):
                hands["place"] = int(m[2]), int(m[3])
                if spell and at - spell[1] <= CARRY and "at" not in spell[0]:
                    spell[0]["at"] = [int(m[2]), int(m[3])]
            elif m := SHOT.match(line):
                if int(m[3]) and (place := hands.pop("place", None)):
                    now["volleys"][m[1], m[2], *place] += int(m[3])
            elif m := CASTER.match(line):
                hands["caster"] = m[1]
            elif m := SPELL.match(line):
                if c := CAST.match(line):
                    self.casts.append((t, int(c[1]), int(c[2]), int(c[3]), int(c[4]), self._of(hands.get("caster", ""))))
                who = hands.get("caster", "")
                spell = {"by": self._of(who), "who": who, "what": m[1]}, at
                now["spells"].append(spell[0])
            elif m := GONE.match(line):
                if not THING.match(self.b.lines[at - 1]) and int(m[3]) <= 0 and m[5]:
                    now["gone"].append((m[1], int(m[2])))
                    by = now["acts"][-1] if now["acts"] else None
                    if by is None or by.whom not in (m[1], _plain_name(m[1])) or by.dead:
                        now["acts"].append(by := Act(t))
                    by.dead.append((m[1], int(m[2])))
            elif m := CHECK.match(line):
                checked = int(m[1])
            elif BREAK.match(line):
                i = self.by_number.get(checked)
                if i is not None and self.squads[i]["broke"] is None:
                    self.squads[i]["broke"] = t
                    now["broke"].append(i)
            elif m := ROUT.match(line):
                side = self._routed(m[1])
                now["routed"].append(side)
                for s in self.squads:
                    if s["side"] == side and s["broke"] is None:
                        s["broke"] = t
        self.moments.append(now)

    @property
    def kinds(self) -> list[int]:
        return [k for _, k in self.cast]

    def run(self) -> dict:
        self._read()
        self._newcomers()
        for m in self.moments:
            for a in m["acts"]:
                a.dead = [group for name, number in a.dead if (group := self._could_be(name, number))]
        self.walked = w = min((self._walk(seed) for seed in range(TRIES if len(self.men) * len(self.moments) < LARGE else 1)), key=lambda w: sum(w.missed.values()))
        self.feet = w.squares + 0.5
        for k, tick in w.falls.items():
            self.moments[min(tick // MOMENT, len(self.moments) - 1)]["dead"].append(k)
        for tick, k, j in w.hits:
            self.moments[min(tick // MOMENT, len(self.moments) - 1)]["blows"][self.men[k][0], self.men[j][0]] += 1
        ways = self._middles(self.feet)
        self._shooters(ways)
        types = [{"name": n, "kind": k, "size": _size(k), "shoots": _shoots(k), "flies": _flies(k), "pace": _speed(k)} for n, k in self.cast]
        return {"long": LONG, "wide": WIDE, "types": types, "men": self.men,
                "squads": [{k: s[k] for k in ("side", "title", "chief", "guard", "broke")} | {"summoned": bool(s.get("summoned"))} for s in self.squads],
                "clues": {"blows": sum(sum(m["strikes"].values()) for m in self.moments), "missed": dict(w.missed),
                          "placed": sum(s["number"] in self.b.places for s in self.squads)},
                "walk": self._steps(w), "hits": _packed([n for tick, a, b in w.hits for n in (tick // CLOCK, a, b)]),
                "falls": [[k, tick // CLOCK] for k, tick in w.falls.items()],
                "moments": [self._plain(m, ways[t]) for t, m in enumerate(self.moments)]}

    def _walk(self, seed: int) -> Walked:
        kinds = self.kinds
        sizes, speeds, flies = (np.array([of(kinds[k]) for _, k in self.men]) for of in (_size, _speed, _flies))
        squad_of = np.array([i for i, _ in self.men])
        members = [np.flatnonzero(squad_of == i) for i in range(len(self.squads))]
        near = defaultdict(list)                                # how near those who shoot go is seen from the distances they keep
        for t, i, _, gap in self.gaps:
            if self.moments[t]["orders"].get(i, (0,))[0] == FIRE and gap > 2:
                near[i].append(gap)
        squads = [s | {"side": 1 if s["side"] == LEFT else -1, "size": sizes[men[0]], "order": TOLD.get(s["told"], ATTACK),
                       "range": max(6, np.percentile(near[i], 15)) if len(near[i]) > 5 else RANGE}
                  for i, (s, men) in enumerate(zip(self.squads, members))]
        names = [n for n, _ in self.cast]
        full = [s["chief"] or names[self.men[men[0]][1]] if len(men) == 1 else "" for s, men in zip(self.squads, members)]
        there = [men if not s.get("summoned") else men[:0] for s, men in zip(squads, members)]
        start = deploy(squads, there, sizes, self._first())
        for k, (_, square) in self.comes.items():
            start[k] = square
        return walk(squads, squad_of, [{full[i], names[k]} - {""} for i, k in self.men], sizes, speeds, flies, start,
                    [m["orders"] for m in self.moments], [m["acts"] for m in self.moments], self._casts(), self.comes, seed)

    def _steps(self, w: Walked) -> str:
        """Everyone's way as numbers: when they come, first square, place in it and count of steps, and then for each step how long after the last one it
        starts, how far it goes, the place in the new square and how long it takes. Time is in tens of ticks."""
        rows: list[list] = [[] for _ in self.men]
        for tick, k, x, y, place, ticks, _ in w.steps:
            rows[k].append((tick // CLOCK, x, y, place, ticks // CLOCK))
        out: list[int] = []
        for k, steps in enumerate(rows):
            x, y = w.first.get(k) or w.squares[0, k].tolist()
            then = w.born.get(k, 0 if k not in self.comes else NEVER) // CLOCK
            out += [then, x, y, w.slots[k], len(steps)]
            for when, a, b, place, ticks in steps:
                out += [when - then, a - x, b - y, place, ticks]
                then, x, y = when, a, b
        return _packed(out)

    def _twice(self) -> set[str]:
        """Weapons that strike twice in one go, like claws: in the log their blows come in pairs."""
        runs: dict[str, list[int]] = defaultdict(list)
        was = None
        for m in self.moments:
            for a in m["acts"]:
                if a.who and was == (a.who, a.whom, a.how):
                    runs[a.how][-1] += 1
                elif a.who:
                    runs[a.how].append(1)
                    was = a.who, a.whom, a.how
        return {how for how, n in runs.items() if sum(n) >= 4 and sum(k for k in n if k % 2 == 0) >= 0.8 * sum(n)}

    def _newcomers(self) -> None:
        """Those who were summoned. The log has the square of every spell and mostly what it calls, and later the numbers of those who fell."""
        known = {n for s in self.squads for name in s["names"] for n in (name, _plain_name(name))}
        for name in {n for m in self.moments for a in m["acts"] for n in (a.who, a.whom)} - known:
            if rider := next((r for r in _riders().get(name, ()) if r in known), ""):
                self.mounts[name] = rider                       # the log names a horse by itself
        twice = self._twice()
        weapons: Counter = Counter()                            # one after the other, the same two and always another weapon: one swing
        was = None
        for m in self.moments:
            for a in m["acts"]:
                a.who, a.whom = self.mounts.get(a.who, a.who), self.mounts.get(a.whom, a.whom)
                if a.who and was and (was.who, was.whom) == (a.who, a.whom) and weapons[a.how] < 1 + (a.how in twice):
                    a.swing = was.swing
                    weapons[a.how] += 1
                elif a.who:
                    weapons = Counter({a.how: 1})
                was = a if a.who else was
        seen: dict[str, list] = {}                              # type -> the moment they first fight, whom they fight, and their numbers
        for t, m in enumerate(self.moments):
            for a in m["acts"]:
                for one, other in ((a.who, a.whom), (a.whom, a.who)):
                    if one and one not in known and not SCENERY.search(one):
                        seen.setdefault(one, [t, set(), set()])[1].add(other)
                for name, number in a.dead:
                    if name in seen:
                        seen[name][2].add(number)
        side_of = {n: s["side"] for s in self.squads for name in s["names"] for n in (name, _plain_name(name))}
        used = set()
        crowd = {n: max(len({a.swing for m in self.moments[t:t + 7] for a in m["acts"] if a.who == n}) for t in range(0, len(self.moments), 4)) for n in seen}
        for exact in (True, False, None):                       # first by what the spell says that it calls
            for name, (first, foes, numbers) in list(seen.items()):
                calls = [c for c in self.casts if exact is not None and c[0] <= first + 60 and c not in used
                         and (_calls(c[4]) == name if exact else (c[4] < 0 or game_tables.spell(c[1]).effect == WAKES) and game_tables.spell(c[1]).effect in CALLS)]
                if exact is None:                               # nobody in the log called them: there from the start, beside their leaders
                    sides = Counter(side_of[f] for f in foes if f in side_of)
                    if not sides:
                        continue
                    left = sides.most_common(1)[0][0] == RIGHT
                    calls = [(0, 0, 18 if left else 81, WIDE // 2, next((k.number for k in _named(name)), 0), None)]
                elif not calls or calls[0][0] > first:
                    continue
                used |= set(calls)
                del seen[name]
                sides = Counter(side_of[f] for f in foes if f in side_of)
                kind = calls[0][4] if exact or exact is None else next((k.number for k in _named(name)), 0)
                for t, spell, x, y, _, by in calls:
                    side = self.squads[by]["side"] if by is not None else {LEFT: RIGHT, RIGHT: LEFT}[sides.most_common(1)[0][0]] if sides else LEFT if x < LONG / 2 else RIGHT
                    many = min(MOST, max(1, -(-max(len(numbers), crowd[name]) // len(calls))))
                    before = len(self.men)
                    self._squad(side, -10 ** 6 - before, [(name, kind, 0)] * many, x, y)
                    self.squads[-1]["summoned"] = True
                    for k in range(before, len(self.men)):
                        self.comes[k] = t * MOMENT + (MOMENT // 2 if t else 0), (x, y)

    def _could_be(self, name: str, number: int) -> list[int]:
        """Everyone who can be the one that fell, as far as anybody can see: the same type in the same squad."""
        if (k := self.at_unit.get(number)) is not None:
            return [j for j in self.at_unit.values() if self.men[j] == self.men[k]]
        return self.spare.get(name) or self.spare.get(_plain_name(name)) or []

    def _first(self) -> dict[int, tuple]:
        """The first distance of every squad, before anyone has gone far."""
        out: dict[int, tuple] = {}
        for (t, i, j, gap), (one, other) in zip(self.gaps, self.pairs):
            if t <= 2 and one is not None and other is not None:
                gone = sum(s["speed"] * STEP * t for k in (i, j) if TOLD.get((s := self.squads[k])["told"], 0) != HOLD)
                out.setdefault(i, (other, gap + gone))
        return out

    def _casts(self) -> np.ndarray:
        """How near to a foe each commander wants to be, while they walk up to cast. The log has only their type."""
        out = np.zeros((len(self.moments), len(self.squads)))
        heads = [(i, _plain_name(s["title"])) for i, s in enumerate(self.squads) if s["chief"]]
        for t, name, near, _ in self.nearer:
            these = [i for i, plain in heads if name in (plain, self.squads[i]["title"])]
            if len(these) == 1:
                out[t:t + 8, these[0]] = near
        return out

    def _middles(self, feet: np.ndarray) -> np.ndarray:
        """The middle of the living of every squad; of an empty one, where its last man fell."""
        squad_of, moment = np.array([i for i, _ in self.men]), np.arange(len(feet))[:, None]
        w = self.walked
        ends = {**w.left, **w.falls}
        until = np.array([ends.get(k, NEVER) for k in range(len(self.men))]) / MOMENT
        since = np.array([w.born.get(k, NEVER if k in self.comes else -1) for k in range(len(self.men))]) / MOMENT
        out, self.lives = np.empty((len(feet), len(self.squads), 2)), np.empty((len(feet), len(self.squads)))
        for i, s in enumerate(self.squads):
            men = np.flatnonzero(squad_of == i)
            here = (until[men] > moment) & (since[men] <= moment)
            n = self.lives[:, i] = here.sum(1)
            mid = (feet[:, men] * here[..., None]).sum(1) / np.maximum(n, 1)[:, None]
            last = (s["x"], s["y"])
            for t in range(len(feet)):
                last = mid[t] = mid[t] if n[t] else last
            out[:, i] = mid
        return out

    @staticmethod
    def _blank(number: int) -> dict:
        return {"round": number, "strikes": Counter(), "volleys": Counter(), "blows": Counter(), "shots": Counter(), "seen": defaultdict(list),
                "acts": [], "spells": [], "gone": [], "dead": [], "broke": [], "routed": [], "orders": {}}

    @staticmethod
    def _plain(m: dict, at: np.ndarray) -> dict:
        out = {"round": m["round"], "at": [[round(float(x), 2), round(float(y), 2)] for x, y in at]}
        if m["blows"]:
            out["blows"] = [[a, b, n] for (a, b), n in m["blows"].items()]
        if m["shots"]:
            out["shots"] = [[a, x, y, n] for (a, x, y), n in m["shots"].items()]
        return out | {k: m[k] for k in ("spells", "dead", "broke", "routed") if m[k]}

    def _routed(self, nation: str) -> str:
        """The log has a nation's name; the side that lost it is the one that ran. Independents and monsters have numbers but no nation."""
        other = {game_tables.nation(n).name: side for n, side in ((self.b.attacker, LEFT), (self.b.defender, RIGHT)) if (n or 0) >= FIRST_NATION}
        return next((side for name, side in other.items() if nation in name), LEFT if self.b.winner == self.b.defender else RIGHT)

    def _of(self, name: str) -> int | None:
        return next((i for i, s in enumerate(self.squads) if name in s["names"]), None)

    def _shooters(self, ways: np.ndarray) -> None:
        """Give every volley to the nearest squad that the name can mean."""
        for t, m in enumerate(self.moments):
            for (one, other, x, y), n in m["volleys"].items():
                hit = {self.squads[j]["side"] for j, s in enumerate(self.squads) if other in s["names"]}
                bows = [i for i, s in enumerate(self.squads) if one in s["names"] and self.lives[t][i] and hit != {s["side"]}]
                if bows:
                    m["shots"][min(bows, key=lambda i: float(np.hypot(ways[t, i, 0] - x, ways[t, i, 1] - y))), x, y] += n


def _packed(numbers: list[int]) -> str:
    return b64encode(compress(np.array(numbers, "<i4").tobytes(), 6)).decode()


@lru_cache(None)
def _named(name: str) -> list:
    return [k for k in game_tables.kinds() if k.name == name]


@lru_cache(1)
def _riders() -> dict[str, list[str]]:
    """The name of every mount -> who can ride it."""
    out: dict[str, list[str]] = defaultdict(list)
    for k in game_tables.kinds():
        try:
            if mount := k.rides:
                out[mount.name].append(k.name)
        except game_tables.DataError:
            pass
    return out


def _plain_name(name: str) -> str:
    """The type of "Totila the Commander of Ulm". But a "Knight of the Chalice" is a type already."""
    return name if " the " not in name or _named(name) else name.split(" the ", 1)[-1]


def _calls(kind: int) -> str:
    try:
        return game_tables.kind(kind).name if kind > 0 else ""
    except game_tables.DataError:
        return ""


def _speed(kind: int) -> int:
    return game_tables.kind(kind).pace if kind else 12


def _size(kind: int) -> int:
    """A rider takes the room of the mount."""
    if not kind:
        return 3
    k = game_tables.kind(kind)
    return max(k.size, k.rides.size if k.rides else 0)


def _flies(kind: int) -> bool:
    return bool(kind and game_tables.kind(kind).flies)


def _shoots(kind: int) -> bool:
    if not kind:
        return False
    strikes, shots = game_tables.kind(kind).blows
    return shots > strikes / 3
