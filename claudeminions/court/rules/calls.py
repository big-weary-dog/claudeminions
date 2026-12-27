"""Calls to arms: someone names a land to take, and everybody sees who marches. A nation wins with its companies together."""
from __future__ import annotations

from ..facts import Facts
from ..state import Call, Court


def make(court: Court, facts: Facts, who: str, land: int, words: str) -> Call:
    """Raises ValueError with the reason if nobody can be called there."""
    if land in facts.lands:
        raise ValueError("That is our own land.")
    if not any(land in x.near for x in facts.lands.values()):
        raise ValueError("That does not border our land.")
    if any(c.land == land for c in court.calls):
        raise ValueError("There is a call for that land already. March with them.")
    if any(c.by == who for c in court.calls):
        raise ValueError("One call at a time.")
    call = Call(land, who, words.strip())
    court.calls.append(call)
    return call


def marching(court: Court, land: int) -> dict[int, str]:
    """The commanders with orders to go there, and whose they are."""
    return {o["do"]["who"]: who for who, rows in court.orders.items() for o in rows if o["do"]["do"] == "move" and o["do"]["to"] == land}
