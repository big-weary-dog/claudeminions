"""Who leads and who rules: commanders for everyone, forts for the renowned, and what is lost again."""
from __future__ import annotations

from ..facts import Facts
from ..state import CROWN, Court, Person

WORTHY = 3                  # renown that a captain needs before a fort is given to them
AROUND = 2                  # steps from a fort to the lands that come with it
MOST = 6                    # commanders under one person
CROWN_KEEPS = 3             # one commander in this many stays with the crown, once everyone has one

Event = tuple               # (kind, {names for wording.py})


def room(p: Person, court: Court) -> int:
    """How many commanders follow someone."""
    return min(MOST, (2 + len(court.holds(p.id)) // 2 if p.noble else 2) + p.renown // 6)


def muster(court: Court, facts: Facts) -> list[Event]:
    """Commanders for everyone who has none, then more for those whose name draws them."""
    court.officers = {n: p for n, p in court.officers.items() if n in facts.officers and p in court.people}
    free = sorted((n for n, o in facts.officers.items() if n not in court.officers),
                  key=lambda n: (-facts.officers[n].troops, -facts.officers[n].leads, n))
    out = []

    def join(p: Person, n: int) -> None:
        free.remove(n)
        court.officers[n] = p.id
        out.append(("joins", {"who": p.id, "officer": facts.officers[n].name}))
    needy = [p for p in court.people if not court.of(p)]
    if len(free) > max(1, len(needy)) and facts.officers[free[0]].leads:
        free.pop(0)                                 # the strongest that is free is the crown's marshal
    turn = lambda: sorted(court.people.values(), key=lambda p: (len(court.of(p.id)), -p.renown, p.number))      # noqa: E731
    for p in turn():
        if free and not court.of(p.id):
            join(p, free[0])                    # a spy, if there is no one else
        elif free and facts.officers[free[0]].leads and p in waiting(court, facts):
            join(p, free[0])
    free = [n for n in free if facts.officers[n].leads]
    keep = len(facts.officers) // CROWN_KEEPS
    while len(free) > keep:
        p = next((p for p in turn() if len(court.of(p.id)) < room(p, court)), None)
        if p is None:
            break
        join(p, next((n for n in free if court.lands.get(facts.officers[n].at) == p.id), free[0]))
    return out


def waiting(court: Court, facts: Facts) -> list[Person]:
    """Those who have nobody that can lead soldiers."""
    return [p for p in court.people.values() if not any(facts.officers[n].leads for n in court.of(p.id) if n in facts.officers)]


def realm(court: Court, facts: Facts) -> list[Event]:
    """Who holds what now: lost lands go, nobles without a fort fall, free forts make nobles, and free lands find a lord."""
    out = []
    court.lands = {n: p for n, p in court.lands.items() if n in facts.lands and n != facts.capital and p in court.people}
    court.settled = {n: m for n, m in court.settled.items() if n in facts.lands}
    court.won = {n: p for n, p in court.won.items() if n in facts.lands and p in court.people}
    for p in court.people.values():
        forts = [n for n in court.holds(p.id) if facts.lands[n].fort]
        if p.seat and p.seat not in forts:
            if forts:
                p.seat = forts[0]
                out.append(("moves", {"who": p.id, "land": p.seat}))
            else:
                p.seat = 0
                court.lands = {n: q for n, q in court.lands.items() if q != p.id}
                out.append(("falls", {"who": p.id}))
        elif not p.seat and forts:
            p.seat = forts[0]
            out.append(("rises", {"who": p.id, "land": p.seat}))
    for n in sorted(n for n, land in facts.lands.items() if land.fort and n != facts.capital and n not in court.lands):
        worthy = [p for p in court.people.values() if not p.noble and p.renown >= WORTHY]
        if worthy:
            p = max(worthy, key=lambda p: (court.won.get(n) == p.id, p.renown, -p.number))
            p.seat = n
            court.lands[n] = p.id
            out.append(("rises", {"who": p.id, "land": n}))
    nobles = [p for p in court.people.values() if p.noble]
    ways = {p.id: facts.steps(p.seat) for p in nobles}
    for n in sorted(set(facts.lands) - set(court.lands) - {facts.capital}):
        if facts.lands[n].fort:
            continue                                            # a fort is given, not picked up
        near = [(court.won.get(n) != p.id, ways[p.id][n], -p.renown, p.number, p.id) for p in nobles if ways[p.id].get(n, 99) <= AROUND]
        if near:
            court.lands[n] = min(near)[-1]
    return out


def give(court: Court, facts: Facts, who: str, to: str, land: int = 0, officer: int = 0, gold: int = 0) -> Event:
    """A gift to another person, or back to the crown. Raises ValueError with the reason if it cannot be."""
    p = court.people[who]
    if to != CROWN and (to not in court.people or to == who):
        raise ValueError("Give it to someone else at court.")
    if land:
        if court.lands.get(land) != who:
            raise ValueError("That land is not yours to give.")
        if land == p.seat:
            raise ValueError("Your own seat is what makes you a noble. You cannot give it away.")
        if to != CROWN and not court.people[to].noble and not facts.lands[land].fort:
            raise ValueError("Only a noble can hold land. A captain needs a fort first.")
        court.lands[land] = to
        if to == CROWN:
            del court.lands[land]
        elif not court.people[to].noble:
            court.people[to].seat = land
        return "gives land", {"who": who, "to": to, "land": land}
    if officer:
        if court.officers.get(officer) != who:
            raise ValueError("That commander does not follow you.")
        if to == CROWN:
            del court.officers[officer]
        else:
            court.officers[officer] = to
        return "gives officer", {"who": who, "to": to, "officer": facts.officers[officer].name}
    if not 0 < gold <= p.gold:
        raise ValueError(f"You have {p.gold} gold to give.")
    p.gold -= gold
    if to != CROWN:
        court.people[to].gold += gold
    return "gives gold", {"who": who, "to": to, "gold": gold}
