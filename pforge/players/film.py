"""A battle as a film: where every squad was, moment by moment, for a page to draw.

The log has ten moments a round. For most squads it gives the squad they go for and how far off its nearest soldier is, and it has
the square where every volley and spell comes down, who strikes whom, who breaks and who dies. The turn file has everyone who took
part and how they were lined up. Between those fixed points the way is filled in: squads walk at their own speed towards their foe.
So who, what, when and roughly where are the game's, but single footsteps are not.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict

from . import gamedata
from .battle import (BREAK, CASTER, CHECK, GONE, HEALTH, LEFT, PLAYER, RIGHT, ROUT, SHOT, SPELL, STRIKE, THING, TICK, Battle, called,
                     first_orders)

LONG, WIDE = 100, 50                    # squares of a battlefield
STANDS = {LEFT: 21, RIGHT: 79}          # the middle of each side's own ground
CLOSEST = re.compile(r"Closest enemy \(for (.+), w -?\d+\) = (.+), dist (\d+),")
GROUP = re.compile(r"putgrouporder (\d+) (-?\d+) -?\d+ (\d+)")
LANDS = re.compile(r"calcblastarea hb -?\d+, aoe (\d+), xy (-?\d+),(-?\d+)")
STEP = 0.055                            # squares a soldier covers in a moment for each point of speed
CARRY = 12                              # how many lines after a spell its place can come


def film(b: Battle) -> dict | None:
    """The whole battle, or nothing when it cannot be told who took part."""
    if not b.certain or not b.lines:
        return None
    return _Film(b).run()


class _Film:
    def __init__(self, b: Battle):
        self.b, self.squads, self.men, self.by_number = b, [], [], {}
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
                            "title": chief or ", ".join(f"{n} {name}" for name, n in counts.most_common(3)), "broken": False, "foe": None})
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
        sizes = dict(b.squads)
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
            for i, (number, men, chief, guard) in enumerate(troops):            # the largest in the middle, the others beside them
                lane, row = (i % 5 + 1) // 2 * (1 if i % 2 else -1), i // 5
                shoots = _shoots(men[0][1] or self._number(men[0][0]))
                self._squad(side, number, men, STANDS[side] + sign * (4 - 5 * row - (6 if shoots else 0)), WIDE / 2 + lane * 8.5, chief, guard)
            for i, (number, men, chief, guard) in enumerate(lead):
                lane = (i % 9 + 1) // 2 * (1 if i % 2 else -1)
                self._squad(side, number, men, STANDS[side] - sign * (13 + 3 * (i // 9)), WIDE / 2 + lane * 4.5, chief, guard)
        del sizes

    @staticmethod
    def _number(name: str) -> int:
        return next((k.number for k in _named(name)), 0)

    # what happens

    def run(self) -> dict:
        moments, now, act, hands, side_now, spell = [], self._blank(0), ("", ""), {}, None, None
        ruler: list[tuple[str, int]] = []
        checked = 0
        for at, line in enumerate(self.b.lines):
            if m := TICK.match(line):
                self._walk(now)
                moments.append(now)
                now, ruler = self._blank(now["round"]), []
            elif m := HEALTH.match(line):
                now["round"] = int(m[4])
            elif m := PLAYER.match(line):
                side_now = LEFT if int(m[1]) == self.b.attacker else RIGHT
            elif m := CLOSEST.match(line):
                ruler = [(m[2], int(m[3]))]
            elif m := GROUP.match(line):
                who, foe = self.at_unit.get(int(m[1])), self.by_number.get(int(m[3]))
                if who is not None and foe is not None:
                    s = self.squads[self.men[who][0]]
                    s["foe"], s["gap"] = foe, ruler[0][1] if ruler else None
                    now["told"].add(self.men[who][0])
                ruler = []
            elif m := STRIKE.match(line):
                now["blows"][self._pair(m[1], m[2])] += 1
            elif m := LANDS.match(line):
                hands["place"] = int(m[2]), int(m[3])
                if spell and at - spell[1] <= CARRY and "at" not in spell[0]:
                    spell[0]["at"] = [int(m[2]), int(m[3])]
            elif m := SHOT.match(line):
                if int(m[3]) and (place := hands.pop("place", None)):
                    one, other = self._pair(m[1], m[2])
                    now["shots"][one, *place] += int(m[3])
                    if other is not None:
                        now["seen"][other].append(place)
            elif m := CASTER.match(line):
                hands["caster"] = m[1]
            elif m := SPELL.match(line):
                who = hands.get("caster", "")
                spell = {"by": self._of(who), "who": who, "what": m[1]}, at
                now["spells"].append(spell[0])
            elif m := GONE.match(line):
                if THING.match(self.b.lines[at - 1]):
                    continue
                man = self._man(m[1], int(m[2]))
                if man is not None and int(m[3]) <= 0 and m[5]:
                    now["dead"].append(man)
                    self.squads[self.men[man][0]]["alive"] -= 1
            elif m := CHECK.match(line):
                checked = int(m[1])
            elif BREAK.match(line):
                i = self.by_number.get(checked)
                if i is not None and not self.squads[i]["broken"]:
                    self.squads[i]["broken"] = True
                    now["broke"].append(i)
            elif m := ROUT.match(line):
                side = self._routed(m[1])
                now["routed"].append(side)
                for s in self.squads:
                    s["broken"] |= s["side"] == side
        self._walk(now)
        moments.append(now)
        types = [{"name": n, "kind": k, "size": _size(k), "shoots": _shoots(k), "flies": _flies(k)} for n, k in self.cast]
        return {"long": LONG, "wide": WIDE, "types": types, "men": self.men,
                "squads": [{k: s[k] for k in ("side", "title", "chief", "guard")} for s in self.squads],
                "moments": [self._plain(m) for m in moments]}

    @staticmethod
    def _blank(number: int) -> dict:
        return {"round": number, "blows": Counter(), "shots": Counter(), "seen": defaultdict(list), "spells": [], "dead": [], "broke": [],
                "routed": [], "told": set()}

    @staticmethod
    def _plain(m: dict) -> dict:
        out = {"round": m["round"], "at": m["at"]}
        if m["blows"]:
            out["blows"] = [[a, b, n] for (a, b), n in m["blows"].items() if a is not None and b is not None]
        if m["shots"]:
            out["shots"] = [[a, x, y, n] for (a, x, y), n in m["shots"].items() if a is not None]
        return out | {k: m[k] for k in ("spells", "dead", "broke", "routed") if m[k]}

    def _routed(self, nation: str) -> str:
        """The log has a nation's name; the side that lost it is the one that ran."""
        other = {gamedata.nation(n).name: side for n, side in ((self.b.attacker, LEFT), (self.b.defender, RIGHT)) if n}
        return next((side for name, side in other.items() if nation in name), LEFT if self.b.winner == self.b.defender else RIGHT)

    def _of(self, name: str, near: int | None = None) -> int | None:
        """The squad that a name in the log most likely means: one that still stands, and is close to its foe."""
        fits = [i for i, s in enumerate(self.squads) if name in s["names"]]
        fits = [i for i in fits if self.squads[i]["alive"] > 0] or fits
        if not fits:
            return None
        if near is None:
            return fits[0]
        there = self.squads[near]
        return min(fits, key=lambda i: (self.squads[i]["side"] == there["side"], abs(self.squads[i]["x"] - there["x"]) + abs(self.squads[i]["y"] - there["y"])))

    def _pair(self, one: str, other: str) -> tuple[int | None, int | None]:
        first = [i for i, s in enumerate(self.squads) if one in s["names"] and s["alive"] > 0]
        second = [i for i, s in enumerate(self.squads) if other in s["names"] and s["alive"] > 0]
        both = [(i, j) for i in first for j in second if self.squads[i]["side"] != self.squads[j]["side"]]
        if both:
            return min(both, key=lambda p: (self.squads[p[0]]["foe"] != p[1]) * 4 + abs(self.squads[p[0]]["x"] - self.squads[p[1]]["x"])
                       + abs(self.squads[p[0]]["y"] - self.squads[p[1]]["y"]))
        return (first or [None])[0], (second or [None])[0]

    def _man(self, name: str, number: int) -> int | None:
        if number in self.at_unit:
            return self.at_unit[number]
        spare = self.spare.get(name) or self.spare.get(name.split(" the ", 1)[-1])
        if not spare:
            return None
        hurt = [m for m in spare if self.squads[self.men[m][0]]["foe"] is not None or self.squads[self.men[m][0]].get("met")]
        man = (hurt or spare)[0]
        spare.remove(man)
        self.at_unit[number] = man
        return man

    # filling in the way

    def _walk(self, now: dict) -> None:
        squads = self.squads
        fighting = defaultdict(set)
        for one, other in now["blows"]:
            if one is not None and other is not None and squads[one]["side"] != squads[other]["side"]:
                fighting[one].add(other)
                fighting[other].add(one)
                squads[one]["met"] = squads[other]["met"] = True
        half = lambda s: 0.5 + 0.22 * max(0, s["alive"]) ** 0.5                                         # noqa: E731
        for i, s in enumerate(squads):
            sign = 1 if s["side"] == LEFT else -1
            step = STEP * s["speed"]
            if s["broken"]:
                s["x"] -= sign * step * 1.6
                continue
            if s["alive"] <= 0:
                continue
            if fighting[i]:                                     # man against man: close the rest of the way
                foes = [squads[j] for j in fighting[i]]
                x, y = sum(f["x"] for f in foes) / len(foes), sum(f["y"] for f in foes) / len(foes)
                gap = max(0.0, _far(s["x"], s["y"], x, y) - half(s) - half(foes[0]))
                self._go(s, x, y, min(gap / 2, 4 * step + 1))
            elif s["chief"]:                                    # commanders keep behind their men
                front = [f["x"] * sign for f in squads if f["side"] == s["side"] and not f["chief"] and f["alive"] > 0 and not f["broken"]]
                if front and min(front) - 7 > s["x"] * sign:
                    s["x"] += sign * step
            elif i in now["told"] and s["foe"] is not None:
                foe = squads[s["foe"]]
                self._go(s, foe["x"], foe["y"], step)
                if s["gap"] is not None:                        # the log knows how far it still is
                    off = _far(s["x"], s["y"], foe["x"], foe["y"]) - half(s) - half(foe) - s["gap"]
                    self._go(s, foe["x"], foe["y"], max(-2.5, min(2.5, off * 0.5)))
            elif s["side"] == RIGHT and s["guard"] and now["round"] >= 1 and i not in now["seen"]:
                near = [f for f in squads if f["side"] != s["side"] and f["alive"] > 0 and not f["chief"] and not f["broken"]]
                if near:
                    foe = min(near, key=lambda f: _far(s["x"], s["y"], f["x"], f["y"]))
                    if _far(s["x"], s["y"], foe["x"], foe["y"]) > half(s) + half(foe) + 1:
                        self._go(s, foe["x"], foe["y"], step * 0.7)
        for i, places in now["seen"].items():                   # volleys come down where their target stands
            s = squads[i]
            if not s["broken"]:
                x, y = sum(p[0] for p in places) / len(places), sum(p[1] for p in places) / len(places)
                self._go(s, x, y, min(3.0, _far(s["x"], s["y"], x, y) * 0.35))
        for s in squads:
            s["x"], s["y"] = max(-4.0, min(LONG + 4.0, s["x"])), max(2.0, min(WIDE - 2.0, s["y"]))
        now["at"] = [[round(s["x"], 1), round(s["y"], 1)] for s in squads]

    @staticmethod
    def _go(s: dict, x: float, y: float, far: float) -> None:
        way = _far(s["x"], s["y"], x, y)
        if way > 0.01:
            far = min(far, way)
            s["x"] += (x - s["x"]) / way * far
            s["y"] += (y - s["y"]) / way * far


def _far(x: float, y: float, x2: float, y2: float) -> float:
    return ((x - x2) ** 2 + (y - y2) ** 2) ** 0.5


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
