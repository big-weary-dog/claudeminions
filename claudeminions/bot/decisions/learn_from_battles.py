"""What a month's battles teach: who stands where, how strong those are who beat us, who came for us, and what there is to write about."""
from __future__ import annotations

from ..questions import garrisons, unit_strength
from .temperament import Temper


def learn(memory: dict, temper: Temper, me: int, battles: list) -> None:
    """Puts what nation *me* saw in this month's battles into *memory*."""
    guard, fought = memory.setdefault("guard", {}), memory.setdefault("fought", [])
    memory["fields"] = sorted({b.province for b in battles if me in b.sides})       # where we fought last month
    for b in battles:
        if me not in b.sides:
            continue
        counted = sighted(memory, b)
        foe, theirs = (b.defender, "defender") if b.attacker == me else (b.attacker, "attacker")
        if b.winner == me or counted:
            guard.pop(str(b.province), None)                # we know who is left there, so nothing has to be guessed from our defeat
        else:
            beaten(memory, me, b, theirs)
        if b.attacker == me:
            attacked(memory, me, b)
        if b.winner != me and temper.only_provoked and foe > 4 and b.attacker != me and foe not in memory.setdefault("foes", []):
            memory["foes"].append(foe)                      # they came to us
        if foe > 4:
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


def attacked(memory: dict, me: int, b) -> None:
    """After a defeat we keep the chance that we gave ourselves there: questions/attack_odds.py then doubts what it knows of that garrison."""
    defeats, land = memory.setdefault("defeats", {}), str(b.province)
    if b.winner == me:
        defeats.pop(land, None)
    elif land in (promised := memory.get("promised", {})):
        defeats.setdefault(land, []).append(promised[land])


def beaten(memory: dict, me: int, b, theirs: str) -> None:
    """How strong to think whoever holds this land is, after we did not win there and could not count them. *theirs* is their side of the battle."""
    guard, land = memory["guard"], str(b.province)
    left = [r.health[theirs] for r in b.rounds if theirs in r.health]
    guard[land] = max(150, left[-1] if left else 0) * 1.15
    if b.attacker == me and (sent := memory.get("sent", {}).get(land)):
        guard[land] = max(guard[land], 1.5 * sent / unit_strength.PER_HEALTH)     # never again with so few
