"""Which soldiers to buy with what a land can raise."""
from __future__ import annotations

from dataclasses import replace

from ...battles import matchups, unit_roles
from ...dominions import game_tables
from ..questions import garrisons, land_production, recruitable_units, unit_strength
from ..questions.land_production import Means
from .month import Month

MOST_A_MONTH = 120          # soldiers from one province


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


def prey(m: Month, n: int) -> dict[int, float]:
    """Who soldiers from here are likely to meet: those whom the plan that waits for them attacks, or else those we gather for elsewhere."""
    waits = (p.land for p in m.chosen if any(m.parties[i].late and m.parties[i].land == n for i in p.party))
    return garrisons.prey(m.view, n, next(waits, (m.memory.get("massing") or [0])[0]))


def levy(m: Month, province: int, purse: int, taste: float = 0.0, have: Means | None = None) -> dict[int, int]:
    """Which soldiers to buy in a land for so much gold: {type: number}."""
    return greedy(m.view, province, purse, taste, have, prey(m, province), m.dials.tailor)
