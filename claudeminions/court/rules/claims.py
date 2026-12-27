"""Claims to another's land: made with a plea, answered, spoken for, and settled by the court or by arms."""
from __future__ import annotations

from collections.abc import Callable

from ..facts import Facts
from ..state import CROWN, Claim, Court

CROWN_VOICE = 2             # how much the crown's own word counts for the land it holds
PEACE = 6                   # months that a land is left alone once a claim to it is settled
STAKE = 2                   # renown that goes from the loser to the winner of a trial by arms

Duel = Callable[[list[int], list[int]], str]        # both sides' commanders -> "by", "against" or "" when nobody won


def weight(court: Court, who: str) -> int:
    return 1 + court.people[who].renown // 5


def make(court: Court, facts: Facts, who: str, land: int, way: str, plea: str) -> Claim:
    """Raises ValueError with the reason if there is no ground for it."""
    p, holder = court.people[who], court.lands.get(land, CROWN)
    if land not in facts.lands:
        raise ValueError("Only land of our own nation can be claimed.")
    if land == facts.capital:
        raise ValueError("The capital is the crown's, and nobody else's.")
    if way not in ("court", "arms"):
        raise ValueError("A claim is settled by the court or by arms.")
    if holder == who:
        raise ValueError("That land is yours already.")
    if not plea.strip():
        raise ValueError("Say why it should be yours.")
    if (rest := court.settled.get(land, -PEACE) + PEACE - facts.month) > 0:
        raise ValueError(f"That was settled not long ago. It rests for {rest} more month{'s' * (rest > 1)}.")
    if any(c.by == who for c in court.claims):
        raise ValueError("One claim at a time.")
    if any(c.land == land for c in court.claims):
        raise ValueError("Someone else's claim to it has to be settled first.")
    if not p.noble and not facts.lands[land].fort:
        raise ValueError("A captain can only claim a fort, for only a fort makes a noble.")
    mine = court.holds(who)
    if court.won.get(land) != who and p.noble and not any(land in facts.lands[n].near for n in mine):
        raise ValueError("You have no ground for it: it does not border your land, and your people did not take it.")
    if way == "arms":
        if holder == CROWN:
            raise ValueError("Nobody draws a sword on the crown. Ask the court.")
        for one, says in ((who, "You have"), (holder, f"{court.people[holder].name} has")):
            if not any(facts.officers[n].troops for n in court.of(one)):
                raise ValueError(f"{says} no soldiers to fight with.")
    claim = Claim(court.next(), land, who, holder, way, plea.strip(), facts.month)
    court.claims.append(claim)
    return claim


def find(court: Court, number: int) -> Claim:
    if claim := next((c for c in court.claims if c.id == number), None):
        return claim
    raise ValueError("That claim is settled.")


def answer(court: Court, who: str, number: int, how: str, words: str) -> Claim:
    claim = find(court, number)
    if claim.against != who:
        raise ValueError("It is not your land.")
    if how not in ("yield", "stand"):
        raise ValueError("Yield, or stand.")
    claim.answer, claim.reply = how, words.strip()
    return claim


def speak(court: Court, who: str, number: int, side: str, words: str) -> Claim:
    claim = find(court, number)
    if who in (claim.by, claim.against):
        raise ValueError("You are a side in this already.")
    if side not in ("by", "against"):
        raise ValueError("Speak for one of the two.")
    claim.voices[who] = [side, words.strip()]
    return claim


def count(court: Court, claim: Claim) -> dict[str, int]:
    out = {"by": weight(court, claim.by), "against": weight(court, claim.against) if claim.against else CROWN_VOICE}
    for who, (side, _) in claim.voices.items():
        out[side] += weight(court, who)
    return out


def settle(court: Court, facts: Facts, duel: Duel) -> list[tuple]:
    """Every claim of the month. As much as a tie leaves the land where it is."""
    out, claims, court.claims = [], court.claims, []
    for c in claims:
        holder = court.lands.get(c.land, CROWN)
        if c.by not in court.people or c.land not in facts.lands or holder != c.against:
            out.append(("claim lapses", {"who": c.by, "land": c.land}))
            continue
        votes = count(court, c)
        if c.answer == "yield":
            winner, kind = "by", "yields"
        elif c.way == "arms":
            sides = [[n for n in court.of(p) if n in facts.officers and facts.officers[n].troops] for p in (c.by, c.against)]
            winner = duel(*sides) if all(sides) else "by" if sides[0] else "against"
            kind = "wins by arms" if winner == "by" else "loses by arms" if winner else "no winner"
            if winner:
                won, lost = (c.by, c.against) if winner == "by" else (c.against, c.by)
                stake = min(STAKE, court.people[lost].renown)
                court.people[lost].renown -= stake
                court.people[won].renown += STAKE
        else:
            winner = "by" if votes["by"] > votes["against"] else "against"
            kind = "wins at court" if winner == "by" else "loses at court"
        if winner:
            court.settled[c.land] = facts.month
        if winner == "by":
            court.lands[c.land] = c.by
        out.append((kind, {"who": c.by, "to": c.against, "land": c.land, "votes": f"{votes['by']} to {votes['against']}"}))
    return out
