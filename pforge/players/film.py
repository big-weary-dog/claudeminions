"""A battle as a film: where every squad was, moment by moment, for a page to draw.

The game keeps no positions: a saved battle is the two armies and a seed, and its own replay fights it again. But it measures a lot while
it hosts. The log has ten moments a round, and in each the distance from a soldier to the squad they go for, by number; the square where
every volley and spell comes down; who strikes whom, who breaks and who dies. The turn file has where both armies were told to line up.
Where a squad was is worked out from all of those at once: the calmest way that fits them. So who, what and when are the game's, and
where is a close estimate for squads that were measured often. Where one soldier stands within the squad is made up.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve

from . import gamedata
from .battle import (BREAK, CASTER, CHECK, GONE, HEALTH, LEFT, PLAYER, RIGHT, ROUT, SHOT, SPELL, STRIKE, THING, TICK, Battle, called,
                     first_orders)

LONG, WIDE = 100, 50                    # squares of a battlefield
STANDS = {LEFT: 21, RIGHT: 79}          # the middle of each side's own ground
CLOSEST = re.compile(r"Closest enemy \(for (.+), w -?\d+\) = (.+), dist (\d+),")
GROUP = re.compile(r"putgrouporder (\d+) (-?\d+) -?\d+ (\d+)")
LANDS = re.compile(r"calcblastarea hb -?\d+, aoe (\d+), xy (-?\d+),(-?\d+)")
STEP = 0.18                             # squares a soldier covers in a moment for each point of speed, at the most
CALM = 0.2                              # how much a squad would rather stand still than explain a number
RUNS = 50                               # the game counts a foe who runs away as this much farther off, so that others are gone for first
CARRY = 12                              # how many lines after a spell its place can come


def film(b: Battle) -> dict | None:
    """The whole battle, or nothing when it cannot be told who took part."""
    if not b.certain or not b.lines:
        return None
    return _Film(b).run()


class _Film:
    def __init__(self, b: Battle):
        self.b, self.squads, self.men, self.by_number, self.moments, self.gaps = b, [], [], {}, [], []
        self.cast, self.at_unit, self.spare = {}, {}, defaultdict(list)
        self._line_up()

    # who stands where

    def _kind(self, name: str, kind: int = 0) -> int:
        """A place in the list of types that the page draws from."""
        plain = name.split(" the ", 1)[-1]
        kind = kind or next((k.number for k in _named(plain)), 0)
        return self.cast.setdefault((plain, kind), len(self.cast))

    def _squad(self, side: str, number: int, men: list[tuple[str, int, int]], x: float, y: float, chief: str = "", guard: bool = False,
               order: str = "") -> None:
        i = len(self.squads)
        counts = Counter(name for name, *_ in men)
        self.squads.append({"side": side, "number": number, "x": x, "y": y, "names": set(counts), "alive": len(men), "chief": chief,
                            "guard": guard, "order": order, "speed": min((_speed(k) for _, k, _ in men if k), default=12),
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
        for u in b.units:
            if u.number not in heads and (side := b.owner.get(u.number)):
                groups[side, u.squad].append((called(u.kind, None), u.kind, u.number))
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
            troops = sorted((r for r in all_of if not r[2]), key=lambda r: -len(r[1]))
            lead = [r for r in all_of if r[2]]
            taken: Counter = Counter()
            for i, (number, men, chief, guard) in enumerate(troops):            # where they were told to stand, else the largest in the middle
                if number in b.places:
                    x, y = b.places[number]
                    n = taken[x, y]                                             # many squads can be told the same place: they stand side by side
                    taken[x, y] += 1
                    y += (n % 5 + 1) // 2 * (1 if n % 2 else -1) * 5
                    x -= n // 5 * 3
                else:
                    shoots = _shoots(men[0][1] or self._number(men[0][0]))
                    x, y = 4 - 5 * (i // 5) - (6 if shoots else 0), (i % 5 + 1) // 2 * (1 if i % 2 else -1) * 8.5
                self._squad(side, number, men, STANDS[side] + sign * x, WIDE / 2 + y, chief, guard)
            taken = Counter()
            for i, (number, men, chief, guard) in enumerate(lead):
                x, y = b.stands.get(-number - 1, (-13, 0))
                n = taken[x, y]
                taken[x, y] += 1
                self._squad(side, number, men, STANDS[side] + sign * (x - 2 * (n // 9)), WIDE / 2 + y + (n % 9 + 1) // 2 * (1 if n % 2 else -1) * 3,
                            chief, guard)

    @staticmethod
    def _number(name: str) -> int:
        return next((k.number for k in _named(name)), 0)

    # what the log tells

    def _read(self) -> None:
        """Everything that happens, by moment, still with the names that the log uses."""
        t, now, hands, side_now, spell, ruler, checked = 0, self._blank(0), {}, None, None, None, 0
        asker, recent = {}, {}
        for at, line in enumerate(self.b.lines):
            if TICK.match(line):
                self.moments.append(now)
                now, ruler, t = self._blank(now["round"]), None, t + 1
            elif m := HEALTH.match(line):
                now["round"] = int(m[4])
            elif m := PLAYER.match(line):
                side_now = LEFT if int(m[1]) == self.b.attacker else RIGHT
            elif m := CLOSEST.match(line):
                ruler = m[1], int(m[3])
            elif m := GROUP.match(line):
                foe, who = self.by_number.get(int(m[3])), self.at_unit.get(int(m[1]))
                one = self.men[who][0] if who is not None else asker.get(int(m[1]))
                if one is None and ruler:                       # a guard: known by type and side alone
                    fits = [i for i, s in enumerate(self.squads) if s["guard"] and s["side"] == side_now and ruler[0] in s["names"]]
                    one = asker[int(m[1])] = fits[0] if len(fits) == 1 else None
                if ruler and one is not None and foe is not None and self.squads[one]["side"] != self.squads[foe]["side"]:
                    gap, before = ruler[1], recent.get((one, foe), 999)
                    broke = self.squads[foe]["broke"]
                    if gap >= RUNS and (broke is not None or gap - before >= RUNS - 8):
                        gap -= RUNS
                    recent[one, foe] = gap
                    self.gaps.append((t, one, foe, gap))
                ruler = None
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

    def run(self) -> dict:
        self._read()
        last = len(self.moments)
        self.lives = np.tile([float(s["alive"]) for s in self.squads], (last, 1))
        ways = self._solve([], [])
        for _ in range(2):                                      # where they are says who a name means, and that says where they are
            self._who(ways)
            ways = self._solve(*self._meetings())
        ways = self._steady(ways)
        self._who(ways)
        types = [{"name": n, "kind": k, "size": _size(k), "shoots": _shoots(k), "flies": _flies(k)} for n, k in self.cast]
        return {"long": LONG, "wide": WIDE, "types": types, "men": self.men,
                "squads": [{k: s[k] for k in ("side", "title", "chief", "guard")} for s in self.squads],
                "clues": {"distances": len(self.gaps), "landings": sum(len(m["shots"]) for m in self.moments),
                          "placed": sum(s["number"] in self.b.places for s in self.squads)},
                "moments": [self._plain(m, ways[t]) for t, m in enumerate(self.moments)]}

    @staticmethod
    def _blank(number: int) -> dict:
        return {"round": number, "strikes": Counter(), "volleys": Counter(), "blows": Counter(), "shots": Counter(), "seen": defaultdict(list),
                "spells": [], "gone": [], "dead": [], "broke": [], "routed": []}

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

    def _solve(self, touch: list, seen: list, rounds: int = 5) -> np.ndarray:
        """The calmest way for every squad that fits what the game measured, all at once.

        Every distance, landing and blow is a spring, and so is a steady pace. The answer is where they all balance, so one odd
        number bends the way a little instead of throwing a squad across the field.
        """
        many, last = len(self.squads), len(self.moments)
        ways = np.tile([[s["x"], s["y"]] for s in self.squads], (last, 1, 1)).astype(float)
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
        pace = np.zeros((last - 1, many, 2))                                                            # they stand, or run for home
        calm = np.tile([1.0 if s["chief"] else CALM for s in self.squads], (last - 1, 1))
        told = defaultdict(int)
        for t, _, j, _ in self.gaps:
            told[j] = max(told[j], t)
        for i, s in enumerate(self.squads):
            if s["broke"] is not None:                                                                  # the log's own distances go first
                pace[s["broke"]:, i, 0] = (-1 if s["side"] == LEFT else 1) * STEP * s["speed"] * 0.7
                calm[max(s["broke"], told[i]):, i] = 1.0
        steps, calm = np.arange((last - 1) * many * 2), calm.ravel().repeat(2)
        add(np.c_[steps, steps], np.c_[steps, steps + many * 2], np.c_[-calm, calm], pace.ravel() * calm)
        if last > 2:
            bends = np.arange((last - 2) * many * 2)
            stiff = np.full(len(bends), 2.5)
            add(np.c_[bends, bends, bends], np.c_[bends, bends + many * 2, bends + many * 4], np.c_[stiff, -2 * stiff, stiff], np.zeros(len(bends)))
        for t, i, x, y, n in seen:
            w = min(n, 6) ** 0.5 / 4
            add(np.arange(2), np.array([spot(t, i, 0), spot(t, i, 1)]), np.full(2, w), np.array([x, y]) * w)
        fixed = add.rows, len(rows)
        crowd = Counter((t, i) for t, i, *_ in self.gaps)
        links = [(t, i, j, d, 1 / 1.5 / crowd[t, i] ** 0.5, False) for t, i, j, d in self.gaps] + [(t, i, j, 0, 0.5, True) for t, i, j in touch]
        if not links:
            rounds = 1
        else:
            when, one, other, gap, trust, near = (np.array(c) for c in zip(*links))
            goal = gap + (half[one] + half[other]) * np.where(near, 0.8, 1.0)
        for _ in range(rounds):
            del rows[fixed[1]:], cols[fixed[1]:], vals[fixed[1]:], want[fixed[1]:]
            add.rows = fixed[0]
            if links:
                off = ways[when, one] - ways[when, other]
                long = np.maximum(np.hypot(off[:, 0], off[:, 1]), 0.3)
                sure = trust / np.sqrt(np.maximum(1, np.abs(long - goal) / 4))                          # far off: likelier another meaning
                sure = np.where(near & (long < goal), 0, sure)
                n = np.arange(len(links))
                u = off / long[:, None]
                a, b = spot(when, one, 0), spot(when, other, 0)
                add(np.c_[n, n, n, n], np.c_[a, a + 1, b, b + 1], np.c_[u * sure[:, None], -u * sure[:, None]], goal * sure)
            grid = coo_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), (add.rows, last * many * 2)).tocsr()
            ways = spsolve((grid.T @ grid).tocsc(), grid.T @ np.concatenate(want)).reshape(last, many, 2)
        return ways

    def _steady(self, ways: np.ndarray) -> np.ndarray:
        """Nobody goes faster than they can, or off the sides."""
        out = ways.copy()
        most = np.array([STEP * s["speed"] for s in self.squads])
        sign = np.array([1 if s["side"] == LEFT else -1 for s in self.squads])
        lead = np.array([bool(s["chief"]) for s in self.squads])
        broke = np.array([len(ways) if s["broke"] is None else s["broke"] for s in self.squads])
        for t in range(1, len(out)):
            goal = ways[t].copy()
            for side in (1, -1):                                # commanders keep behind their men, and come after them
                men = (sign == side) & ~lead & (self.lives[t] > 0) & (broke > t)
                heads = (sign == side) & lead & (broke > t)
                if men.any() and heads.any():
                    back = np.percentile(out[t - 1, men, 0] * side, 25) - 9
                    goal[heads, 0] = np.maximum(goal[heads, 0] * side, back) * side
            move = goal - out[t - 1]
            far = np.hypot(move[:, 0], move[:, 1])
            out[t] = out[t - 1] + move * np.minimum(1, most / np.maximum(far, 1e-9))[:, None]
        out[:, :, 0] = np.clip(out[:, :, 0], -6, LONG + 6)
        out[:, :, 1] = np.clip(out[:, :, 1], 2, WIDE - 2)
        return out


def _named(name: str) -> list:
    return [k for k in gamedata.kinds() if k.name == name]


def _speed(kind: int) -> int:
    return gamedata.kind(kind).speed or 12


def _size(kind: int) -> int:
    return gamedata.kind(kind).size if kind else 3


def _flies(kind: int) -> bool:
    return bool(kind and gamedata.kind(kind).flies)


def _shoots(kind: int) -> bool:
    if not kind:
        return False
    strikes, shots = gamedata.kind(kind).blows
    return shots > strikes / 3
