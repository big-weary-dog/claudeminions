"""Which soldiers to buy with what a land can raise."""
from __future__ import annotations

import math
from collections import Counter
from collections.abc import Callable
from dataclasses import replace
from functools import cache
from operator import attrgetter

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp

from ...battles import matchups, unit_roles
from ...dominions import game_tables, order_codes
from .. import best_party, recruiting_plan
from ..best_party import Means
from ..questions import commander_skills, garrisons, good_parties, land_production, recruitable_units, unit_strength, unscouted_lands
from . import win_chances
from .month import Month
from .swappable_parts import Part

MOST_A_MONTH = 120          # soldiers from one province
TRIES = 400                 # so many lots "best" compares
THIN = 200                  # gold: where less than this stands, a lot is judged as so many months (`recruiting_plan.MONTHS`) of itself
STEP = 1.6                  # a party is thought out anew when the means of a month have changed by so much
LEAST = 200                 # gold: with less a month the party is planned as if there were so much, and takes longer to raise


def greedy(view, province: int, purse: int, taste: float = 0.0, have: Means | None = None,
           foes: matchups.Army | None = None, tailor: float = 1.0) -> dict[int, int]:
    """The strongest lot of troops this province can really raise this month, beside those in its queue: {type: number}."""
    free = land_production.left(view, province, have or land_production.means(view, province))
    return raised(recruitable_units.hiring(view, province)["troops"], purse, free, taste, foes, tailor)


def liked(prices: dict[int, int], foes: matchups.Army | None = None, tailor: float = 1.0) -> tuple[list, dict[int, float]]:
    """Whom it is worth raising from *prices*, as (kind, gold), and how much each is liked. *foes* are who they will meet: against
    archers a shield is worth its price, against giants a pike is. *tailor* says how much that counts, from 0 to 1. Whoever rides counts
    with the beast and the rest of its crew either way: `mounted` and `merit` both have them in."""
    can = [(game_tables.kind(k), price) for k, price in prices.items()
           if game_tables.kind(k).map_move and "poisoncloud" not in game_tables.kind(k).abilities]        # a hydra poisons whoever stands beside it
    tailor *= bool(foes)
    good = {k.number: unit_strength.mounted(k.number) ** (1 - tailor) * ((unit_roles.counts(k.number) * matchups.merit(k.number, foes)) ** tailor if tailor else 1) for k, _ in can}
    best = max(good.values(), default=0)
    return [x for x in can if good[x[0].number] > 0.06 * best], good         # who only gets in the way is left out


def raised(prices: dict[int, int], purse: float, have: Means, taste: float = 0.0, foes: matchups.Army | None = None, tailor: float = 1.0) -> dict[int, int]:
    """The strongest lot that these means pay for, from *prices*: {type: gold}.

    Gold, resources and recruitment points all limit it. So soldiers are picked one by one, each time whoever adds the most
    strength for the share of what is left that they use up: when one of the three runs short, those who need little of it win.
    Gold spent beyond this only waits in the queue.
    *taste*, from 0 to 1, shifts it towards few and good. *foes* and *tailor* are as for `liked`.
    No more than half of them shoot, because somebody has to stand in front.
    """
    now = replace(have)
    can, good = liked(prices, foes, tailor)
    limit = {k.number: k.value(game_tables.LIMIT) for k, _ in can}
    out: dict[int, int] = {}
    while sum(out.values()) < MOST_A_MONTH:
        fit = [(k, price) for k, price in can if price <= purse and k.arms <= now.arms and k.points <= now.points
               and k.holy <= max(0, now.holy) and not 0 < limit[k.number] <= out.get(k.number, 0)]
        if not fit:
            break
        if 2 * sum(n for k, n in out.items() if matchups.shoots(k)) >= sum(out.values()):
            fit = [x for x in fit if not matchups.shoots(x[0].number)] or fit
        k, price = max(fit, key=lambda x: good[x[0].number] ** (1 + 0.4 * taste)
                       / (x[1] / max(1, purse) + x[0].arms / max(1, now.arms) + x[0].points / max(1, now.points)))
        out[k.number] = out.get(k.number, 0) + 1
        purse, now.arms, now.points, now.holy = purse - price, now.arms - k.arms, now.points - k.points, now.holy - k.holy
    return out


