"""What a land can raise in a month, and what is still free of it."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from ...dominions import fort_types, game_tables
from ...dominions.constants import CAVE, SEA
from ...dominions.month_view import WALL

SMITH = 407                                 # the value of commanders who add resources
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
    """The resources that a land has this month. Its scales and unrest lower those of the ground, not those of its magic sites. *unknown*
    stands in where no report has counted them. The rounding is the game's."""
    now = view.reports[province]
    ground = int((now.resources or unknown) * (100 - 3 * scale(view, province, "turmoil")) / 100)
    ground = int(ground * (100 - 15 * scale(view, province, "sloth")) / 100)
    sites = [game_tables.site(s) for s in now.sites]
    return int(ground * 100 / (100 + (now.unrest or 0))) + sum(s.arms for s in sites if not s.throne)        # a throne gives only to its claimer


def share(view, fort: int, land: int) -> int:
    """How many hundredths of the resources of a land beside it a fort draws. None between land and sea, nor over a wall."""
    kind = fort_types.kind(view.reports[fort].fort or 0)
    apart = (view.terrain.get(fort, 0) ^ view.terrain.get(land, 0)) & SEA or view.borders.get(frozenset((fort, land)), 0) & WALL
    if not kind.draws or apart or land not in view.links.get(fort, []):
        return 0
    most = round(100 * kind.draws)
    return most - int((3 - view.chill(fort)) * most / 10) if kind.ice else most


def shares(view, land: int) -> int:
    """How many hundredths all our forts beside a land draw together."""
    return sum(share(view, n, land) for n in view.links.get(land, []) if n in view.mine)


def drawn(view, fort: int, land: int, unknown: float = 0) -> float:
    """What a fort draws from a land beside it, once that is ours. Nothing from another fort. Forts that want more than all divide it."""
    if view.reports[land].fort:
        return 0.0
    return int(share(view, fort, land) * int(iron(view, land, unknown) * 100 / max(100, shares(view, land))) / 100)


def smiths(view, province: int) -> int:
    """The resources that commanders who are smiths add where a fort stands."""
    return sum(game_tables.kind(c.unit.kind).value(SMITH) for c in view.orders.commanders if c.unit.province == province)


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
        who = game_tables.nation(view.orders.nation)
        arms = int(arms * (100 + who.fort_arms) / 100)
        arms = int(arms * (100 + who.cave_arms) / 100) if view.terrain.get(province, 0) & CAVE else arms
        arms += smiths(view, province) + sum(drawn(view, province, n) for n in view.links.get(province, []) if n in view.mine)
    else:
        arms = max(2, int(arms * (100 - max(50, shares(view, province))) / 100)) if shares(view, province) < 100 else 0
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
