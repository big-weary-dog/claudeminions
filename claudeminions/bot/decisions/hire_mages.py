"""Which priest and which mage a fort or laboratory should get."""
from __future__ import annotations

from ...dominions import game_tables
from ..questions import buildings, commander_skills, land_production, mage_value, recruitable_units
from .budget import SURE
from .month import Month


def mage(view, province: int, purse: int, wanted: dict[str, int] | None = None, idle: bool = False, most: int = 99) -> tuple[int, int] | None:
    """The best mage to hire here. A commander's place is scarce, so with a full purse the strong ones are worth their price, and if the
    gold would lie *idle* the price only decides between equals. He takes no more than so many places at *most*."""
    can = [(kind, price) for k, price in recruitable_units.hiring(view, province)["commanders"].items() if price <= purse and (kind := game_tables.kind(k)).place <= most]
    dear = 1e-6 if idle else 0.045 if purse < 500 else 0.025 if purse < 1000 else 0.012

    def value(x):
        k, price = x
        paths = sum(1.5 for p, n in (wanted or {}).items() if k.levels.get(p, 0) >= n)
        return (mage_value.research(k) + paths) / (1.6 if k.slow else 1) - dear * price
    best = max((x for x in can if x[0].mage), key=value, default=None)
    return (best[0].number, best[1]) if best else None


def specialists(m: Month, n: int, can: dict[int, int]) -> list[tuple[int, int] | None]:
    """The priest and the mage we would like to have from here, whoever is needed more first."""
    f, v, t, wants = m.f, m.view, m.temper, []
    forts = len(buildings.forts(v))
    if v.reports[n].fort and commander_skills.ours(v, lambda k: k.priest and not k.mage) < t.priests * min(1.0, 0.3 + f.turn / 12) and m.chance(0.4):
        wants.append(commander_skills.cheapest(can, lambda k: k.priest and not k.mage))
    if f.turn >= m.dials.mage_month and commander_skills.ours(v, lambda k: k.mage) < 3 + t.mages * f.turn / 6 + 2 * forts:
        wants.append(mage(v, n, f.gold, needed(m)))
    return wants


def needed(m: Month) -> dict[str, int]:
    """The paths of the spell we study for."""
    goal = m.memory.get("goal") or [""]
    return next((s.needs for s in game_tables.spells() if s.name == goal[0]), {})


def better(m: Month, spent: int) -> None:
    """Gold is left that nobody has a use for: exchange mages ordered this month for the best who take no more places. *spent* is what this month
    took besides buildings. As much is kept for the next month as its income may not bring, and no soldier goes without his weapons for it."""
    f, v = m.f, m.view
    idle = f.gold - m.saving - max(0, spent - int(SURE * land_production.income(v)))
    if not m.unspent:                               # soldiers could have used more
        return
    for n, k in [(a["at"], int(k)) for a in m.given if a["do"] == "hire" for k in a.get("commanders", {}) if game_tables.kind(int(k)).mage]:
        price = game_tables.gold(k, True)
        best = mage(v, n, price + idle, needed(m), idle=True, most=game_tables.kind(k).place)
        if not best or best[0] == k or best[1] <= price:
            continue
        ready = lambda: len(land_production.equipped(v, n, land_production.means(v, n))[0])            # noqa: E731
        order = lambda do, who: m.do({"do": do, "at": n, "commanders": {str(who): 1}})                 # noqa: E731
        before = ready()
        if not order("unhire", k):
            continue
        if order("hire", best[0]):
            if ready() >= before:
                idle -= best[1] - price
                continue
            order("unhire", best[0])
        order("hire", k)
