"""A battle as a film: where every squad was, moment by moment, for a page to draw.

A saved battle is the two armies and a seed, and the game's own replay fights it again. But it tells a lot while it hosts. The log has about
eight moments a round, and in each the distance from a soldier to the one they go for, by number; the exact square of whoever a spell touches;
where every volley and spell comes down; who strikes whom, who breaks and who dies. The turn file has where both armies were told to line up.
Every soldier starts and walks by the game's rules (see march.py), and is held to all of those measurements. So who, what and when are the
game's, and where is exact at the start and wherever the game told it, and a close estimate in between.
"""
from __future__ import annotations

import re
from base64 import b64encode
from collections import Counter, defaultdict
from zlib import compress

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve

from . import gamedata
from .battle import (BREAK, CASTER, CHECK, GONE, HEALTH, LEFT, PLAYER, RIGHT, ROUT, SHOT, SPELL, STRIKE, THING, TICK, Battle, called,
                     first_orders)
from .march import FIRE, HOLD, LONG, STEP, TOLD, WIDE, deploy, march, ruler

STANDS = {LEFT: 24, RIGHT: 76}          # the middle of each side's own ground
CLOSEST = re.compile(r"Closest enemy \(for (.+), w -?\d+\) = (.+), dist (\d+),")
GROUP = re.compile(r"putgrouporder (\d+) (-?\d+) (-?\d+) (\d+)")
LANDS = re.compile(r"calcblastarea hb -?\d+, aoe (\d+), xy (-?\d+),(-?\d+)")
BEND, ROUNDS = 2.0, 2                   # how smoothly a squad goes, and how often the rules and the numbers are brought together
RANGE = 28                              # how near a squad goes to shoot when nothing tells
EDGE = 5                                # the middle of a squad keeps this far from the long sides
DOUBT = 10                              # a number that is off by more squares than this is trusted less
CALM = 0.2                              # how much a squad would rather do as the rules say than explain a number
LUCK = 1                                # the game adds 0, 1 or 2 to every distance
SQUARE = re.compile(r"\(unr (\d+), hp -?\d+, lnr -?\d+ \[(\d+),(\d+)\]\)")
NEARER = re.compile(r"advclose (.+) dist (\d+)  \(d (\d+)\)")
RUNS = 50                               # the game counts a foe who runs away as this much farther off, so that others are gone for first
CARRY = 12                              # how many lines after a spell its place can come


def film(b: Battle) -> dict | None:
    """The whole battle, or nothing when it cannot be told who took part."""
    if not b.certain or not b.lines:
        return None
    return _Film(b).run()


