"""One battle as plain data: who went in and how they stood, who died, and who did it with what.

    battle(turn, b)         # *turn* is the turn file of the month that begins with the battle, *b* a Battle out of battle_log.py

Who did how much to whom, and what "sure" means, comes from battles/battle_ledger.py. This adds the land, how many of a type were the
province's own defence ("guard"), what became of both armies round by round, and how they were told to stand.
"""
from __future__ import annotations

import struct
from collections import Counter, defaultdict
from types import SimpleNamespace

from ..battles import battle_ledger
from ..battles.battle_log import LEFT, RIGHT, Battle, called
from ..dominions.special_orders import SQUADS, Actions

STANDS = {LEFT: 24, RIGHT: 76}          # the middle of each side's own ground, on a field of 100 by 50
WIDE = 50


def battle(turn: bytes, b: Battle) -> dict:
    told = battle_ledger.ledger(b)
    for t in told["types"]:
        t["guard"] = b.guards[t["name"]] if t["side"] == RIGHT and not t["commander"] and t["rider_of"] is None else 0
    fell: dict[int, Counter] = defaultdict(Counter)
    for r in told["by_round"]:
        for d in r["deeds"]:
            fell[r["round"]][d["to"]] += d["kills"]
    rounds = [{"round": r.number, "health": [r.health.get(LEFT), r.health.get(RIGHT)], "died": (+fell[r.number]).most_common(),
               "broke": Counter(r.broke).most_common(), "routed": r.routed} for r in b.rounds]
    return {**told, "land": b.province, "by_round": rounds, "squads": squads(turn, b, told["types"])}


def squads(turn: bytes, b: Battle, types: list[dict]) -> list[dict]:
    """How both armies were told to stand and what to do, in squares of a field of 100 by 50. The attacker comes from the left."""
    out, file = [], SimpleNamespace(body=turn)              # both armies are in the turn file; the orders have only our own
    groups: dict[tuple, Counter] = {}
    heads = {c.unit.number: c.name for c in b.leaders}
    row = {(t["side"], t["name"], t["commander"]): t["id"] for t in types if t["commander"] or t["rider_of"] is None}
    there = {u.number for u in b.units}

    def of(u) -> int:
        return row[LEFT if u.owner == b.attacker else RIGHT, called(u.kind), heads.get(u.number, "")]

    for u in b.units:
        if u.number not in heads and (u.rider == u.number or u.rider not in there):
            groups.setdefault((u.owner, u.squad), Counter())[of(u)] += 1

    def put(owner: int, men: Counter, plan: dict, chief: int | None = None, under: int | None = None) -> None:
        side = LEFT if owner == b.attacker else RIGHT
        x, y = STANDS[side] + (1 if side == LEFT else -1) * plan.get("x", 0), WIDE // 2 + plan.get("y", 0)
        out.append({"side": side, "x": x, "y": y, "men": men.most_common(), "chief": chief, "under": under, **{k: plan.get(k, "none") for k in ("order", "target", "formation")}})

    for c in b.leaders:
        plan, me = Actions.battle_plan(file, c), of(c.unit)
        numbers = struct.unpack_from("<5i", turn, c.at + SQUADS)
        put(c.unit.owner, Counter(), plan["stand"], chief=me)
        for number, how in zip(numbers, plan["squads"]):
            if number >= 0 and (men := groups.pop((c.unit.owner, number), None)):
                put(c.unit.owner, men, how, under=me)
    for (owner, _), men in groups.items():
        put(owner, men, {})
    guards = Counter({t["id"]: t["guard"] for t in types if t["guard"]})
    if guards:
        put(b.defender, guards, {"x": 2})
    return out
