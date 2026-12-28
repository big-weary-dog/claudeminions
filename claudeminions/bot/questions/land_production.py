"""What a land can raise in a month, and what is still free of it."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from ...dominions import fort_types, game_tables

PEOPLE = ((5000, 100), (10000, 200), (20000, 300), (40000, 400), (10 ** 9, 500))        # up to so many, one point for each so many


@dataclass
class Means:
    """What a province can spend on soldiers in one month. All three run out separately, and gold is shared by the whole realm."""
    arms: float                 # resources
    points: float               # recruitment points
    holy: int                   # holy points, for sacred soldiers


def scale(view, province: int, key: str) -> int:
    return (view.reports[province].scales or {}).get(key, 0)


def iron(view, province: int, unknown: float = 0) -> float:
    """The resources that a land has this month, after its scales and unrest. *unknown* stands in where no report has counted them."""
    now = view.reports[province]
    return ((now.resources or unknown) * (1 - 0.15 * scale(view, province, "sloth")) * (1 - 0.03 * scale(view, province, "turmoil"))
            * 100 / (100 + (now.unrest or 0)))


def drawn(view, fort: int, land: int, unknown: float = 0) -> float:
    """What a fort draws from a land beside it, once that is ours. Nothing from another fort."""
    if not view.reports[fort].fort or land not in view.links.get(fort, []) or view.reports[land].fort:
        return 0.0
    return fort_types.kind(view.reports[fort].fort).draws * iron(view, land, unknown)


def means(view, province: int) -> Means:
    """The month's resources and recruitment points, by the rules we could confirm by hosting."""
    now = view.reports[province]
    people, points, low = now.population or 0, 20.0, 0
    for top, each in PEOPLE:
        points += max(0, min(people, top) - low) / each
        low = top
    points *= 1 - 0.1 * scale(view, province, "turmoil")
    arms = iron(view, province)
    if now.fort:
        points *= fort_types.kind(now.fort).recruits
        arms += sum(drawn(view, province, n) for n in view.links.get(province, []) if n in view.mine)
    else:
        arms /= 2
    if (now.unrest or 0) >= 100:
        arms = points = 0
    return Means(arms, points, max(1, now.strength or 0))


def captains(view, province: int) -> int:
    """The resources that the commanders in the queue take. They need no recruitment points."""
    return sum(game_tables.kind(k).arms for k, _ in view.orders.provinces[province].commanders)


def beside(have: Means, commander: int) -> Means:
    """The same after a commander of this type, who is equipped before the soldiers."""
    return Means(have.arms - game_tables.kind(commander).arms, have.points, have.holy)


def left(view, province: int, have: Means) -> Means:
    """The same after everyone who already waits in the queue."""
    queue = [game_tables.kind(k) for k, _ in view.orders.provinces[province].troops]
    return Means(have.arms - captains(view, province) - sum(k.arms for k in queue), have.points - sum(k.points for k in queue),
                 have.holy - sum(k.holy for k in queue))


def equipped(view, province: int, have: Means) -> tuple[list[int], list[int]]:
    """The soldiers in the queue: those whom this month can equip, who stand there next month, and those who have to wait."""
    arms, points, holy = have.arms - captains(view, province), have.points, have.holy
    now, later = [], []
    for k, _ in view.orders.provinces[province].troops:
        kind = game_tables.kind(k)
        if kind.arms <= arms and kind.points <= points and kind.holy <= holy:
            now.append(k)
            arms, points, holy = arms - kind.arms, points - kind.points, holy - kind.holy
        else:
            later.append(k)
    return now, later


def in_time(view, province: int, have: Means) -> list[int]:
    """The soldiers in the queue, first those whom this month can equip. The game goes down the queue and stops at the first for whom
    something is lacking, so whoever has to wait must not stand before others who need not."""
    now, later = equipped(view, province, have)
    return now + later


def places(view, province: int) -> int:
    """What commanders of one month may take together there: see game_tables.Kind.place."""
    return fort_types.kind(view.reports[province].fort or 0).places


def income(view) -> int:
    rows = view.scores.get(view.orders.nation)
    return rows[-1].income if rows else 400


def late(view, province: int, have: Means | None = None) -> Counter:
    """Troops in the queue who would wait for more than another month."""
    f, have = view.orders, have or means(view, province)
    arms, points = captains(view, province), 0
    out: Counter = Counter()
    for k, _ in f.provinces[province].troops:
        arms, points = arms + game_tables.kind(k).arms, points + game_tables.kind(k).points
        if arms > 2 * have.arms or points > 2 * have.points:
            out[k] += 1
    return out
