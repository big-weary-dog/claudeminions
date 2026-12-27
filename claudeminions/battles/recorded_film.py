"""A film made of a recording: every step, blow, shot and fall where and when the game had it.

battle_recorder.py has read the units' own records while the game worked the battle out. A soldier's place, health and target stand there, and how long
it still has to wait. When that goes up, the soldier has just done something: taken a step, struck, drawn a bow or shot. The log adds what the
records do not say: names, spells, who breaks, and where a missile comes down.
"""
from __future__ import annotations

from bisect import bisect_right
from collections import Counter, defaultdict

from ..dominions import game_tables
from .battle_film import CLOCK, LANDS, MOMENT, _Film, _flies, _packed, _shoots, _size, _speed
from .battle_lines import LONG, WIDE
from .battle_log import LEFT, RIGHT, SCENERY, SHOT, STRIKE, TICK, Battle, called
from .battle_recorder import Recording
from .walked_battle import cost

LONG_WAIT = 2000                        # after a blow or a shot a soldier waits longer than after a step
SAME = 60                               # ticks: a blow and the wound from it can be seen in two looks
NEVER = 1 << 30
NATURE = 135                            # who owns the trees and stones


class _Unit:
    def __init__(self, number: int):
        self.number, self.steps, self.goes, self.hurt, self.owner, self.kind, self.squad = number, [], [], [], None, 0, -1
        self.fell = self.left = None

    def at(self, tick: int) -> tuple[int, int]:
        return self.steps[max(0, bisect_right(self.steps, (tick, LONG * 2)) - 1)][1:3]


def _units(notes: list, sides: dict[int, str]) -> dict[int, _Unit]:
    out: dict[int, _Unit] = {}
    waits: dict[int, tuple[int, int]] = {}
    healths: dict[int, int] = {}
    end = notes[-1][0]
    for tick, numbers, rows in notes:
        cols = [rows[n].tolist() for n in ("x", "y", "health", "owner", "kind", "squad", "wait", "goes_for")]
        for k, x, y, health, owner, kind, squad, wait, goes_for in zip(numbers.tolist(), *cols):
            u = out.get(k)
            if u is None:
                if x < 0 or owner not in sides or health <= 0:
                    continue                                    # not on the field, or a bush that nobody has woken
                u = out[k] = _Unit(k)
                u.owner, u.kind, u.squad = owner, kind, squad
                u.steps.append((tick, x, y, 0))
                waits[k], healths[k] = (tick, wait), health
                continue
            if u.fell is not None or owner < 0:                 # owned by nobody: the table was emptied after the battle; the dead keep their owner
                continue
            if health < healths[k]:
                u.hurt.append(tick)
            healths[k] = health
            if health <= 0:
                u.fell = tick
                continue
            if x < 0:
                if u.left is None and tick < end:               # at the very end everybody is taken off the field
                    u.left = tick
                continue
            u.left = None                                       # it was only lifted from one square to the next
            when, had = waits[k]
            if (x, y) != u.steps[-1][1:3]:
                if tick == 0:
                    u.steps[-1] = (0, x, y, 0)
                elif u.steps[-1][0] == tick:
                    u.steps[-1] = (tick, x, y, wait)
                else:
                    u.steps.append((tick, x, y, wait))
            elif tick and wait > max(0, had - (tick - when)) + 15:
                u.goes.append((tick, wait, goes_for))
            waits[k] = tick, wait
    return {k: u for k, u in out.items() if not SCENERY.search(game_tables.kind(u.kind).name)}


