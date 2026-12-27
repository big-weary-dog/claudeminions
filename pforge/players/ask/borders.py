"""Which lands of ours are exposed, which are quiet, and which rivals are near."""
from __future__ import annotations


def front(view, province: int) -> int:
    """How many lands beside this one are not ours."""
    return sum(x not in view.mine for x in view.near(province))


def quiet(view) -> list[int]:
    """Lands of ours that obey."""
    return [n for n in view.mine if view.reports[n].fort_holder == view.orders.nation and (view.reports[n].unrest or 0) < 40]


def rivals(view) -> set[int]:
    """Lands of other nations that no treaty keeps from marching in."""
    return {n for n, h in view.holders.items() if (h or 0) > 4 and n not in view.mine and view.treaties.get(h, 0) >= 0}
