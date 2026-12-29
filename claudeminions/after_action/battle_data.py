"""One battle as plain data: who went in and how they stood, who died, and who did it with what.

    battle(turn, b)         # *turn* is the turn file of the month that begins with the battle, *b* a Battle out of battle_log.py

"types" and "deeds" have the shape that the ledger of blows and damage has too: a number nobody knows is None and never 0. Types are told apart by
the numbers of the units, which the log gives for all who die. Of a killer it has only the name; where both armies have such soldiers, whoever
kills is taken for a foe of the dead. The log names whoever acted last before a death. That is nobody's deed if it was a blow at the enemy and one of
their own side fell: then the killer is None. Tramplers have lines of their own, which `trampled` reads.
"""
from __future__ import annotations

import re
import struct
from collections import Counter
from functools import lru_cache
from types import SimpleNamespace

from ..battles import battle_log
from ..battles.battle_log import LEFT, RIGHT, Battle, called
from ..dominions import game_tables
from ..dominions.special_orders import SQUADS, Actions
from ..text_adventure import kept_battles

STANDS = {LEFT: 24, RIGHT: 76}          # the middle of each side's own ground, on a field of 100 by 50
WIDE = 50
TRAMPLES = re.compile(r"(.+) trampling square with ")


def battle(turn: bytes, b: Battle) -> dict:
    types = _Types(b)
    kills, blows, rounds, under = Counter(), Counter(), [], trampled(b)
    for r in b.rounds:
        dead = Counter()
        for name, number, who, how in r.deaths:
            if battle_log.SCENERY.search(name):
                continue
            victim = types.of(name, number)
            types.rows[victim]["died"] += 1
            dead[victim] += 1
            if number in under:
                who, how = under[number], "Trampling"
            by = types.named(who, foe=victim, how=how) if who else None
            if by is not None and types.rows[by]["side"] == types.rows[victim]["side"] and any(k[0] == who and k[2] == how for k in r.strikes) and (who, name, how) not in r.strikes:
                by, how = None, ""
            kills[by, victim, how] += 1
        for (who, whom, how), n in [*r.strikes.items(), *(((*pair, "missiles"), n) for pair, n in r.shots.items())]:
            if battle_log.SCENERY.search(whom):
                continue
            by = types.named(who, foe=types.sure(whom), how=how)
            blows[by, types.named(whom, foe=by), how] += n
        rounds.append({"round": r.number, "health": [r.health.get(LEFT), r.health.get(RIGHT)], "died": sorted(dead.items(), key=lambda x: -x[1]),
                       "casts": [[types.named(who), spell, n] for (who, spell), n in Counter(r.spells).items()], "broke": [[types.named(who), n] for who, n in Counter(r.broke).items()],
                       "routed": r.routed})
    return {"land": b.province, "winner": b.winner, "sides": {LEFT: {"nation": b.attacker}, RIGHT: {"nation": b.defender}}, "rounds": len(b.rounds), "types": types.told(),
            "deeds": _deeds(b, kills, blows), "by_round": rounds, "squads": squads(turn, b, types), "sure": {"kills": True, "blows": True, "hits": False, "damage": False}}


def trampled(b: Battle) -> dict[int, str]:
    """Unit number -> who rode or stamped it to death."""
    out, now = {}, ""
    for line in b.lines:
        if m := TRAMPLES.match(line):
            now = m[1]
        elif now and (m := battle_log.GONE.match(line)):
            if int(m[3]) <= 0 and m[5]:
                out[int(m[2])] = now
        elif now and not line.startswith(("trampunit", "makespace")):
            now = ""
    return out


def _deeds(b: Battle, kills: Counter, blows: Counter) -> list[dict]:
    """A volley kills with the shooters' weapon, but the log counts it as shots at somebody, so its shots go to the kills with missiles."""
    spells = {spell for r in b.rounds for _, spell in r.spells}
    struck = {(by, how) for by, _, how in blows if how != "missiles"}
    rows: dict[tuple, dict] = {}
    for by, to, how in dict.fromkeys([*blows, *kills]):
        means = "trample" if how == "Trampling" else "shot" if how == "missiles" else "spell" if how in spells else "melee" if (by, how) in struck else "shot" if any(k[0] == by and k[2] == "missiles" for k in blows) else "other"
        row = rows.setdefault((by, to, "missiles" if means == "shot" else how), {"by": by, "to": to, "how": "missiles" if means == "shot" else how or "", "means": means, "blows": None, "hits": None,
                                                                            "damage": None, "wasted": None, "kills": 0})
        if (by, to, how) in blows:
            row["blows"] = blows[by, to, how]
        if (by, to, how) in kills:
            row["kills"] += kills[by, to, how]
            if means == "shot" and how:
                row["how"] = how
    return sorted(rows.values(), key=lambda d: (-d["kills"], -(d["blows"] or 0)))