class _Replay(_Film):
    def __init__(self, b: Battle, notes: list):
        self.sides = {b.attacker: LEFT, b.defender: RIGHT}
        self.units = _units(notes, self.sides)
        self.end = notes[-1][0]
        super().__init__(b)

    def _line_up(self) -> None:
        b = self.b
        heads = {c.unit.number: c.name for c in b.leaders}
        ours = {u.number for u in b.units}
        groups: dict[tuple, list[_Unit]] = defaultdict(list)
        for k, u in sorted(self.units.items()):
            side, born = self.sides[u.owner], u.steps[0][0]
            name = game_tables.kind(u.kind).name
            chief = ""
            if k in heads:
                chief = next((t for t in b.start.get(side, {}) if t.split(" the ")[0] == heads[k] and " the " in t), heads[k])
            groups[(side, chief, k) if chief else (side, "", u.squad) if u.squad > 0 and not born else (side, name, -1 if born else 0)].append(u)
        self.numbers: list[int] = []
        for (side, name, number), men in groups.items():
            x, y = men[0].at(0)
            chief = name if men[0].number in heads else ""
            born = men[0].steps[0][0]
            guard = side == RIGHT and not born and bool(b.guards) and men[0].number not in ours
            self._squad(side, number if not name else -number - 1, [(chief or game_tables.kind(u.kind).name, u.kind, u.number) for u in men], x, y, chief, guard)
            self.squads[-1]["summoned"] = born > 0
            self.numbers += [u.number for u in men]

    def _slots(self) -> dict[tuple[int, int], int]:
        """A place of their own for everyone who shares a square: (unit, step) -> place."""
        out, where, held = {}, {}, defaultdict(dict)
        doings = [(t, 1, k, i) for k, u in self.units.items() for i, (t, *_) in enumerate(u.steps)]
        doings += [(e, 0, k, -1) for k, u in self.units.items() if (e := u.fell if u.fell is not None else u.left) is not None]
        for _, _, k, i in sorted(doings):
            if k in where:
                held[where[k]].pop(k, None)
            if i >= 0:
                square = where[k] = self.units[k].steps[i][1:3]
                taken = set(held[square].values())
                held[square][k] = out[k, i] = next(n for n in range(99) if n not in taken)
        return out

    def _walks(self) -> str:
        slots, out = self._slots(), []
        for k in self.numbers:
            u = self.units[k]
            t0, x, y, _ = u.steps[0]
            rows = []
            for i, (t, a, b, wait) in enumerate(u.steps[1:], 1):
                until = u.steps[i + 1][0] if i + 1 < len(u.steps) else t + wait
                far = max(abs(a - u.steps[i - 1][1]), abs(b - u.steps[i - 1][2]))
                due = cost(_speed(u.kind), a != u.steps[i - 1][1] and b != u.steps[i - 1][2])
                wait = due if due - SAME <= wait < due else wait            # seen a little after it began
                ticks = 0 if far > 3 and not _flies(u.kind) else max(0, min(wait, until - t, 3 * MOMENT))      # a spell can put someone elsewhere at once
                rows.append((t, a, b, slots[k, i], ticks))
            if u.left is not None:
                rows.append((u.left, -1, rows[-1][2] if rows else y, 0, 0))
            out += [t0 // CLOCK, x, y, slots[k, 0], len(rows)]
            then = t0 // CLOCK
            for t, a, b, place, ticks in rows:
                out += [t // CLOCK - then, a - x, b - y, place, ticks // CLOCK]
                then, x, y = t // CLOCK, a, b
        return _packed(out)

    def _told_goes(self) -> tuple[list, list]:
        """The same as the log has them: (moment, who, at whom, where it lands), by type."""
        t, place, blows, shots = 0, None, [], []
        for line in self.b.lines:
            if TICK.match(line):
                t += 1
            elif m := LANDS.match(line):
                place = int(m[2]), int(m[3])
            elif m := STRIKE.match(line):
                blows.append((t, m[1], m[2], None))
            elif m := SHOT.match(line):
                if int(m[3]):
                    shots.append((t, m[1], m[2], place))
        return blows, shots

    def _name(self, k: int) -> str:
        return game_tables.kind(self.units[k].kind).name if k in self.units else ""

    def _beside(self, k: int, tick: int) -> list[int]:
        """The foes in the squares around someone."""
        me = self.units[k]
        x, y = me.at(tick)
        if tick not in self.ground:
            self.ground = {tick: defaultdict(list)}
            for j, u in self.units.items():
                if u.steps[0][0] <= tick and (u.fell is None or u.fell >= tick - SAME) and (u.left is None or u.left > tick):
                    self.ground[tick][u.at(tick)].append(j)
        return [j for a in (x - 1, x, x + 1) for b in (y - 1, y, y + 1) for j in self.ground[tick].get((a, b), ()) if self.units[j].owner != me.owner]

    def _matched(self, blows: list, shots: list) -> tuple[list, list, int, int]:
        """Put the log's blows and shots to those who made them: someone of that type who had just done something, and for a blow stood beside someone
        of the other type. Whoever was hurt just then was the one struck. Two weapons in one go are one blow."""
        self.ground: dict = {}
        free: dict[str, list] = defaultdict(list)
        for k, u in self.units.items():
            free[self._name(k)] += [(t, k) for t, wait, _ in u.goes if wait >= LONG_WAIT]
        for goes in free.values():
            goes.sort()
        plain = lambda name: name if name in free or " the " not in name else name.split(" the ", 1)[-1]          # noqa: E731
        struck, flown, lost, lost_shots = {}, {}, 0, 0
        for told, near in ((blows, True), (shots, False)):
            for t, who, whom, place in told:
                who, whom, best = plain(who), plain(whom), None
                goes = free[who]
                for go in goes[bisect_right(goes, ((t - 1) * MOMENT,)):]:
                    if go[0] > (t + 2) * MOMENT:
                        break
                    tick, k = go
                    if near:
                        by = [j for j in self._beside(k, tick) if self._name(j) == whom]
                        if not by or go in struck and self._name(struck[go]) != whom:
                            continue
                        foe = min(by, key=lambda j: min((abs(h - tick) for h in self.units[j].hurt), default=NEVER))
                        cost = go in struck, not any(abs(h - tick) <= SAME for h in self.units[foe].hurt), abs(tick // MOMENT - t), tick
                    elif go in struck or go in flown:
                        continue
                    else:
                        foe, cost = -1, (abs(tick // MOMENT - t), tick)
                    if best is None or cost < best[0]:
                        best = cost, go, foe
                if best is None:
                    lost, lost_shots = lost + near, lost_shots + (not near)
                elif near:
                    struck.setdefault(best[1], best[2])
                else:
                    flown[best[1]] = place
        return sorted((*go, foe) for go, foe in struck.items()), sorted((*go, *place) for go, place in flown.items() if place), lost, lost_shots

    def run(self) -> dict:
        self._read()
        while len(self.moments) <= self.end // MOMENT:
            self.moments.append(self._blank(self.moments[-1]["round"]))
        self.moments = self.moments[:self.end // MOMENT + 1]
        at = {k: i for i, k in enumerate(self.numbers)}
        told_blows, told_shots = self._told_goes()
        blows, shots, lost, lost_shots = self._matched(told_blows, told_shots)
        arrows = [n for t, k, x, y in shots for n in (t // CLOCK, at[k], x, y)]
        falls = sorted((u.fell, at[k]) for k, u in self.units.items() if u.fell is not None)
        for m in self.moments:
            m["dead"], m["blows"], m["shots"] = [], Counter(), Counter()
        for t, i in falls:
            self.moments[t // MOMENT]["dead"].append(i)
        for t, k, foe in blows:
            self.moments[t // MOMENT]["blows"][self.men[at[k]][0], self.men[at[foe]][0]] += 1
        types = [{"name": n, "kind": k, "size": _size(k), "shoots": _shoots(k), "flies": _flies(k), "pace": _speed(k)} for n, k in self.cast]
        return {"recorded": True, "long": LONG, "wide": WIDE, "types": types, "men": self.men,
                "squads": [{k: s[k] for k in ("side", "title", "chief", "guard", "broke")} | {"summoned": bool(s.get("summoned"))} for s in self.squads],
                "clues": {"blows": len(told_blows), "missed": {k: n for k, n in (("blow", lost), ("shot", lost_shots)) if n}, "shots": len(told_shots)},
                "walk": self._walks(), "hits": _packed([n for t, k, foe in blows for n in (t // CLOCK, at[k], at[foe])]), "arrows": _packed(arrows),
                "falls": [[i, t // CLOCK] for t, i in falls],
                "moments": [self._plain(m, self._centres(t * MOMENT)) for t, m in enumerate(self.moments)]}

    def _centres(self, tick: int) -> list[tuple[float, float]]:
        """The middle of every squad; of an empty one, where it was last."""
        if not hasattr(self, "last"):
            self.last, self.of = [(s["x"], s["y"]) for s in self.squads], defaultdict(list)
            for k, (i, _) in zip(self.numbers, self.men):
                self.of[i].append(self.units[k])
        for i, units in self.of.items():
            here = [u.at(tick) for u in units if u.steps[0][0] <= tick and (u.fell is None or u.fell > tick) and (u.left is None or u.left > tick)]
            if here:
                self.last[i] = sum(x for x, _ in here) / len(here) + 0.5, sum(y for _, y in here) / len(here) + 0.5
        return list(self.last)


def replay(b: Battle, notes: list) -> dict | None:
    """The film of a recorded battle, or None if the recording cannot be of it."""
    r = _Replay(b, notes)
    return r.run() if len({u.owner for u in r.units.values()}) == 2 else None


def attach(battles: list[Battle], recording: Recording | None) -> None:
    """Give every battle its part of the recording. Both are in the order in which they were fought."""
    parts = [(_place(notes), notes) for notes in (recording.battles if recording else []) if notes and notes[-1][0] > 0]
    for b in battles:
        i = next((i for i, (place, _) in enumerate(parts) if place == b.province), None)
        if i is not None:
            b.recorded = parts.pop(i)[1]


def _place(notes: list) -> int:
    """The province of most of those who were hurt or did something."""
    seen = Counter(p for tick, _, rows in notes if tick for p, x in zip(rows["province"].tolist(), rows["x"].tolist()) if p > 0 and x >= 0)
    return seen.most_common(1)[0][0] if seen else -1
