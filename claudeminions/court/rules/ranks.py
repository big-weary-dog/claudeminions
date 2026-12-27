"""Whose the soldiers are that wait in a place: those somebody hired are theirs, and the others are shared out equally. Where a captain of the crown stands, the crown takes half of those."""
from __future__ import annotations

from collections import Counter

from ..facts import Facts
from ..state import CROWN, Court


def deal(court: Court, facts: Facts, at: int) -> dict[str, Counter]:
    """Kinds and numbers of soldiers for everyone with a captain there. In a noble's land they are all the noble's."""
    lord = court.lands.get(at, CROWN)
    here = sorted({court.officers[n] for n, o in facts.officers.items() if o.at == at and o.leads and n in court.officers})
    if lord:
        here = [p for p in here if p == lord]
    waiting, piles = Counter(facts.waiting.get(at, {})), {p: Counter() for p in here}
    marshal = not lord and any(o.at == at and o.leads and o.troops and n not in court.officers for n, o in facts.officers.items())
    turns = here + [CROWN] * (len(here) * marshal)
    for who, place, kind, count in court.levies:
        if who in piles and place == at:
            count = min(count, waiting[kind])
            piles[who][kind] += count
            waiting[kind] -= count
    for i, kind in enumerate(sorted(waiting.elements()) if here else ()):
        if who := turns[(i + facts.month) % len(turns)]:
            piles[who][kind] += 1
    return piles


def gather(court: Court, facts: Facts, officer: int) -> dict[int, int]:
    """Whom a commander can still take from their leader's share, after the orders already given."""
    who, o = court.officers[officer], facts.officers[officer]
    pile, room = deal(court, facts, o.at).get(who, Counter()), o.leads - o.troops
    for a in (row["do"] for row in court.orders.get(who, []) if row["do"]["do"] == "gather"):
        if a["who"] in facts.officers and facts.officers[a["who"]].at == o.at:
            pile = pile - Counter({int(k): n for k, n in a.get("troops", {}).items()})
        if a["who"] == officer:
            room -= sum(a.get("troops", {}).values())
    return dict(Counter(list(pile.elements())[:max(0, room)]))


def levy(court: Court) -> None:
    """Remember who paid for whom this month."""
    court.levies = [[who, a["at"], int(kind), n] for who, rows in court.orders.items() for a in (r["do"] for r in rows)
                    if a["do"] == "hire" for kind, n in a.get("troops", {}).items()]