def fullest(shops: list[tuple[dict[int, int], Means, matchups.Army | None]], purse: float, taste: float = 0.0,
            tailor: float = 1.0) -> tuple[list[dict[int, int]], float]:
    """The best there is, where `raised` picks one by one: for each shop (prices, means, foes) its soldiers, all paid from one
    *purse*, and how much they are liked altogether. The same limits and the same liking, solved in whole numbers."""
    stalls = [liked(prices, foes, tailor) for prices, _, foes in shops]
    wanted = [(at, k, price, good[k.number] ** (1 + 0.4 * taste)) for at, (can, good) in enumerate(stalls) for k, price in can]
    lots: list[dict[int, int]] = [{} for _ in shops]
    if not wanted:
        return lots, 0.0
    rows, room = [[price for _, _, price, _ in wanted]], [purse]
    for at, (_, have, _) in enumerate(shops):
        here = [k if a == at else None for a, k, _, _ in wanted]
        rows += [[k.arms if k else 0 for k in here], [k.points if k else 0 for k in here], [k.holy if k else 0 for k in here],
                 [1 if k else 0 for k in here]]
        room += [have.arms, have.points, max(0, have.holy), MOST_A_MONTH]
        shots = [(1 if matchups.shoots(k.number) else -1) if k else 0 for k in here]
        if 1 in shots and -1 in shots:                  # somebody has to stand in front, where anybody can
            rows, room = rows + [shots], room + [1]
    most = [k.value(game_tables.LIMIT) if k.value(game_tables.LIMIT) > 0 else MOST_A_MONTH for _, k, _, _ in wanted]
    found = milp(-np.array([x[3] for x in wanted]), constraints=LinearConstraint(np.array(rows, float), -np.inf, room),
                 integrality=np.ones(len(wanted)), bounds=Bounds(0, most), options={"mip_rel_gap": 1e-4, "node_limit": 2000})
    if found.x is None:
        return lots, 0.0
    for (at, k, _, _), many in zip(wanted, found.x):
        if round(many):
            lots[at][k.number] = round(many)
    return lots, sum(x[3] * round(many) for x, many in zip(wanted, found.x))


def prey(m: Month, n: int) -> dict[int, float]:
    """Who soldiers from here are likely to meet."""
    return garrisons.prey(m.view, n, (m.memory.get("massing") or [0])[0])


BUYER = Part("buyer", "which soldiers to buy in a land for so much gold: {type: number}", scores="Recruiting", keeps=("parties",))


@BUYER.version("greedy")
def levy(m: Month, province: int, purse: int, taste: float = 0.0, have: Means | None = None) -> dict[int, int]:
    return greedy(m.view, province, purse, taste, have, prey(m, province), m.dials.tailor)


def standing(view, province: int) -> Counter:
    """The soldiers who will be there next month: those who do not march off now, and those who wait in the queue."""
    f = view.orders
    away = {c.unit.number for c in f.commanders} | {u.number for c in f.commanders if c.order == order_codes.MOVE for u in f.army(c)}
    return Counter(u.kind for u in f.units.values() if u.province == province and u.number not in away and not u.rider) \
        + Counter(k for k, _ in f.provinces[province].troops)


def chief(view, province: int) -> int:
    """The type of the captain who will lead whom we raise: the best who stays there, or else whoever we would hire."""
    if there := [game_tables.kind(c.unit.kind) for c in commander_skills.staying(view, province, set())]:
        return max(there, key=lambda k: (not k.mage, k.leads)).number
    lead = commander_skills.leader(view, province)
    return lead[0] if lead else good_parties.CHIEF


