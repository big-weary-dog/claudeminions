"""Whose gold it is. The nation has one treasury; this says who may spend how much of it. What is nobody's is the crown's."""
from __future__ import annotations

from ..facts import Facts
from ..state import Court

SHARE = 0.7                 # of a land's gold for its noble
WAGE = 20                   # a captain's, each month, or
PART = 0.04                 # this part of what the nation earns, if that is more


def crown(court: Court, facts: Facts) -> int:
    return facts.gold - sum(p.gold for p in court.people.values())


def pay(court: Court, facts: Facts) -> None:
    """The month's income. Nobody is promised gold that the treasury does not have."""
    wage = max(WAGE, round(PART * sum(x.income for x in facts.lands.values())))
    for p in court.people.values():
        p.gold += round(SHARE * sum(facts.lands[n].income for n in court.holds(p.id))) if p.noble else wage
    promised = sum(p.gold for p in court.people.values())
    if promised > facts.gold:
        for p in court.people.values():
            p.gold = max(0, p.gold * max(0, facts.gold) // promised)
