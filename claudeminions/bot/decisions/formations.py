"""How an army stands and fights."""
from __future__ import annotations

from ...battles import matchups, unit_roles
from ...dominions import game_tables, order_codes
from ...dominions.order_file import Commander
from ..questions import garrisons, situation
from .month import Month
from .swappable_parts import Part

FORMATION = Part("formation", "the squads, places and orders of a commander's soldiers, as actions", scores="Orders")


@FORMATION.version("sorted")
def array(m: Month, c: Commander, land: int = 0) -> list[dict]:
    """Give every sort of soldier its own squad, place and orders, as `lineup` has them. Lines take a commander who can lead 80.

    *land* is where they are going. Riders charge the archers there, or whoever stands at the back: a lance is wasted on a line
    that our own infantry is already fighting.
    """
    f, leads = m.f, game_tables.kind(c.unit.kind).leads
    parts = unit_roles.squads(situation.counted(f.army(c)))             # horses and crews stand with their riders
    archers = any(matchups.shoots(k) for k in garrisons.garrison(m.view, land)) if land else False
    plan = dict(unit_roles.ORDERS)
    any_shape = m.dice.choice(list(order_codes.FORMATIONS))             # drawn for everybody, so that the dice fall the same whoever plays
    shape = any_shape if m.temper.line_shape == "any" else m.temper.line_shape or m.dials.shape
    plan["line"] = plan["line"]._replace(formation=shape)
    if len(parts["shoot"]) < 6:                                     # nobody to wait for
        plan["line"] = plan["line"]._replace(order=m.temper.stance)
    if archers:
        plan["ride"] = plan["ride"]._replace(target="archers")
    groups = {str(u.kind): squad for squad, units in enumerate(parts.values()) for u in units}
    out = [{"do": "arrange", "who": c.number, "groups": groups}]
    for squad, (part, units) in enumerate(parts.items()):
        if units:
            o = plan[part]
            out.append({"do": "battle plan", "who": c.number, "squad": squad, "order": o.order, "target": o.target,
                        "formation": o.formation if leads >= 80 and len(units) >= 12 else "box", "x": o.x, "y": o.y})
    return [*out, {"do": "battle place", "who": c.number, "x": -10}]


@FORMATION.version("shared")
def shared(m: Month, c: Commander, land: int = 0) -> list[dict]:
    """The same, but fliers sent at the commanders go in up to three squads from the same place. One squad mostly falls upon one commander, three
    find several. They take only places that the others leave and that the leader can lead without the men losing heart: the third squad goes
    first, then the second, and nobody else gives up theirs.
    """
    groups, *plans, place = array(m, c, land)
    at = list(unit_roles.ORDERS).index("fly")
    plan = next((p for p in plans if p["squad"] == at and p["target"] == "commanders"), None)
    if not plan:
        return [groups, *plans, place]
    men, taken = unit_roles.squads(situation.counted(m.f.army(c)))["fly"], {p["squad"] for p in plans}
    n = unit_roles.shares(len(men), unit_roles.easy(game_tables.kind(c.unit.kind).leads) - len(taken) + 1)
    if n == 1:
        return [groups, *plans, place]
    several = [at, *(s for s in range(5) if s not in taken)][:n]
    kinds = groups["groups"] | {str(u.kind): several for u in men}
    return [groups | {"groups": kinds}, *(p for p in plans if p is not plan),
            *(plan | {"squad": s, "y": plan["y"] + i} for i, s in enumerate(several)), place]
