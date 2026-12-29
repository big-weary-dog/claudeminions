"""Which soldiers have no leader, and who could lead them?"""
from __future__ import annotations

from collections.abc import Iterable

from ...dominions import game_tables, order_codes
from ...dominions.order_file import Commander
from . import commander_skills, recruitable_units, situation


def room(c: Commander) -> int:
    return min(game_tables.kind(c.unit.kind).leads, commander_skills.FULL_SQUAD)


def worth(view, n: int, led: int = 0) -> int:
    """The soldiers without a leader in a land, counted as Warriors of 10 gold: two Mammoths are no smaller an army than 24 of those. *led* of
    them, by heads, will have a leader and count no more."""
    golds = [game_tables.gold(u.kind) for u in situation.idle_troops(view, n) if not u.rider]
    return int(sum(golds) * max(0, len(golds) - led) / max(1, len(golds))) // 10


def crowds(view, few: int) -> dict[int, int]:
    """Soldiers without a leader, where they are `worth` at least *few*: {land: how much}."""
    return {n: many for n in sorted(view.mine) if (many := worth(view, n)) >= few}


def free(view, moved: set[int], mason: int = 0) -> list[Commander]:
    """Captains on our land with neither soldiers nor orders. One of them stays at home for the recruits."""
    f = view.orders
    out = [c for c in f.commanders if c.number not in moved and c.number != mason and c.order == order_codes.DEFEND and not f.army(c)
           and c.unit.province in view.mine and not game_tables.kind(c.unit.kind).mage and game_tables.kind(c.unit.kind).leads >= commander_skills.CAPTAIN
           and c.name != view.gods.get(f.nation)]
    stays = next((c for c in out if c.unit.province == view.home), None)
    return [c for c in out if c is not stays]


def only_mages(view, n: int, can: Iterable[int]) -> bool:
    """New forts are there to train mages: while we hold the capital, no captain is hired in a fort elsewhere if a mage is
    among those it *can* hire."""
    return bool(view.reports[n].fort and n != view.home and view.home in view.mine
                and any(game_tables.kind(k).mage for k in can))


def affordable(view, n: int) -> tuple[int, int] | None:
    """The captain we could hire there this month: (type, gold)."""
    f = view.orders
    if f.provinces[n].commanders or view.reports[n].fort_holder != f.nation:
        return None
    if view.reports[n].fort and n != view.home and only_mages(view, n, recruitable_units.hiring(view, n)["commanders"]):
        return None
    pick = commander_skills.leader(view, n)
    return pick if pick and pick[1] <= f.gold else None
