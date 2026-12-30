"""Rings of Water Breathing for mages whose soldiers can live under water while they cannot: most creatures that mages make can."""
from __future__ import annotations

from ...dominions import game_tables, order_codes
from ...dominions.constants import SEA
from ...dominions.order_file import Commander
from ..questions import situation, travel
from . import win_chances
from .month import Month
from .swappable_parts import Part

RING = 327
READY = 3                       # rings that lie ready at the most
CROWD = 20                      # so many soldiers who can dive are worth a ring

RINGS = Part("rings", "whether mages get rings to lead soldiers under water")


@RINGS.version("none")
def none(m: Month) -> None:
    """Only those lead there who were born to it."""


@RINGS.version("divers")
def divers(m: Month) -> None:
    """While somebody else holds sea beside our land: whoever can lead the most soldiers who dive, and stands with them in a laboratory, gets a ring,
    and the least of the mages who can forges the next one."""
    f, v = m.f, m.view
    if not any(v.terrain.get(x, 0) & SEA and win_chances.open_to_us(m, x) for n in v.mine for x in v.links.get(n, ())):
        return
    heads = [c for c in situation.present(v) if c.number not in m.moved and c.unit.province in v.mine and v.reports[c.unit.province].lab
             and c.name != v.gods.get(f.nation)]
    fit = sorted(((many, c.number, c) for c in heads if not travel.breathes(f, c) and (many := followers(m, c)) >= CROWD), reverse=True)
    for _, _, c in fit:
        if RING in f.treasury:
            m.do({"do": "equip", "who": c.number, "item": RING}, quiet=True)
    ring = game_tables.item(RING)
    smiths = sorted((c for c in heads if not f.army(c) and f.levels(c).get("water", 0) >= ring.needs["water"] and not f.why_not(c, order_codes.FORGE)),
                    key=lambda c: (sum(f.levels(c).values()), c.number))
    if smiths and ring.level <= f.research["Construction"] and sum(i == RING for i in f.treasury) < min(READY, len(fit)):
        if m.do({"do": "forge", "who": smiths[0].number, "item": RING}):
            m.moved.add(smiths[0].number)


def followers(m: Month, c: Commander) -> int:
    """How many soldiers who can dive he leads or could lead from here on. None if he also leads others."""
    his = situation.led(m.view, c)
    if not all(travel.dives(u.kind) for u in his):
        return 0
    idle = [game_tables.kind(u.kind).needs_leader_for for u in situation.idle_troops(m.view, c.unit.province, True) if travel.dives(u.kind)]
    return len(his) + max(min(idle.count(sort), situation.leads_summoned(m.view, c, sort)) for sort in ("undead", "magic"))
