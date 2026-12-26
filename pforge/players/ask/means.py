"""What a land can raise in a month, and what is still free of it."""
from __future__ import annotations

from collections import Counter

from .. import gamedata
from ..party import Means

PEOPLE = ((5000, 100), (10000, 200), (20000, 300), (40000, 400), (10 ** 9, 500))        # up to so many, one point for each so many
HOME_FORT, BUILT_FORT = 2.0, 1.5        # what a fort makes of the points: 1.75 to 2.25 in the capitals we measured, 1.5 for palisades
DRAWN = 0.3                             # the share of a neighbour's resources that a fort draws in


def means(view, province: int) -> Means:
    """The month's resources and recruitment points, by the rules we could confirm by hosting."""
    now = view.reports[province]
    scale = lambda n, key: ((view.reports[n].scales or {}).get(key, 0))                             # noqa: E731
    def iron(n: int) -> float:
        return ((view.reports[n].resources or 0) * (1 - 0.15 * scale(n, "sloth")) * (1 - 0.03 * scale(n, "turmoil"))
                * 100 / (100 + (view.reports[n].unrest or 0)))
    people, points, low = now.population or 0, 20.0, 0
    for top, each in PEOPLE:
        points += max(0, min(people, top) - low) / each
        low = top
    points *= 1 - 0.1 * scale(province, "turmoil")
    arms = iron(province)
    if now.fort:
        points *= HOME_FORT if province == view.home else BUILT_FORT
        arms += DRAWN * sum(iron(n) for n in view.links.get(province, []) if n in view.mine and not view.reports[n].fort)
    else:
        arms /= 2
    if (now.unrest or 0) >= 100:
        arms = points = 0
    return Means(arms, points, max(1, now.strength or 0))


def left(view, province: int, have: Means) -> Means:
    """The same after everyone who already waits in the queue."""
    queue = [gamedata.kind(k) for k, _ in view.orders.provinces[province].troops]
    return Means(have.arms - sum(k.arms for k in queue), have.points - sum(k.points for k in queue), have.holy - sum(k.holy for k in queue))


def income(view) -> int:
    rows = view.scores.get(view.orders.nation)
    return rows[-1].income if rows else 400


def late(view, province: int, have: Means | None = None) -> Counter:
    """Troops in the queue who would wait for more than another month."""
    f, have = view.orders, have or means(view, province)
    arms = points = 0
    out: Counter = Counter()
    for k, _ in f.provinces[province].troops:
        arms, points = arms + gamedata.kind(k).arms, points + gamedata.kind(k).points
        if arms > 2 * have.arms or points > 2 * have.points:
            out[k] += 1
    return out
