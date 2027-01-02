"""What a mage does when somebody attacks the land where he is without an army.

The last word of the month, for it depends on where everybody goes. The order to retreat stays with a commander until he gets another, so whoever
has it and is among soldiers again, in a fort or on the attack gets it taken away here.
"""
from __future__ import annotations

from collections import Counter

from ...dominions import game_tables, order_codes
from ..questions import fighting_god, situation
from .month import Month
from .swappable_parts import Part

LONE_MAGES = Part("lone_mages", "what mages do who are attacked without an army around them", usual="run away")


@LONE_MAGES.version("fight")
def fight(m: Month) -> None:
    """They stay and cast what they like."""


@LONE_MAGES.version("run away")
def run_away(m: Month) -> None:
    """They leave the field, unless the soldiers beside them, with the province defence, cost more than they do themselves. Nobody runs in a fort
    of ours or in a land that we attack."""
    f, v, god = m.f, m.view, fighting_god.awake(m.view)
    beside = guards(m)
    for c in f.commanders:
        kind, land = game_tables.kind(c.unit.kind), next_land(c)
        if c is god or not kind.mage:
            continue
        fort = land in v.mine and v.reports[land].fort and v.reports[land].fort_holder == f.nation
        alone = land in v.mine and not fort and not f.army(c) and beside[land] < game_tables.gold(c.unit.kind, True)
        if alone:
            m.do({"do": "battle script", "who": c.number, "steps": []}, {"do": "battle place", "who": c.number, "order": "retreat", "x": -order_codes.SQUAD_X}, quiet=True)
        elif f.battle_plan(c)["stand"]["order"] == "retreat":
            m.do({"do": "battle place", "who": c.number, "order": "cast spells", "x": -12}, quiet=True)


def next_land(c) -> int:
    return c.target if c.order == order_codes.MOVE else c.unit.province


def guards(m: Month) -> Counter:
    """The gold in soldiers and province defence that will stand in each land once all have marched."""
    f, v, out = m.f, m.view, Counter()
    for c in f.commanders:
        out[next_land(c)] += sum(game_tables.gold(u.kind) for u in situation.led(v, c))
    for n in v.mine:
        defence = v.reports[n].defence or 0
        out[n] += sum(game_tables.gold(u.kind) for u in situation.idle_troops(v, n)) + defence * (defence + 1) // 2
    return out