class _Film:
    def __init__(self, b: Battle):
        self.b, self.squads, self.men, self.by_number, self.moments, self.gaps, self.pairs = b, [], [], {}, [], [], []
        self.cast, self.at_unit, self.spare = {}, {}, defaultdict(list)
        self.told, self.nearer = [], []
        self._line_up()

    # who stands where

    def _kind(self, name: str, kind: int = 0) -> int:
        """A place in the list of types that the page draws from."""
        plain = name.split(" the ", 1)[-1]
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
        for u in sorted(b.units, key=lambda u: u.number):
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
                x, y = b.stands.get(-number - 1, (0, 0) if guard else (-13, 0))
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
                    now["orders"][one] = int(m[2]), foe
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
                who = hands.get("caster", "")
                spell = {"by": self._of(who), "who": who, "what": m[1]}, at
                now["spells"].append(spell[0])
            elif m := GONE.match(line):
                if not THING.match(self.b.lines[at - 1]) and int(m[3]) <= 0 and m[5]:
                    now["gone"].append((m[1], int(m[2])))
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
        last = len(self.moments)
        self.lives = np.tile([float(s["alive"]) for s in self.squads], (last, 1))
        feet = self._march(None)                                # first by the rules alone, then held to what was measured
        for _ in range(ROUNDS):                                 # where they are says who a name means, and that says where they are
            ways = self._middles(feet)
            self._who(ways)
            feet = self._march(self._solve(*self._meetings(), ways, feet))
        ways = self._middles(feet)
        self._who(ways)
        self.feet = feet
        types = [{"name": n, "kind": k, "size": _size(k), "shoots": _shoots(k), "flies": _flies(k)} for n, k in self.cast]
        return {"long": LONG, "wide": WIDE, "types": types, "men": self.men,
                "squads": [{k: s[k] for k in ("side", "title", "chief", "guard")} for s in self.squads],
                "clues": {"distances": len(self.gaps), "landings": sum(len(m["shots"]) for m in self.moments),
                          "placed": sum(s["number"] in self.b.places for s in self.squads)},
                "feet": _packed(feet), "moments": [self._plain(m, ways[t]) for t, m in enumerate(self.moments)]}

    def _march(self, ways: np.ndarray | None) -> np.ndarray:
        """Every soldier's way by the rules of the game, kept near *ways*."""
        dies = np.full(len(self.men), 10 ** 6)
        for t, m in enumerate(self.moments):
            dies[m["dead"]] = t + 1
        kinds = self.kinds
        sizes, speeds = (np.array([of(kinds[k]) for _, k in self.men], float) for of in (_size, _speed))
        squad_of = np.array([i for i, _ in self.men])
        members = [np.flatnonzero(squad_of == i) for i in range(len(self.squads))]
        near = defaultdict(list)                                # how near those who shoot go is seen from the distances they keep
        for t, i, _, gap in self.gaps:
            if self.moments[t]["orders"].get(i, (0,))[0] == FIRE and gap > 2:
                near[i].append(gap)
        squads = [s | {"side": 1 if s["side"] == LEFT else -1, "size": sizes[men[0]],
                       "range": max(6, np.percentile(near[i], 15)) if len(near[i]) > 5 else RANGE}
                  for i, (s, men) in enumerate(zip(self.squads, members))]
        return march(squads, squad_of, dies, [m["orders"] for m in self.moments], ways, speeds, sizes,
                     deploy(squads, members, sizes, self._first()), self._measured(), casts=self._casts(), seen=self._told())

    def _measured(self) -> list[list]:
        """The distances of every moment, soldier to soldier. Between two readings of one pair the distance goes evenly."""
        out: list[list] = [[] for _ in self.moments]
        before: dict[tuple, tuple] = {}
        for (t, i, j, gap), (one, other) in zip(self.gaps, self.pairs):
            one, other = -1 if one is None else one, -1 if other is None else other
            out[t].append((one, other, i, j, gap))
            if (i, one) in before:
                was, foe, last = before[i, one]
                if foe == (j, other) and 1 < t - was <= 9:
                    for k in range(was + 1, t):
                        out[k].append((one, other, i, j, last + (gap - last) * (k - was) / (t - was)))
            before[i, one] = t, (j, other), gap
        return out

    def _first(self) -> dict[int, tuple]:
        """The first distance of every squad, before anyone has gone far."""
        out: dict[int, tuple] = {}
        for (t, i, j, gap), (one, other) in zip(self.gaps, self.pairs):
            if t <= 2 and one is not None and other is not None:
                gone = sum(s["speed"] * STEP * t for k in (i, j) if TOLD.get((s := self.squads[k])["told"], 0) != HOLD)
                out.setdefault(i, (other, gap + gone))
        return out

    def _told(self) -> list[list]:
        out: list[list] = [[] for _ in self.moments]
        for t, man, x, y in self.told:
            out[t].append((man, x, y))
        return out

    def _casts(self) -> np.ndarray:
        """How near to a foe each commander wants to be, while they walk up to cast. The log has only their type."""
        out = np.zeros((len(self.moments), len(self.squads)))
        heads = [(i, s["title"].split(" the ", 1)[-1]) for i, s in enumerate(self.squads) if s["chief"]]
        for t, name, near, _ in self.nearer:
            these = [i for i, plain in heads if name in (plain, self.squads[i]["title"])]
            if len(these) == 1:
                out[t:t + 8, these[0]] = near
        return out

    def _middles(self, feet: np.ndarray) -> np.ndarray:
        """The middle of the living of every squad; of an empty one, where its last man fell."""
        squad_of = np.array([i for i, _ in self.men])
        dies = np.full(len(self.men), 10 ** 6)
        for t, m in enumerate(self.moments):
            dies[m["dead"]] = t + 1
        out = np.empty((len(feet), len(self.squads), 2))
        for i in range(len(self.squads)):
            men = np.flatnonzero(squad_of == i)
            here = (dies[men][None, :] > np.arange(len(feet))[:, None])[..., None]
            n = here.sum(1)
            mid = (feet[:, men] * here).sum(1) / np.maximum(n, 1)
            stop = int((n[:, 0] > 0).sum())
            if stop < len(feet):
                mid[stop:] = mid[stop - 1] if stop else (self.squads[i]["x"], self.squads[i]["y"])
            out[:, i] = mid
        return out

    @staticmethod
    def _blank(number: int) -> dict:
        return {"round": number, "strikes": Counter(), "volleys": Counter(), "blows": Counter(), "shots": Counter(), "seen": defaultdict(list),
                "spells": [], "gone": [], "dead": [], "broke": [], "routed": [], "orders": {}}

    @staticmethod
    def _plain(m: dict, at: np.ndarray) -> dict:
        out = {"round": m["round"], "at": [[round(float(x), 2), round(float(y), 2)] for x, y in at]}
        if m["blows"]:
            out["blows"] = [[a, b, n] for (a, b), n in m["blows"].items()]
        if m["shots"]:
            out["shots"] = [[a, x, y, n] for (a, x, y), n in m["shots"].items()]
        return out | {k: m[k] for k in ("spells", "dead", "broke", "routed") if m[k]}

    def _routed(self, nation: str) -> str:
        """The log has a nation's name; the side that lost it is the one that ran."""
        other = {gamedata.nation(n).name: side for n, side in ((self.b.attacker, LEFT), (self.b.defender, RIGHT)) if n}
        return next((side for name, side in other.items() if nation in name), LEFT if self.b.winner == self.b.defender else RIGHT)

    def _of(self, name: str) -> int | None:
        return next((i for i, s in enumerate(self.squads) if name in s["names"]), None)

    # whom a name means

    def _who(self, ways: np.ndarray) -> None:
        """Give every blow, volley and death to the squad that a name most likely means: one that still stands, and is near."""
        left = [s["alive"] for s in self.squads]
        spare, taken = {k: list(v) for k, v in self.spare.items()}, dict(self.at_unit)
        holds = defaultdict(list)
        for i, s in enumerate(self.squads):
            for name in s["names"]:
                holds[name].append(i)
        side = [s["side"] for s in self.squads]
        chosen: dict[tuple, tuple] = {}                         # who fought whom stays so while they are about as near
        met: Counter = Counter()
        for t, m in enumerate(self.moments):
            here = ways[t]
            far = lambda i, j: float(np.hypot(*(here[i] - here[j]))) - self.squads[i]["half"] - self.squads[j]["half"]  # noqa: B023, E731
            stands = lambda i: left[i] > 0 and (self.squads[i]["broke"] is None or t <= self.squads[i]["broke"] + 3)    # noqa: B023, E731
            m["blows"], m["shots"], m["seen"], m["dead"] = Counter(), Counter(), defaultdict(list), []
            for (one, other), n in m["strikes"].items():
                pairs = [(i, j) for i in holds[one] for j in holds[other] if side[i] != side[j] and left[i] > 0 and left[j] > 0]
                if pairs:
                    old = chosen.get((one, other))
                    best = min(pairs, key=lambda p: far(*p) + 4 * (not stands(p[1])) - 3 * (p == old))
                    chosen[one, other] = best
                    m["blows"][best] += n
                    met[best[0]] += n
                    met[best[1]] += n
            for (one, other, x, y), n in m["volleys"].items():
                foes = [j for j in holds[other] if left[j] > 0]
                foe = min(foes, key=lambda j: float(np.hypot(here[j][0] - x, here[j][1] - y)) - self.squads[j]["half"], default=None)
                bows = [i for i in holds[one] if left[i] > 0 and (foe is None or side[i] != side[foe])]
                if bows:
                    m["shots"][min(bows, key=lambda i: float(np.hypot(here[i][0] - x, here[i][1] - y))), x, y] += n
                if foe is not None and bows:
                    m["seen"][foe].append((x, y))
            for name, number in m["gone"]:
                man = taken.get(number)
                if man is None:
                    pool = spare.get(name) or spare.get(name.split(" the ", 1)[-1])
                    if not pool:
                        continue
                    man = max(pool, key=lambda k: (met[self.men[k][0]] > 0, -k))
                    pool.remove(man)
                    taken[number] = man
                m["dead"].append(man)
                left[self.men[man][0]] -= 1
            self.lives[t] = left

    def _meetings(self) -> tuple[list, list]:
        touch = [(t, i, j) for t, m in enumerate(self.moments) for (i, j), n in m["blows"].items()]
        seen = [(t, i, *np.median(places, axis=0), len(places)) for t, m in enumerate(self.moments) for i, places in m["seen"].items()]
        return touch, seen

    # where they were

    def _solve(self, touch: list, seen: list, model: np.ndarray, feet: np.ndarray, rounds: int = 5) -> np.ndarray:
        """The calmest way for every squad that fits what the game measured, all at once.

        Every distance, landing and blow is a spring, and so is a steady pace. The answer is where they all balance, so one odd
        number bends the way a little instead of throwing a squad across the field.
        """
        many, last = len(self.squads), len(self.moments)
        ways, model = model.copy(), model.astype(float)
        half = np.array([s["half"] for s in self.squads])
        spot = lambda t, i, k: (t * many + i) * 2 + k                                                   # noqa: E731
        rows, cols, vals, want = [], [], [], []

        def add(row, col, val, goal) -> None:                   # many springs of one sort: row is counted on by itself
            n = len(goal)
            base = add.rows
            rows.append((row + base).ravel())
            cols.append(col.ravel())
            vals.append(val.ravel())
            want.append(goal)
            add.rows += n
        add.rows = 0
        ids = np.arange(many * 2)
        firm = np.repeat([2.0 if s["number"] in self.b.places or s["chief"] else 0.5 for s in self.squads], 2)
        add(ids, ids, firm, ways[0].ravel() * firm)                                                     # where they lined up
        pace = np.diff(model, axis=0)                                                                   # as the rules have them walk
        calm = np.tile([1.0 if s["chief"] else CALM for s in self.squads], (last - 1, 1))
        empty = self.lives[1:] <= 0
        pace[empty], calm[empty] = 0, 1.0
        steps, calm = np.arange((last - 1) * many * 2), calm.ravel().repeat(2)
        add(np.c_[steps, steps], np.c_[steps, steps + many * 2], np.c_[-calm, calm], pace.ravel() * calm)
        if last > 2:
            bends = np.arange((last - 2) * many * 2)
            stiff = np.full(len(bends), BEND)
            add(np.c_[bends, bends, bends], np.c_[bends, bends + many * 2, bends + many * 4], np.c_[stiff, -2 * stiff, stiff], np.diff(model, 2, axis=0).ravel() * stiff)
        for t, i, x, y, n in seen:
            w = min(n, 6) ** 0.5 / 4
            add(np.arange(2), np.array([spot(t, i, 0), spot(t, i, 1)]), np.full(2, w), np.array([x, y]) * w)
        for t, man, x, y in self.told:                                                                  # the exact square of one of them
            i = self.men[man][0]
            add(np.arange(2), np.array([spot(t, i, 0), spot(t, i, 1)]), np.full(2, 1.5), (np.array([x, y]) + model[t, i] - feet[t, man]) * 1.5)
        fixed = add.rows, len(rows)
        crowd = Counter((t, i) for t, i, *_ in self.gaps)
        links = [(t, i, j, d, 1 / 1.5 / crowd[t, i] ** 0.5, False) for t, i, j, d in self.gaps] + [(t, i, j, 0, 0.5, True) for t, i, j in touch]
        if not links:
            rounds = 1
        else:
            when, one, other, gap, trust, near = (np.array(c) for c in zip(*links))
            between = ruler(model[when, one] - model[when, other])                              # middle to middle against man to man
            who, whom = (np.array(c) for c in zip(*[(a if a is not None else -1, b if b is not None else -1) for a, b in self.pairs] + [(-1, -1)] * len(touch)))
            both = (who >= 0) & (whom >= 0)
            men = ruler(feet[when, who] - feet[when, whom])
            wide = half[one] + half[other]
            goal = gap + np.where(both, np.clip(between - men, -wide, 1.5 * wide), np.where(near, 0.8, 1.0) * wide)
        for _ in range(rounds):
            del rows[fixed[1]:], cols[fixed[1]:], vals[fixed[1]:], want[fixed[1]:]
            add.rows = fixed[0]
            if links:
                off = ways[when, one] - ways[when, other]
                long = np.maximum(ruler(off), 0.3)
                sure = trust / np.sqrt(np.maximum(1, np.abs(long - goal) / DOUBT))                          # far off: likelier another meaning
                sure = np.where(near & (long < goal), 0, sure)
                n = np.arange(len(links))
                u = np.sign(off) * (1, 0.5)
                a, b = spot(when, one, 0), spot(when, other, 0)
                add(np.c_[n, n, n, n], np.c_[a, a + 1, b, b + 1], np.c_[u * sure[:, None], -u * sure[:, None]], goal * sure)
            grid = coo_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), (add.rows, last * many * 2)).tocsr()
            ways = spsolve((grid.T @ grid).tocsc(), grid.T @ np.concatenate(want)).reshape(last, many, 2)
            ways[:, :, 1] = np.clip(ways[:, :, 1], EDGE, WIDE - EDGE)       # distances alone cannot tell one flank from the field's outside
        return ways


def _packed(feet: np.ndarray) -> str:
    """All steps as text, in twentieths of a square: first where everyone starts and then how far they go each moment."""
    whole = np.round(feet * 20).astype(np.int32)
    steps = np.diff(whole, axis=0, prepend=np.zeros_like(whole[:1]))
    return b64encode(compress(steps.astype("<i2").tobytes(), 6)).decode()


def _named(name: str) -> list:
    return [k for k in gamedata.kinds() if k.name == name]


def _speed(kind: int) -> int:
    return (gamedata.kind(kind).speed if kind else 0) or 12


def _size(kind: int) -> int:
    return gamedata.kind(kind).size if kind else 3


def _flies(kind: int) -> bool:
    return bool(kind and gamedata.kind(kind).flies)


def _shoots(kind: int) -> bool:
    if not kind:
        return False
    strikes, shots = gamedata.kind(kind).blows
    return shots > strikes / 3
