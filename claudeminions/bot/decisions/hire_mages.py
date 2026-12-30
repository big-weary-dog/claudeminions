"""Which priest and which mage a fort or laboratory should get."""
from __future__ import annotations

from ...dominions import game_tables
from ..questions import buildings, commander_skills, land_production, mage_value, recruitable_units
from .month import Month

SMITHS_UNTIL = 9                # until this month a mage who adds resources comes first: they come every month, so the early ones pay in the first year
SMITH_ADDS = 8                  # resources a month from which that holds


def mage(view, province: int, purse: int, wanted: dict[str, int] | None = None) -> tuple[int, int] | None:
    """The best mage to hire here. A commander's place is scarce, so with a full purse the strong ones are worth their price."""
    can = [(game_tables.kind(k), price) for k, price in recruitable_units.hiring(view, province)["commanders"].items() if price <= purse]
    dear = 0.045 if purse < 500 else 0.025 if purse < 1000 else 0.012

    def value(x):
        k, price = x
        paths = sum(1.5 for p, n in (wanted or {}).items() if k.levels.get(p, 0) >= n)
        return (mage_value.research(k) + paths) / (1.6 if k.slow else 1) - dear * price
    adds = {k.number: land_production.smith(view, province, k) for k, _ in can if k.mage} if view.reports[province].fort else {}
    if view.orders.turn <= SMITHS_UNTIL and max(adds.values(), default=0) >= SMITH_ADDS:
        return max(((k.number, price) for k, price in can if k.mage), key=lambda x: (adds[x[0]], -x[1]))
    best = max((x for x in can if x[0].mage), key=value, default=None)
    return (best[0].number, best[1]) if best else None


def sought(m: Month) -> dict[str, int]:
    """The paths that the spell we study for asks of its caster. None for a ritual that one of ours can cast already: gems limit it, not casters."""
    goal = (m.memory.get("goal") or [""])[0]
    spell = next((s for s in game_tables.spells() if s.name == goal), None)
    if not spell or spell.ritual and any(all(m.f.levels(c).get(p, 0) >= k for p, k in spell.needs.items()) for c in m.f.commanders):
        return {}
    return spell.needs


def specialists(m: Month, n: int, can: dict[int, int]) -> list[tuple[int, int] | None]:
    """The priest and the mage we would like to have from here, whoever is needed more first."""
    f, v, t, wants = m.f, m.view, m.temper, []
    forts = len(buildings.forts(v))
    if v.reports[n].fort and commander_skills.ours(v, lambda k: k.priest and not k.mage) < t.priests * min(1.0, 0.3 + f.turn / 12) and m.chance(0.4):
        wants.append(commander_skills.cheapest(can, lambda k: k.priest and not k.mage))
    if f.turn >= m.dials.mage_month and commander_skills.ours(v, lambda k: k.mage) < 3 + t.mages * f.turn / 6 + 2 * forts:
        wants.append(mage(v, n, f.gold, sought(m)))
    return wants
