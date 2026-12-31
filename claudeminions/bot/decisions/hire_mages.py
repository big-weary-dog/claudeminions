"""Which priest and which mage a fort or laboratory should get."""
from __future__ import annotations

from collections import Counter

from ...dominions import game_tables
from ..questions import buildings, commander_skills, land_production, mage_value, recruitable_units, situation
from . import many_mages
from .many_mages import MAGES, news
from .month import Month

SMITHS_UNTIL = 9                # until this month a mage who adds resources comes first: they come every month, so the early ones pay in the first year
SMITH_ADDS = 8                  # resources a month from which that holds

USUAL_PLACES = 2                # of a fort's month for commanders that nearly every mage takes
NEW_LEVEL = 5                   # research a month that a level nobody of ours has is worth


def magic_of_ours(m: Month) -> dict[str, int]:
    """The highest level of our mages in each path, with those who wait to be trained."""
    best: Counter = Counter()
    for levels in [*(m.f.levels(c) for c in situation.present(m.view)),
                   *(mage_value.likely(game_tables.kind(k)) for n in m.view.mine for k, _ in m.f.provinces[n].commanders if game_tables.kind(k).mage)]:
        for p, n in levels.items():
            best[p] = max(best[p], n)
    return dict(best)


def mage(view, province: int, purse: int, wanted: dict[str, int] | None = None, best: dict[str, int] | None = None) -> tuple[int, int] | None:
    """The best mage to hire here. A commander's place is scarce, so with a full purse the strong ones are worth their price, and whoever takes two
    months of it has to be worth two others.
    With the *best* levels of our mages, whoever goes beyond them is worth more: he opens spells that nobody of ours can cast. Then the gold goes to mages,
    and `building.more_forts` has left enough for the dearest from every fort."""
    can = [(game_tables.kind(k), price) for k, price in recruitable_units.hiring(view, province)["commanders"].items() if price <= purse]
    dear = 0.012 if purse >= 1000 or best is not None else 0.025 if purse >= 500 else 0.045

    def value(x):
        k, price = x
        paths = sum(1.5 for p, n in (wanted or {}).items() if k.levels.get(p, 0) >= n)
        paths += 0 if best is None else NEW_LEVEL * news(view, k, best)
        return (mage_value.research(k) + paths) * USUAL_PLACES / k.place - dear * price
    adds = {k.number: land_production.smith(view, province, k) for k, _ in can if k.mage} if view.reports[province].fort else {}
    if view.orders.turn <= SMITHS_UNTIL and max(adds.values(), default=0) >= SMITH_ADDS:
        return max(((k.number, price) for k, price in can if k.mage), key=lambda x: (adds[x[0]], -x[1]))
    who = max((x for x in can if x[0].mage), key=value, default=None)
    return (who[0].number, who[1]) if who else None


def specialists(m: Month, n: int, can: dict[int, int]) -> list[tuple[int, int] | None]:
    """The priests and the mage we would like to have from here, whoever is needed most first."""
    f, v, t, builds, preaches, studies = m.f, m.view, m.temper, [], [], []
    all_out = MAGES(m)
    if m.temples and not many_mages.temple_builders(m) and not any(game_tables.kind(k).priest for p in v.mine for k, _ in f.provinces[p].commanders):
        builds.append(commander_skills.cheapest(can, lambda k: k.priest))
    if v.reports[n].fort and commander_skills.ours(v, lambda k: k.priest and not k.mage) < t.priests * min(1.0, 0.3 + f.turn / 12) and m.chance(0.4):
        preaches.append(commander_skills.cheapest(can, lambda k: k.priest and not k.mage))
    if f.turn >= m.dials.mage_month and (all_out or commander_skills.ours(v, lambda k: k.mage) < 3 + t.mages * f.turn / 6 + 2 * len(buildings.forts(v))):
        goal = m.memory.get("goal") or [""]
        needs = next((s.needs for s in game_tables.spells() if s.name == goal[0]), {})
        studies.append(mage(v, n, f.gold, needs, magic_of_ours(m) if all_out else None))
    return builds + (studies + preaches if all_out else preaches + studies)
