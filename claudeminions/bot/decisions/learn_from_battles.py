"""What a month's battles teach: who stands where, how strong those are who beat us, who came for us, and what there is to write about."""
from __future__ import annotations

from collections import Counter

from ..questions import garrisons, unit_strength
from .temperament import Temper


def learn(memory: dict, temper: Temper, me: int, battles: list) -> None:
    """Puts what nation *me* saw in this month's battles into *memory*."""
    guard, fought = memory.setdefault("guard", {}), memory.setdefault("fought", [])
    memory["fields"] = sorted({b.province for b in battles if me in b.sides})       # where we fought last month
    storming = memory.pop("storming", {})                   # forts that we meant to storm: a relief may have come between
    for b in battles:
        if me not in b.sides:
            continue
        counted = sighted(memory, b)
        foe, theirs = (b.defender, "defender") if b.attacker == me else (b.attacker, "attacker")
        if b.winner == me or counted:
            guard.pop(str(b.province), None)                # we know who is left there, so nothing has to be guessed from our defeat
        else:
            beaten(memory, me, b, theirs)
        if b.winner != me and temper.only_provoked and foe > 4 and b.attacker != me and foe not in memory.setdefault("foes", []):
            memory["foes"].append(foe)                      # they came to us
        inside = memory.setdefault("inside", {})
        if b.attacker == me and (turn := storming.get(str(b.province))):       # only a storm shows who is inside
            memory.setdefault("looked inside", {})[str(b.province)] = turn
            if b.winner == me or b.certain:
                inside.pop(str(b.province), None)
            if b.winner != me and b.certain:
                gone = {n for r in b.rounds for _, n, *_ in r.deaths}
                inside[str(b.province)] = dict(Counter(str(u.kind) for u in b.units if u.owner == foe and u.number not in gone))
        if foe > 4 and not (b.attacker == me and sum(u.owner == me for u in b.units) == 1):       # one who only looked into a fort lost no battle
            fought.append([foe, b.winner == me])


def sighted(memory: dict, b) -> bool:
    """Whom we met in this land, less the dead, in place of what stood there before. True if the battle showed everyone who is left."""
    seen = memory.setdefault("seen", {})
    old = seen.pop(str(b.province), None)
    if left := garrisons.met(b):
        if garrisons.leaderless(old):
            left.pop("leaders", None)                       # they held without any: whatever we thought of that was wrong here
        seen[str(b.province)] = left
    return bool(left)


def beaten(memory: dict, me: int, b, theirs: str) -> None:
    """How strong to think whoever holds this land is, after we did not win there and could not count them. *theirs* is their side of the battle."""
    guard, land = memory["guard"], str(b.province)
    left = [r.health[theirs] for r in b.rounds if theirs in r.health]
    guard[land] = max(150, left[-1] if left else 0) * 1.15
    if b.attacker == me and (sent := memory.get("sent", {}).get(land)):
        guard[land] = max(guard[land], 1.5 * sent / unit_strength.PER_HEALTH)     # never again with so few
