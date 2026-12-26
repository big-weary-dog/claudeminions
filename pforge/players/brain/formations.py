"""How an army stands and fights."""
from __future__ import annotations

from .. import codes, gamedata, lineup, matchup
from ..orders import Commander
from ..ask import garrisons
from .month import Month
from .parts import Part

FORMATION = Part("formation", "the squads, places and orders of a commander's soldiers, as actions", scores="Orders")


@FORMATION.version("sorted")
def array(m: Month, c: Commander, land: int = 0) -> list[dict]:
    """Give every sort of soldier its own squad, place and orders, as `lineup` has them. Lines take a commander who can lead 80.

    *land* is where they are going. Riders charge the archers there, or whoever stands at the back: a lance is wasted on a line
    that our own infantry is already fighting.
    """
    f, leads = m.f, gamedata.kind(c.unit.kind).leads
    parts = lineup.squads(f.army(c))
    archers = any(matchup.shoots(k) for k in garrisons.garrison(m.view, land)) if land else False
    plan = dict(lineup.ORDERS)
    any_shape = m.dice.choice(list(codes.FORMATIONS))             # drawn for everybody, so that the dice fall the same whoever plays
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
