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
        sighted(memory, b)
        foe, theirs = (b.defender, "defender") if b.attacker == me else (b.attacker, "attacker")
        if b.winner == me:
            guard.pop(str(b.province), None)
        else:
            if temper.only_provoked and foe > 4 and b.attacker != me and foe not in memory.setdefault("foes", []):
                memory["foes"].append(foe)                  # they came to us
            beaten(memory, me, b, theirs)
        if foe > 4:
            fought.append([foe, b.winner == me])


def sighted(memory: dict, b) -> None:
    """Whom we met in this land, less the dead, in place of what stood there before."""
    seen = memory.setdefault("seen", {})
    old = seen.pop(str(b.province), None)
    if left := garrisons.met(b):
        if garrisons.leaderless(old):
            left.pop("leaders", None)                       # they held without any: whatever we thought of that was wrong here
        seen[str(b.province)] = left


def beaten(memory: dict, me: int, b, theirs: str) -> None:
    """How strong to think whoever holds this land is, after we did not win there. *theirs* is their side of the battle."""
    guard, land = memory["guard"], str(b.province)
    left = [r.health[theirs] for r in b.rounds if theirs in r.health]
    guard[land] = max(150, left[-1] if left else 0) * 1.15
    if b.attacker == me and (sent := memory.get("sent", {}).get(land)):
        guard[land] = max(guard[land], 1.5 * sent / unit_strength.PER_HEALTH)     # never again with so few