class _Types:
    """One row for each type of soldier of a side, one for each commander, and one for each sort of mount or crew."""

    def __init__(self, b: Battle):
        self.b, self.rows, self.at, self.by_name = b, [], {}, {}
        heads = {c.unit.number: c.name for c in b.leaders}
        for u in sorted(b.units, key=lambda u: (u.number not in heads, bool(u.rider))):
            side = LEFT if u.owner == b.attacker else RIGHT
            chief = heads.get(u.number, "")
            i = self._row(side, called(u.kind), u.kind, chief, bool(u.rider), "start" if not chief else u.number)
            self.at[u.number] = i
            self.rows[i]["start"] += 1
            self.rows[i]["health"] += u.health
        for name, n in b.guards.items():
            i = self._row(RIGHT, name, kept_battles._kind(name), "", False, "guard")
            self.rows[i] |= {"start": self.rows[i]["start"] + n, "guard": True}

    def _row(self, side: str, name: str, kind: int, chief: str, beside: bool, sort) -> int:
        key = side, name, kind, chief, beside, sort
        if key not in self.by_name:
            self.by_name[key] = len(self.rows)
            self.rows.append({"id": len(self.rows), "side": side, "kind": kind, "name": name, "commander": chief, "beside": beside, "guard": False, "start": 0, "died": 0, "fled": 0, "health": 0})
        return self.by_name[key]

    def like(self, name: str) -> list[dict]:
        """The rows that the log can mean by a name: "Amazon", or "Cyca the Jade Priestess"."""
        found = [r for r in self.rows if r["name"] == name and not r["commander"]] or [r for r in self.rows if r["commander"] and name in (r["commander"], f"{r['commander']} the {r['name']}")]
        return (found or [r for r in self.rows if r["commander"] and (name.startswith(f"{r['commander']} the ") or name == r["name"])]
                or [r for r in self.rows if name.endswith(f" on {r['name']}")])

    def sure(self, name: str) -> int | None:
        """The row of a name that only one side has."""
        found = self.like(name)
        return found[0]["id"] if len({r["side"] for r in found}) == 1 else None

    def of(self, name: str, number: int) -> int:
        """Who died. Whoever is in no list of the turn file came during the battle, or is of the province's own defence."""
        if number in self.at:
            return self.at[number]
        side = self.b.whose(name, number)
        guards = [r["id"] for r in self.rows if r["guard"] and r["name"] == name]
        return guards[0] if guards and side != LEFT else self._row(side, name, kept_battles._kind(name), "", False, "came")

    def named(self, name: str, foe: int | None = None, how: str = "") -> int:
        """Who did something. Of two types with one name it is the one with that weapon."""
        found = self.like(name)
        if foe is not None and len({r["side"] for r in found}) > 1:
            found = [r for r in found if r["side"] != self.rows[foe]["side"]] or found
        if len({r["commander"] for r in found}) > 1:                # one of several leaders whom the log does not call by name
            return self._row(found[0]["side"], name, found[0]["kind"], "", False, "one of them")
        if found:
            return max(found, key=lambda r: (how in _arms(r["kind"]), not r["beside"], r["start"]))["id"]
        return self._row(self.b.whose(name), name, kept_battles._kind(name), "", False, "came")

    def told(self) -> list[dict]:
        for (name, side), n in self.b.ran.items():
            for r in sorted((r for r in self.like(name) if r["side"] == side), key=lambda r: r["beside"]):
                here = min(n, r["start"] - r["died"] - r["fled"])
                r["fled"], n = r["fled"] + here, n - here
        return self.rows


@lru_cache(maxsize=None)
def _arms(kind: int) -> frozenset[str]:
    try:
        return frozenset(a.name for a in game_tables.kind(kind).arsenal)
    except (game_tables.DataError, LookupError, OSError, ValueError, struct.error):
        return frozenset()


def squads(turn: bytes, b: Battle, types: _Types) -> list[dict]:
    """How both armies were told to stand and what to do, in squares of a field of 100 by 50. The attacker comes from the left."""
    out, file = [], SimpleNamespace(body=turn)              # both armies are in the turn file; the orders have only our own
    groups: dict[tuple, Counter] = {}
    heads = {c.unit.number for c in b.leaders}
    for u in b.units:
        if u.number not in heads and not u.rider:
            groups.setdefault((u.owner, u.squad), Counter())[types.at[u.number]] += 1

    def put(owner: int, men: Counter, plan: dict, chief: int | None = None, under: int | None = None) -> None:
        side = LEFT if owner == b.attacker else RIGHT
        x, y = STANDS[side] + (1 if side == LEFT else -1) * plan.get("x", 0), WIDE // 2 + plan.get("y", 0)
        out.append({"side": side, "x": x, "y": y, "men": men.most_common(), "chief": chief, "under": under, **{k: plan.get(k, "none") for k in ("order", "target", "formation")}})

    for c in b.leaders:
        plan, me = Actions.battle_plan(file, c), types.at[c.unit.number]
        numbers = struct.unpack_from("<5i", turn, c.at + SQUADS)
        put(c.unit.owner, Counter(), plan["stand"], chief=me)
        for number, how in zip(numbers, plan["squads"]):
            if number >= 0 and (men := groups.pop((c.unit.owner, number), None)):
                put(c.unit.owner, men, how, under=me)
    for (owner, _), men in groups.items():
        put(owner, men, {})
    guards = Counter({r["id"]: r["start"] for r in types.rows if r["guard"]})
    if guards:
        put(b.defender, guards, {"x": 2})
    return out
