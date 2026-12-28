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
    that our own infantry is already fighting. Fliers go in several squads, but in one where the commanders stand in front of their men.
    """
    f, leads = m.f, game_tables.kind(c.unit.kind).leads
    parts = unit_roles.squads(situation.counted(f.army(c)))             # horses and crews stand with their riders
    foes = garrisons.garrison(m.view, land) if land else {}             # whom we expect there
    archers = any(matchups.shoots(k) for k in foes)
    plan = dict(unit_roles.ORDERS)
    any_shape = m.dice.choice(list(order_codes.FORMATIONS))             # drawn for everybody, so that the dice fall the same whoever plays
    shape = any_shape if m.temper.line_shape == "any" else m.temper.line_shape or m.dials.shape
    plan["line"] = plan["line"]._replace(formation=shape)
    if len(parts["shoot"]) < 6:                                     # nobody to wait for
        plan["line"] = plan["line"]._replace(order=m.temper.stance)
    if archers:
        plan["ride"] = plan["ride"]._replace(target="archers")
    groups = {str(u.kind): squad for squad, units in enumerate(parts.values()) for u in units}
    plans = []
    for squad, (part, units) in enumerate(parts.items()):
        if units:
            o = plan[part]
            plans.append({"do": "battle plan", "who": c.number, "squad": squad, "order": o.order, "target": o.target,
                          "formation": o.formation if leads >= 80 and len(units) >= 12 else "box", "x": o.x, "y": o.y})
    if parts["fly"] and not unit_roles.LED_FROM_THE_FRONT & foes.keys():
        groups, plans = _fliers_shared_out(groups, plans, parts["fly"], unit_roles.easy(leads))
    return [{"do": "arrange", "who": c.number, "groups": groups}, *plans, {"do": "battle place", "who": c.number, "x": -10}]


def _fliers_shared_out(groups: dict, plans: list[dict], men: list, easy: int) -> tuple[dict, list[dict]]:
    """Fliers sent at the commanders in up to three squads from the same place. A squad falls upon one commander and then goes for whoever is closest,
    so several squads find several commanders. They take only places that the others leave and that the leader can lead without the men losing
    heart, *easy* in all: the third squad goes first, then the second, and nobody else gives up theirs.
    """
    at, taken = list(unit_roles.ORDERS).index("fly"), {p["squad"] for p in plans}
    n = unit_roles.shares(len(men), easy - len(taken) + 1)
    if n == 1:
        return groups, plans
    several = [at, *(s for s in range(5) if s not in taken)][:n]
    one = next(p for p in plans if p["squad"] == at)
    return groups | {str(u.kind): several for u in men}, [*(p for p in plans if p is not one), *(one | {"squad": s, "y": one["y"] + i} for i, s in enumerate(several))]
