"""Who may give which order. An order about a commander is their leader's, one about a land its noble's, and the rest is the crown's."""
from __future__ import annotations

from ..facts import Facts
from ..state import Court

GEMS = {"cast", "forge", "empower", "give gems"}                    # of the treasury: for nobles only
NEVER = {"demolish lab", "demolish temple", "demolish fort", "become prophet"}


def why_not(court: Court, facts: Facts, who: str, action: dict) -> str:
    """The reason that somebody may not order this, or nothing."""
    do = action.get("do")
    if do in NEVER:
        return "Only the crown decides that."
    if "who" in action:
        if type(action["who"]) is not int or court.officers.get(action["who"]) != who:
            return "That commander does not follow you."
        if do in GEMS and not court.people[who].noble:
            return "The crown opens its treasury of gems to nobles only."
        return ""
    if "at" in action and do in ("hire", "unhire", "raise defence"):
        at = action["at"]
        if type(at) is not int:
            return "That is no land."
        if court.lands.get(at) == who:
            return ""
        if do == "hire" and "commanders" not in action and at not in court.lands and any(facts.officers[n].at == at for n in court.of(who) if n in facts.officers):
            return ""                                                   # a captain fills their ranks where they stand
        return "That is not your land."
    return "Only the crown decides that."
