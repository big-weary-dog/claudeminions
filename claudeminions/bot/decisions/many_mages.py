"""After the first year the gold goes to mages. A fort has places for commanders each month, one in a palisade, two in a fortress, and nearly every mage
takes two, the great ones four. So all places are filled, and more are built as long as the income can fill them too."""
from __future__ import annotations

from copy import copy
from dataclasses import replace

from ...dominions import fort_types, game_tables, order_codes
from ..questions import buildings, land_production, mage_value, recruitable_units
from .march_range import Range
from .month import Month

YEAR = 12                       # months: the first year is for land
FAR = 99                        # months: there is no way

def MAGES(m: Month) -> bool:
    """Whether the gold goes to mages and what they need: from the second year on, or as soon as no free land is left beside us to spend it on."""
    v = m.view
    return m.f.turn > YEAR or not any(n not in v.mine and v.holders.get(n) in (0, None) for p in v.mine for n in v.near(p))


def trained(view, n: int) -> dict[int, int]:
    """The mages on offer in a fort: {type: gold}."""
    return {k: gold for k, gold in recruitable_units.hiring(view, n)["commanders"].items() if game_tables.kind(k).mage}


def news(view, kind: game_tables.Kind, best: dict[str, int]) -> int:
    """The levels by which this mage goes beyond the *best* of ours, over all paths: each opens spells that nobody of ours can cast."""
    return sum(max(0, n - best.get(p, 0)) for p, n in mage_value.likely(kind).items() if p != "holy")


def strangers(m: Month) -> int | None:
    """Land whose own mages would bring the most new magic, if a laboratory stood there, or None."""
    v, best = m.view, mage_value.reach(m.view)
    gain = {}
    for n in v.mine:
        now = v.reports[n]
        if not now.lab and not now.fort and not now.building and now.fort_holder == m.f.nation:
            then = copy(v)
            then.reports = {**v.reports, n: replace(now, lab=True)}
            gain[n] = max((news(v, game_tables.kind(k), best) for k in trained(then, n)), default=0)
    return max((n for n in gain if gain[n]), key=lambda n: (gain[n], -n), default=None)


def next_mages(view) -> int:
    """The gold for a mage, the dearest, from each fort where one can be begun this month."""
    return sum(max(trained(view, n).values(), default=0) for n in buildings.forts(view)
               if view.reports[n].fort and view.reports[n].lab and land_production.free_places(view, n) > 0)


def filled(view) -> dict[int, float]:
    """The gold that a month's place for commanders takes in each fort that trains mages, if the dearest for his places comes."""
    return {n: max(price / game_tables.kind(k).place for k, price in can.items()) for n in buildings.forts(view)
            if view.reports[n].fort and view.reports[n].lab and (can := trained(view, n))}


def month_of_mages(view) -> int:
    """What it takes to fill all places of our forts with mages, in an average month."""
    return round(sum(price * land_production.places(view, n) for n, price in filled(view).items()))


def places_to_come(m: Month) -> int:
    """How many more places for commanders could be filled with mages from what our lands bring after upkeep. A new fort has one, a fortress one more."""
    v, prices = m.view, filled(m.view)
    if not prices:
        return 1
    each = sum(prices.values()) / len(prices)
    coming = sum(fort_types.kind(v.reports[n].building).places - (land_production.places(v, n) if v.reports[n].fort else 0) for n in buildings.forts(v) if v.reports[n].building)
    return max(0, int((land_production.income(v) - land_production.upkeep(v) - month_of_mages(v)) // each) - coming)


def saves(m: Month) -> bool:
    """Whether what is left of the gold is kept for the next fort or temple, instead of going to local guards far from any rival."""
    return MAGES(m) and (bool(m.temples) or places_to_come(m) > 0)


def temple_sites(view) -> list[int]:
    """Forts, finished or going up, that would train more kinds of mage with a temple, as soon as they have a laboratory: those that would train none
    first, then those that stand, then the most new kinds."""
    out = []
    for n in buildings.forts(view):
        now = view.reports[n]
        if not now.temple:
            fort = now.fort or now.building
            bare, then = copy(view), copy(view)
            bare.reports = {**view.reports, n: replace(now, fort=fort, lab=True)}
            then.reports = {**view.reports, n: replace(now, fort=fort, lab=True, temple=True)}
            old, new = trained(bare, n), trained(then, n)
            if len(new) > len(old):
                out.append((bool(old), not now.fort, len(old) - len(new), n))
    return [n for *_, n in sorted(out)]


def temple_builders(m: Month) -> list:
    """Priests without soldiers, mages or not: anybody with a holy level can build a temple."""
    f, v = m.f, m.view
    return [c for c in f.commanders if f.levels(c).get("holy") and not f.army(c) and c.unit.province in v.mine
            and c.name != v.gods.get(f.nation) and c.number != m.memory.get("prophet")]


def temples(m: Month) -> None:
    """Priests without soldiers go and build them, each the nearest that nobody else goes to, for a fort that is going up so that
    both are ready together. `hire_mages` hires a priest if there is none."""
    f, v, go = m.f, m.view, Range(m)
    m.temples = temple_sites(v)
    can = [c for c in temple_builders(m) if c.number not in m.moved]
    for n in m.temples:
        near = min(can, key=lambda c: (go.paths(n, [c]).get(c.unit.province, (FAR,))[0], game_tables.gold(c.unit.kind, True), c.number), default=None)
        way = go.paths(n, [near]).get(near.unit.province) if near else None
        if not way or not v.reports[n].fort and buildings.months_left(v, n) - 1 > way[0]:
            continue
        can.remove(near)
        if way[0]:
            m.all([near], "move", to=way[1])
        elif f.gold >= f.bill(n, order_codes.TEMPLE):
            m.all([near], "build temple")