def prospects(m: Month, province: int, prices: dict[int, int], purse: int) -> Callable[[best_party.Men], float]:
    """What a lot from *prices* is worth in gold, by our forecast: the lands that it takes together with those who stand there, one after the
    other, and what is left of the army then. Every lot counts as if it had cost the whole *purse*: gold that it leaves over has no other use,
    for mages and buildings have had theirs. It meets every garrison that scouts have seen in reach. If they have seen none, those that recorded
    games met."""
    stand = Counter({k: n for k, n in standing(m.view, province).items() if game_tables.kind(k).map_move})
    cost, leads = {k: game_tables.gold(k) for k in stand} | prices, chief(m.view, province)
    thin = sum(cost[k] * n for k, n in stand.items()) < THIN
    foes = [win_chances.Foe.of(m, n) for n in garrisons.around(m.view, province)] or unscouted_lands.foes(province, False, m.dials.mage_fear)
    times = recruiting_plan.MONTHS if thin else 1
    whole = sum(cost[k] * n for k, n in stand.items()) + purse * times

    @cache
    def fought(lot: tuple) -> float:
        men = stand + Counter({k: n * times for k, n in lot})
        us = win_chances.Army.raised(men, leads)
        said = [win_chances.against(m, us, foe) for foe in foes]
        win, lost = (sum(ask(t.curve)(t.odds, False, men.total()) for t in said) / len(said) for ask in (attrgetter("chance"), attrgetter("losses")))
        p = good_parties.rated(men, cost, game_tables.kind(leads).leads, win, lost)
        return good_parties.LAND * p.lands + whole * max(0.0, 1 - p.lost * good_parties.row(p.win, p.lost)[1])
    return lambda lot: fought(tuple(sorted(lot.items())))


@BUYER.version("best")
def optimum(m: Month, province: int, purse: int, taste: float = 0.0, have: Means | None = None) -> dict[int, int]:
    """The lot that takes the most land and brings the most of its army back, by our forecast: see `prospects`. Nobody is liked or disliked beforehand,
    so *taste* says nothing here."""
    free, prices = land_production.left(m.view, province, have or land_production.means(m.view, province)), recruitable_units.hiring(m.view, province)["troops"]
    if not prices or purse < min(prices.values()):
        return {}
    worth = prospects(m, province, prices, purse)
    lot = best_party.party(prices, purse, free, 0, [], TRIES, worth)
    fuller = [best_party.filled(lot, k, prices, purse, free) for k in good_parties.willing(prices)]         # what is left over buys a third kind
    return max([lot, *(some for some in fuller if best_party.fits(some, prices, purse, free))], key=worth)


def _about(x: float) -> float:
    """Only roughly, in steps of `STEP`."""
    return STEP ** round(math.log(x) / math.log(STEP)) if x >= 1 else 0.0


@BUYER.version("party")
def fielded(m: Month, province: int, purse: int, taste: float = 0.0, have: Means | None = None) -> dict[int, int]:
    """This month's share of the party that takes the most land, by battles fought out beforehand: see `questions/good_parties.py`.

    What "greedy" would buy is one of the parties tried. The answer is kept in the memory until the means change, because it takes
    some seconds. A land without a fort raises no party of its own, only a levy as ever.
    """
    if not m.view.reports[province].fort:
        return levy(m, province, purse, taste, have)
    have, prices = have or land_production.means(m.view, province), recruitable_units.hiring(m.view, province)["troops"]
    gold, about = max(LEAST, _about(purse)), Means(_about(have.arms), _about(have.points), have.holy)
    kept, key = m.memory.setdefault("parties", {}), " ".join(map(str, (province, *map(round, (gold, about.arms, about.points, about.holy)))))
    if key not in kept or not kept[key].keys() <= {str(k) for k in prices}:
        lead = commander_skills.leader(m.view, province)
        leads = min(game_tables.kind(lead[0]).leads, commander_skills.FULL_SQUAD) if lead else commander_skills.CAPTAIN
        usual = raised(prices, gold, about, taste, prey(m, province), m.dials.tailor)
        found = good_parties.best(prices, gold, about, leads, months=recruiting_plan.MONTHS, also=[usual])
        kept[key] = {str(k): n for k, n in found.men.items()} if found else {}
    return recruiting_plan.month_of({int(k): n for k, n in kept[key].items()}, prices, purse, land_production.left(m.view, province, have))
