"""How an army stands and fights."""
from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping

from ...battles import matchups, unit_roles
from ...dominions import game_tables, order_codes
from ...dominions.order_file import Commander
from ..questions import garrisons, situation
from .month import Month
from .swappable_parts import Part

JAVELINS = {"least": 5, "archers": 6, "y": -12}        # so many who throw are worth a squad; with so many archers the line had better wait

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


def worth_throwing(men: Mapping[int, float], leads: int, foes: Iterable[int]) -> bool:
    """Whether `throwing` gives other orders than usual to the soldiers of one leader, who leads so many, against independents of those types.
    The staged fights were against barbarians and tribes, with a line of javelin men and others, and hardly an archer, for whom the line would
    have to wait. The squad more must not cost the men heart."""
    parts = unit_roles.parts(men)
    line = parts["line"]
    throw = sum(n for k, n in line.items() if matchups.throws(k))
    return JAVELINS["least"] <= throw < sum(line.values()) and sum(parts["shoot"].values()) < JAVELINS["archers"] \
        and sum(map(bool, parts.values())) < unit_roles.easy(leads) \
        and any("Barbarian" in name or " Tribe " in name for name in (game_tables.kind(k).name for k in foes))


@FORMATION.version("throwing")
def throwing(m: Month, c: Commander, land: int = 0) -> list[dict]:
    """The same, but against barbarians and tribes the line attacks at once, and its javelin men stand beside it in a squad of their own and
    throw. Told to hold and attack they hardly ever do. Attacking at once wins the fights, throwing saves men (docs/bot/findings.md).
    """
    usual = array(m, c, land)
    groups, *plans, place = usual
    parts = unit_roles.squads(situation.counted(m.f.army(c)))
    at = list(unit_roles.ORDERS).index("line")
    if (m.view.holders.get(land) or 0) > 4 or \
            not worth_throwing(Counter(u.kind for units in parts.values() for u in units), game_tables.kind(c.unit.kind).leads,
                               garrisons.garrison(m.view, land)):
        return usual
    men = [u for u in parts["line"] if matchups.throws(u.kind)]
    free = next(s for s in range(5) if s not in {p["squad"] for p in plans})
    wide = game_tables.kind(c.unit.kind).leads >= 80
    line = next(p for p in plans if p["squad"] == at)

    def shape(many: int) -> str:
        return line["formation"] if wide and many >= 12 else "box"
    return [groups | {"groups": groups["groups"] | {str(u.kind): free for u in men}}, *(p for p in plans if p is not line),
            line | {"order": "attack", "formation": shape(len(parts["line"]) - len(men))},
            line | {"squad": free, "order": "fire", "formation": shape(len(men)), "y": JAVELINS["y"]}, place]
