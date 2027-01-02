"""What a land can raise in a month, and what is still free of it."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from ...dominions import fort_types, game_tables, pretender
from ...dominions.constants import CAVE, SEA
from ...dominions.month_view import WALL

SMITH = 407                                 # the value of commanders who add resources
ICE_SMITH = 489                             # of those who add them for each degree of cold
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


def reach(view, province: int) -> int:
    """How many hundredths of the resources next door the fort of a land draws. A fort of ice goes by the cold."""
    kind = fort_types.kind(view.reports[province].fort or 0)
    most = round(100 * kind.draws)
    return most - int((3 - view.chill(province)) * most / 10) if kind.ice else most


def share(view, fort: int, land: int) -> int:
    """How many hundredths of the resources of a land beside it a fort draws. None between land and sea, nor over a wall."""
    apart = (view.terrain.get(fort, 0) ^ view.terrain.get(land, 0)) & SEA or view.borders.get(frozenset((fort, land)), 0) & WALL
    return 0 if apart or land not in view.links.get(fort, []) else reach(view, fort)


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
    return sum(smith(view, province, game_tables.kind(c.unit.kind)) for c in view.orders.commanders if c.unit.province == province)


def smith(view, province: int, kind: game_tables.Kind) -> int:
    """The resources that one commander of this type adds in a fort this month. Smiths of ice add theirs for each degree of cold."""
    return kind.value(SMITH) + kind.value(ICE_SMITH) * max(0, view.chill(province))


def holy_points(view) -> int:
    """What sacred soldiers and commanders of one month may cost in each land. It goes by our god, not by the dominion in that land."""
    temples = sum(bool(view.reports[n].temple) for n in view.mine)
    return min(20, view.orders.god_dominion + temples // 5) + temples * game_tables.nation(view.orders.nation).temple_holy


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
    return Means(arms, points, holy_points(view))


def needs(view, province: int) -> tuple[list[Means], list[Means]]:
    """What each commander and each soldier in the queue still takes. The first of each kind may have got a part of it in earlier months. The
    points of a commander are places."""
    here = view.orders.provinces[province]
    kinds = [[game_tables.kind(k) for k, _ in queue] for queue in (here.commanders, here.troops)]
    out = [Means(k.arms, k.place, k.holy) for k in kinds[0]], [Means(k.arms, k.points, k.holy) for k in kinds[1]]
    for queue, got in zip(out, here.begun):
        if queue:
            queue[0] = Means(max(0, queue[0].arms - got.arms), max(0, queue[0].points - got.points), max(0, queue[0].holy - got.holy))
    return out


def captains(view, province: int) -> Means:
    """What the commanders in the queue still take. They need no recruitment points."""
    heads = needs(view, province)[0]
    return Means(sum(k.arms for k in heads), 0, sum(k.holy for k in heads))


def free_places(view, province: int) -> int:
    """How many of the month's places the commanders in the queue leave. Below zero if they take more than a month has."""
    return places(view, province) - sum(k.points for k in needs(view, province)[0])


def beside(have: Means, commander: int) -> Means:
    """The same after a commander of this type, who is equipped before the soldiers."""
    kind = game_tables.kind(commander)
    return Means(have.arms - kind.arms, have.points, have.holy - kind.holy)


def left(view, province: int, have: Means) -> Means:
    """The same after everyone who already waits in the queue."""
    queue, first = needs(view, province)[1], captains(view, province)
    return Means(have.arms - first.arms - sum(k.arms for k in queue), have.points - sum(k.points for k in queue),
                 have.holy - first.holy - sum(k.holy for k in queue))


def equipped(view, province: int, have: Means) -> tuple[list[int], list[int]]:
    """The soldiers in the queue: those whom this month can equip, who stand there next month, and those who have to wait."""
    first = captains(view, province)
    arms, points, holy = have.arms - first.arms, have.points, have.holy - first.holy
    now, later = [], []
    for (k, _), need in zip(view.orders.provinces[province].troops, needs(view, province)[1]):
        if need.arms <= arms and need.points <= points and need.holy <= holy:
            now.append(k)
            arms, points, holy = arms - need.arms, points - need.points, holy - need.holy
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


def tax(view, province: int) -> int:
    """The gold that a land of ours brings in a month, before upkeep. A fort adds half of the share that it draws from next door."""
    now, away = view.reports[province], abs(view.chill(province) - pretender.climate(view.orders.nation))
    gold = (now.population or 0) / 100
    for more in (-3 * scale(view, province, "turmoil"), -3 * scale(view, province, "sloth"), -scale(view, province, "death"), -5 * away,
                 reach(view, province) / 2):
        gold = int(gold * (100 + more) / 100)
    sites = [game_tables.site(s) for s in now.sites]
    return int(gold * 100 / (100 + 2 * (now.unrest or 0))) + sum(s.gold for s in sites if not s.throne)


def income(view) -> int:
    """The gold of a month before upkeep, as in the score table. In month 1 that still says 0, so there we count the taxes of our lands."""
    rows = view.scores.get(view.orders.nation)
    return rows[-1].income if rows and rows[-1].income else sum(tax(view, n) for n in view.mine)


def upkeep(view) -> float:
    """What our soldiers and commanders cost a month: a fifteenth of their price, for sacred ones half of that (manual, "Upkeep")."""
    f = view.orders
    heads = {c.unit.number for c in f.commanders}
    return sum(game_tables.gold(u.kind, u.number in heads) / (30 if game_tables.kind(u.kind).sacred else 15) for u in f.units.values()
               if u.owner == f.nation and not u.rider)


def late(view, province: int, have: Means | None = None) -> Counter:
    """Troops in the queue who would wait for more than another month."""
    f, have = view.orders, have or means(view, province)
    arms, points = captains(view, province).arms, 0
    out: Counter = Counter()
    for (k, _), need in zip(f.provinces[province].troops, needs(view, province)[1]):
        arms, points = arms + need.arms, points + need.points
        if arms > 2 * have.arms or points > 2 * have.points:
            out[k] += 1
    return out
