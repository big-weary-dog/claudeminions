"""Who did how much to whom in one battle, as plain data.

    ledger(battle)          # a Battle out of battle_log.py

Where the blows were recorded (battle_recorder.Blows: on Linux, while the game hosts) every hit, its damage and the units on both ends are known.
Without them only the hosting log is left. It counts blows and deaths by the names of types, and knows neither hits nor damage: "sure" says so,
and what is unknown is None, never 0.

- `types`: a row for each type of soldier of a side, each commander, and each sort of mount or crew, whose `rider_of` is the row of those in the
  saddle. `health` is what all of them had at the start, None for those who came later. Province defence is in no turn file and has the usual health of its type. `kind` is None where several monsters share
  the name and nothing tells which it is.
- `deeds`: what one row did to another with one weapon or spell. `by` is None for poison, burning, exhaustion and mindless troops that dissolve. `damage` is health really taken;
  `wasted` is what hit harder than the victim had health left. Whoever healed can lose more than `health`. Blows that missed name no weapon: `how` is "" where the type has several.
  The blows of a volley are arrows shot at that type. They can hit others, so hits can be more than blows.
- `casts`: `effect` is what sort of spell it is, "" for the rarer sorts, and `targets` are those it hit or who resisted it. The game tells nothing about
  whom a blessing or a curse reached. `at` is the square it was aimed at.
- Who died is always from the hosting log. The game's own sum of health there counts a mount for a quarter and leaves out squads that broke,
  so it falls otherwise than the damage adds up.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from functools import lru_cache
from typing import NamedTuple

from ..dominions import game_tables
from .battle_log import LEFT, RIGHT, SCENERY, TRAMPLING, Battle, called
from .battle_recorder import Blows

HIT = re.compile(r"(?P<who>.+?) hit (?P<whom>.+?) (?:with a (?P<sort>\S+) attack \((?P<shot>.+)\)(?: in the \w+)?|(?:in|on) .+? with (?P<arm>.+))"
                 r" for (?P<n>-?\d+) points of (?P<what>(?:fatigue |false )?damage)")
TRAMPLED = re.compile(r"(.+?) (?:trampled|tried to trample) (.+?) (?:for|who evaded most of the attack) \(?(\d+) points? of damage")
MISSED = re.compile(r"(.+?) missed (.+)")
STOPPED = re.compile(r"(?P<who>.+?)'s attack with (?P<arm>.+) (?:was repelled by|had no effect)")
SUFFERED = re.compile(r"(?:(?P<whom>.+?) took )?(?P<n>\d+) points? of damage from (?:the |excessive )?(?P<how>.+)")
DISSOLVED = re.compile(r"(?P<whom>.+?) dissolved due to")    # mindless troops whose leader is gone
CAST = re.compile(r"(.+) casts (.+)")
AIMED = re.compile(r"castspell: cnr-?\d+ spl-?\d+ \((.+)\) vis-?\d+ x(-?\d+) y(-?\d+)")
MISSILES = "missiles"
UNEXPLAINED = 0.05                      # of the dead whom the blows may leave open, before kills or damage count as not sure
# What a spell does, by the game's number for it. Only the common ones.
EFFECTS = {**dict.fromkeys((2, 73, 109, 134), "damage"), **dict.fromkeys((1, 21, 43, 126), "summons"), **dict.fromkeys((10, 23), "strengthens"), **dict.fromkeys((4, 97), "frightens"),
           **dict.fromkeys((28, 29), "takes over"), 3: "tires", 7: "poisons", 11: "weakens", 13: "heals", 17: "heartens", 66: "paralyses", 67: "weakens", 81: "whole field", 103: "drains", 128: "stuns"}


class Hit(NamedTuple):
    row: int                            # its place among the blows
    by: int                             # number of a unit, -1 for nobody
    to: int
    how: str
    means: str
    taken: int                          # health it cost; 0 for false damage and exhaustion
    round: int


def attach(battles: list[Battle], blows: Blows | None) -> None:
    """Give every battle its part of the blows. Both are in the order in which they were fought; units who took part in both say which belong together."""
    parts = [(p, {n for _, a, b, *_ in p["rows"] for n in (a, b)}) for p in (blows.battles if blows else [])]
    for b in battles:
        ours = b.owner.keys() | {n for r in b.rounds for _, n, *_ in r.deaths}
        i = next((i for i, (_, theirs) in enumerate(parts) if ours & theirs), None)
        if i is not None:
            b.blows = parts.pop(i)[0]


def ledger(b: Battle) -> dict:
    rows = b.blows["rows"] if b.blows else []
    t = _Types(b, rows)
    dead = {n: (r.number, name, who, how) for r in b.rounds for name, n, who, how in r.deaths if not SCENERY.search(name)}
    for n, (_, name, *_) in dead.items():
        t.rows[t.unit(n, name)]["died"] += 1
    told = _from_blows(b, t, rows, dead) if rows else _from_log(b, t)
    return {"sides": {LEFT: {"nation": b.attacker}, RIGHT: {"nation": b.defender}}, "winner": b.winner, "rounds": len(b.rounds), "types": t.told(), **told}


def _from_blows(b: Battle, t: _Types, rows: list, dead: dict[int, tuple]) -> dict:
    book, casts, latest, spells = _Book(), [], {}, {m[2] for *_, level, text in rows if level == 1 and (m := CAST.match(text))}
    when = _rounds(rows, dead)
    aimed: dict[str, list] = defaultdict(list)
    for line in b.lines:
        if m := AIMED.match(line):
            aimed[m[1]].append([int(m[2]), int(m[3])])
    hits, arms, misses, dissolved = [], defaultdict(set), [], set()
    targets: dict[int, dict] = defaultdict(dict)                # place of a cast -> row of a type -> what it did to them
    by_cast: dict[int, int] = {}                                # place of a hit -> place of its cast

    def target(cast: int, to: int) -> dict:
        return targets[cast].setdefault(to, {"to": to, "count": 0, "resisted": 0, "damage": 0, "kills": 0})

    for i, ((_, who, whom, level, text), at) in enumerate(zip(rows, when)):
        to = whom if whom >= 0 else who
        if level == 1:
            if m := CAST.match(text):
                latest[who] = latest[who, m[2]] = len(casts)
                casts.append({"round": at, "by": t.unit(who, m[1]), "spell": m[2], "at": aimed[m[2]].pop(0) if aimed.get(m[2]) else None, "effect": _effect(m[2]), "targets": []})
        elif level == 4:                                        # only the resisted are kept
            if who in latest and to in t.names and not SCENERY.search(t.names[to]):
                target(latest[who], t.unit(to))["resisted"] += 1
        elif to in t.names and SCENERY.search(t.names[to]):
            continue
        elif m := HIT.match(text):
            how = m["shot"] or m["arm"]
            means = "spell" if how in spells and ((who, how) in latest or who < 0) else "melee" if m["arm"] else "shot" if m["sort"] == "ranged" else "other"
            if means == "spell" and (who, how) in latest:
                by_cast[i] = latest[who, how]
            if means in ("melee", "shot"):
                arms[t.unit(who, m["who"]), means].add(how)
            hits.append(Hit(i, who, to, how, means, max(0, int(m["n"])) if m["what"] == "damage" else 0, at))
        elif m := TRAMPLED.match(text):
            hits.append(Hit(i, who, to, TRAMPLING, "trample", int(m[3]), at))
        elif m := STOPPED.match(text):
            arms[t.unit(who, m["who"]), "melee"].add(m["arm"])
            if whom >= 0:
                book.add(at, t.unit(who), t.unit(to), m["arm"], "melee", blows=1)
        elif m := MISSED.match(text):
            misses.append((at, t.unit(who, m[1]), t.unit(to, m[2])))
        elif DISSOLVED.match(text):
            dissolved.add(to)
        elif m := SUFFERED.search(text):
            hits.append(Hit(i, -1, to, m["how"], "other", 0 if "false" in text else int(m["n"]), at))
    for at, by, to in misses:
        known = arms[by, "melee"]
        book.add(at, by, to, next(iter(known)) if len(known) == 1 else "", "melee", blows=1)
    shot = defaultdict(Counter)
    for r in b.rounds:
        for (who, whom), n in r.shots.items():
            if not SCENERY.search(whom):
                by, to = t.pair(who, whom)
                shot[r.number][by, to] += n
    for at, pairs in shot.items():
        for (by, to), n in pairs.items():
            known = arms[by, "shot"]
            book.add(at, by, to, next(iter(known)) if len(known) == 1 else MISSILES, "shot", blows=n)
    unknown = short = 0                                         # dead whom nothing killed, and dead who lost less health than they had
    suffered = defaultdict(list)
    for h in hits:
        suffered[h.to].append(h)
    for n, blows in suffered.items():
        to, left = t.unit(n), t.health(n)
        fatal = _fatal(blows, rows, left) if n in dead and n not in dissolved else None
        if fatal and n in t.units and sum(h.taken for h in blows) < left - 1:       # of others only the usual health is known, and elementals shrink
            short += 1
            unknown += "(target was killed)" not in rows[fatal.row][4]
        for h in blows:
            real = h.taken if n not in dead or left is None else min(h.taken, max(0, left))     # who lives may have healed in between, so all of it counts
            if left is not None:
                left -= real
            by = t.unit(h.by) if h.by >= 0 else None
            blow = {"blows": None if h.means in ("other", "spell", "shot") else 1}
            book.add(h.round, by, to, h.how, h.means, **blow, hits=1, damage=real, wasted=h.taken - real, kills=int(h is fatal))
            if h.row in by_cast:
                one = target(by_cast[h.row], to)
                one["count"] += 1
                one["damage"] += real
                one["kills"] += h is fatal
    for n, (at, name, *_) in dead.items():
        if n in dissolved:
            book.add(at, None, t.unit(n, name), "dissolved", "other", kills=1)
        elif n not in suffered:                                 # whatever killed it left no line
            unknown, short = unknown + 1, short + 1
            book.add(at, None, t.unit(n, name), "", "other", kills=1)
    for i, c in enumerate(casts):
        c["targets"] = list(targets[i].values())
    whole, some = b.blows["whole"], max(1, UNEXPLAINED * len(dead))
    return {**book.told(), "casts": casts, "sure": {"kills": whole and unknown <= some, "blows": whole, "hits": whole, "damage": whole and short <= some}}


def _fatal(blows: list[Hit], rows: list, health: int | None) -> Hit:
    """The hit that a unit died of: the one the game calls so, else the one that took the last of its health, else the last that hurt."""
    left = health
    for h in blows:
        if "(target was killed)" in rows[h.row][4]:
            return h
        if left is not None and h.taken and (left := left - h.taken) <= 0:
            return h
    return next((h for h in reversed(blows) if h.taken), blows[-1])


def _rounds(rows: list, dead: dict[int, tuple]) -> list[int]:
    """The round of each row. It was noted when the row was seen, which can be a little late; the hosting log knows exactly when somebody the game calls killed died."""
    out, high = [r[0] for r in rows], 0
    sure = {i: dead[whom][0] for i, (_, _, whom, _, text) in enumerate(rows) if whom in dead and "(target was killed)" in text}
    after = None
    for i in range(len(rows) - 1, -1, -1):
        after = sure.get(i, after)
        out[i] = out[i] if after is None else min(out[i], after)
    for i in range(len(rows)):
        high = out[i] = max(out[i], high, sure.get(i, 0))
    return out


def _from_log(b: Battle, t: _Types) -> dict:
    """The same by names alone. The log names whoever acted last before a death. If that was a blow at the enemy and one of their own side fell, nobody knows who did it."""
    book, casts = _Book(), []
    for r in b.rounds:
        spells = {spell for _, spell in r.spells}
        for (who, whom, how), n in r.strikes.items():
            if not SCENERY.search(whom):
                book.add(r.number, *t.pair(who, whom), how, "melee", blows=n, hits=None, damage=None, wasted=None)
        for (who, whom), n in r.shots.items():
            if not SCENERY.search(whom):
                book.add(r.number, *t.pair(who, whom), MISSILES, "shot", blows=n, hits=None, damage=None, wasted=None)
        for name, n, who, how in r.deaths:
            if SCENERY.search(name):
                continue
            to = t.unit(n, name)
            by = t.named(who, t.rows[to]["side"]) if who else None
            if by is not None and how == TRAMPLING:             # the log names the rider, but it is the beast that tramples
                by = t.mount(by)
            means = "trample" if how == TRAMPLING else "shot" if how == MISSILES else "spell" if how in spells else "melee" if how else "other"
            if means == "melee" and (who, name, how) not in r.strikes:
                by, how, means = None, "", "other"
            book.add(r.number, by, to, how, means, kills=1, blows=None, hits=None, damage=None, wasted=None)
        casts += [{"round": r.number, "by": t.named(who), "spell": spell, "at": None, "effect": _effect(spell), "targets": None} for who, spell in r.spells]
    return {**book.told(), "casts": casts, "sure": {"kills": False, "blows": False, "hits": False, "damage": False}}


class _Book:
    """Deeds, added up for the battle and for each round."""
    PARTS = ("blows", "hits", "damage", "wasted", "kills")

    def __init__(self):
        self.rounds: dict[int, dict] = defaultdict(dict)

    def add(self, at: int, by: int | None, to: int, how: str, means: str, **parts: int | None) -> None:
        self._put(self.rounds[at], (by, to, how, means), {p: parts.get(p, 0) for p in self.PARTS})

    def _put(self, rows: dict, key: tuple, parts: dict) -> None:
        old = rows.get(key)
        rows[key] = parts if old is None else {p: old[p] if n is None else n if old[p] is None else old[p] + n for p, n in parts.items()}

    def _rows(self, rows: dict) -> list[dict]:
        out = [{"by": by, "to": to, "how": how, "means": means, **parts} for (by, to, how, means), parts in rows.items()]
        return sorted(out, key=lambda d: (-(d["damage"] or 0), -d["kills"], -(d["blows"] or 0)))

    def told(self) -> dict:
        whole: dict = {}
        for rows in self.rounds.values():
            for key, parts in rows.items():
                self._put(whole, key, parts)
        return {"deeds": self._rows(whole), "by_round": [{"round": at, "deeds": self._rows(rows)} for at, rows in sorted(self.rounds.items())]}


class _Types:
    def __init__(self, b: Battle, rows: list):
        self.b, self.rows, self.of, self.where = b, [], {}, {}
        self.units = {u.number: u for u in b.units}
        self.chiefs = {c.unit.number: c.name for c in b.leaders}
        self.names: dict[int, str] = {}                         # as the blows call them
        self.fought: dict[int, Counter] = defaultdict(Counter)  # number of a unit -> sides of those it fought, for whoever was called during the battle
        for _, who, whom, _, text in rows:
            if m := HIT.match(text) or TRAMPLED.match(text) or MISSED.match(text):
                self.names.setdefault(who, m[1])
                self.names.setdefault(whom, m[2])
                for one, other in ((who, whom), (whom, who)):
                    self.fought[one][b.owner.get(other, "")] += 1
            elif m := STOPPED.match(text):
                self.names.setdefault(who, m["who"])
            elif (m := SUFFERED.match(text) or DISSOLVED.match(text)) and m["whom"]:
                self.names.setdefault(whom if whom >= 0 else who, m["whom"])
        for u in sorted(b.units, key=lambda u: (u.number not in self.chiefs, bool(u.rider))):
            row = self.rows[self.unit(u.number)]
            row["start"] += 1
            row["health"] = (row["health"] or 0) + u.health
        for name, n in b.guards.items():
            row = self.rows[self._row(RIGHT, name, self.kind(name))]
            row["start"] += n
            each = _health(name, row["kind"])
            row["health"] = None if each is None else (row["health"] or 0) + n * each

    def _row(self, side: str, name: str, kind: int | None, chief: str = "", rider_of: int | None = None) -> int:
        key = side, name, chief, rider_of
        if key not in self.where:
            self.where[key] = len(self.rows)
            self.rows.append({"id": len(self.rows), "side": side, "kind": kind, "name": name, "commander": chief, "start": 0, "died": 0, "fled": 0, "health": None, "rider_of": rider_of})
        return self.where[key]

    def unit(self, n: int, name: str = "") -> int:
        """The row of a unit by its number. Whoever is in no list of the turn file came later or is of the province defence, and goes by *name*."""
        if n not in self.of:
            if u := self.units.get(n):
                rider = self.unit(u.rider) if u.rider in self.units and u.rider != n else None
                side = LEFT if u.owner == self.b.attacker else RIGHT
                self.of[n] = self._row(side, called(u.kind), u.kind, self.chiefs.get(n, ""), rider)
            else:
                name = self.names.get(n) or name or "somebody"
                self.of[n] = self._row(self.b.whose(name, n) or self._against(n), name, self.kind(name))
        return self.of[n]

    def _against(self, n: int) -> str:
        """The side of a unit in no list: not that of most of those it fought."""
        met = self.fought[n]
        return "" if met[LEFT] == met[RIGHT] else RIGHT if met[LEFT] > met[RIGHT] else LEFT

    def health(self, n: int) -> int | None:
        if n in self.units:
            return self.units[n].health
        row = self.rows[self.unit(n)]
        return _health(row["name"], row["kind"])

    def kind(self, name: str) -> int | None:
        """Several monsters can share a name. Then it is the one that a unit in the turn file is, if there is just one such, else nobody knows."""
        listed = {u.kind for u in self.units.values() if called(u.kind) == name}
        found = listed or {k for k, _ in _alike(name)}
        return next(iter(found)) if len(found) == 1 else None

    def named(self, name: str, foe: str = "") -> int:
        """The row the hosting log means by a name, "Amazon" or "Cyca the Jade Priestess". Where both sides have one it is no friend of side *foe*."""
        found = ([r for r in self.rows if r["name"] == name and not r["commander"]]
                 or [r for r in self.rows if r["commander"] and (name.startswith(f"{r['commander']} the ") or name in (r["commander"], r["name"]))]
                 or [r for r in self.rows if name.endswith(f" on {r['name']}")])
        found = [r for r in found if r["side"] != foe] or found
        return max(found, key=lambda r: r["start"])["id"] if found else self._row(self.b.whose(name), name, self.kind(name))

    def mount(self, rider: int) -> int:
        """The row of what those of a row ride: the one with the most health, where there is a crew too."""
        own = [r for r in self.rows if r["rider_of"] == rider]
        return max(own, key=lambda r: (r["health"] or 0) / (r["start"] or 1))["id"] if own else rider

    def pair(self, who: str, whom: str) -> tuple[int, int]:
        """The rows of a striker and of whom it struck: foes, if the names allow it."""
        by = self.named(who)
        to = self.named(whom, self.rows[by]["side"])
        return self.named(who, self.rows[to]["side"]), to

    def told(self) -> list[dict]:
        ran: Counter = Counter()
        for n in self.b.runaways:
            if n in self.units:
                self.rows[self.unit(n)]["fled"] += 1
                ran[called(self.units[n].kind), self.b.whose("", n)] += 1
        for (name, side), n in self.b.ran.items():              # and those who are in no list, by name
            if (rest := n - ran[name, side]) > 0 and (own := [r for r in self.rows if r["name"] == name and r["side"] == side and not r["commander"]]):
                here = min(rest, own[0]["start"] - own[0]["died"] - own[0]["fled"])
                own[0]["fled"] += max(0, here)
        return self.rows


@lru_cache(None)
def _alike(name: str) -> tuple[tuple[int, int], ...]:
    """Number and health of every monster with a name."""
    plain = name.split(" the ", 1)[-1]
    try:
        return tuple((k.number, k.health) for k in game_tables.kinds() if k.name == plain)
    except (LookupError, OSError, ValueError):
        return ()


def _health(name: str, kind: int | None) -> int | None:
    """The usual health of a monster; None where those who share its name differ in it and *kind* does not tell which it is."""
    found = {health for number, health in _alike(name) if kind in (None, number)}
    return found.pop() if len(found) == 1 else None


@lru_cache(None)
def _effect(spell: str) -> str:
    try:
        found = {EFFECTS.get(s.effect, "") for s in game_tables.spells() if s.name == spell and not s.ritual}
    except (LookupError, OSError, ValueError):
        return ""
    return found.pop() if len(found) == 1 else ""
