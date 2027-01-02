"""Small armies whose soldiers go over to a stronger captain who goes the same way. That frees a captain: he begins the next fort, or leads the soldiers
for whom one would have been hired. The plan of the month is made before, so no army goes elsewhere or is weaker for it."""
from __future__ import annotations

from collections import Counter

from ...dominions import game_tables
from ...dominions.order_file import Commander
from ..questions import commander_skills, situation, travel
from . import building
from .month import Month

REMNANT = 320                   # gold of soldiers: whoever leads less may give them away


def worth_of(m: Month, c: Commander) -> int:
    """The gold in his soldiers."""
    return sum(game_tables.gold(u.kind) for u in m.f.army(c) if not u.rider)


def may_lead(m: Month, c: Commander) -> bool:
    """A captain with no other work: not the god, the prophet or the builder."""
    kind = game_tables.kind(c.unit.kind)
    return (kind.leads >= commander_skills.CAPTAIN and not kind.mage and c.name != m.view.gods.get(m.f.nation)
            and c.number not in {*building.known_masons(m.memory), m.memory.get("prophet")})


def may_merge(m: Month, c: Commander) -> bool:
    """Such a captain with soldiers whom anybody can lead."""
    if not may_lead(m, c):
        return False
    men = [game_tables.kind(u.kind) for u in m.f.army(c)]
    return bool(men) and c.number not in m.moved | m.on_site | set(m.apart) and all(k.map_move and not k.needs_leader_for for k in men)


def pace(m: Month, c: Commander) -> tuple[bool, int]:
    """Whether all of them fly, and how far the slowest gets."""
    kinds = {c.unit.kind} | {u.kind for u in situation.led(m.view, c)}
    return all(map(travel.flies, kinds)), min(game_tables.kind(k).map_move for k in kinds)


def pairs(m: Month, team: list[Commander]) -> list[tuple[int, int]]:
    """Who of this team in one land could take over whose soldiers, as (strong, weak): the strongest takes all of a small army or none, the smallest
    first, and nobody who would slow him down."""
    heads = sorted((c for c in team if may_merge(m, c)), key=lambda c: (worth_of(m, c), c.number))
    if len(heads) < 2:
        return []
    strong, out = heads.pop(), []
    (flies, far), left = pace(m, strong), situation.leads(m.view, strong) - len(situation.led(m.view, strong))
    for c in heads:
        many, (also, as_far) = len(situation.led(m.view, c)), pace(m, c)
        if worth_of(m, c) < REMNANT and many <= left and also == flies and as_far >= far:
            left -= many
            out.append((strong.number, c.number))
    return out


def join(m: Month, team: list[Commander]) -> list[Commander]:
    """The soldiers of those who go the same way change hands. Returns who still goes: whoever is free stays, and may become the builder."""
    who, some = {c.number: c for c in team}, pairs(m, team)
    for strong, weak in some:
        men = Counter(u.kind for u in situation.led(m.view, who[weak]))
        m.do({"do": "dismiss", "who": weak}, {"do": "gather", "who": strong, "troops": {str(k): n for k, n in men.items()}}, quiet=True)
    free = {weak for _, weak in some}
    if free:
        m.freed |= free
        building.nearer_builder(m, free)
    return [c for c in team if c.number not in free]
