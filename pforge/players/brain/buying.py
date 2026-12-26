"""Which soldiers to buy with what a land can raise."""
from __future__ import annotations

from dataclasses import replace

from .. import brief, gamedata, lineup, matchup
from ..party import Means
from ..ask import strength
from ..ask.means import income, late, left, means      # noqa: F401  moved
from . import garrisons
from .month import Month
from .parts import Part

MOST_A_MONTH = 120          # soldiers from one province


def greedy(view, province: int, purse: int, taste: float = 0.0, have: Means | None = None,
           foes: matchup.Army | None = None, tailor: float = 1.0) -> dict[int, int]:
    """The strongest lot of troops this province can really raise this month, beside those in its queue: {type: number}."""
    return raised(brief.hiring(view, province)["troops"], purse, left(view, province, have or means(view, province)), taste, foes, tailor)


def raised(prices: dict[int, int], purse: float, have: Means, taste: float = 0.0, foes: matchup.Army | None = None, tailor: float = 1.0) -> dict[int, int]:
    """The strongest lot that these means pay for, from *prices*: {type: gold}.

    Gold, resources and recruitment points all limit it. So soldiers are picked one by one, each time whoever adds the most
    strength for the share of what is left that they use up: when one of the three runs short, those who need little of it win.
    Gold spent beyond this only waits in the queue.
    *taste*, from 0 to 1, shifts it towards few and good. *foes* are who they will meet: against archers a shield is worth
    its price, against giants a pike is. *tailor* says how much that counts, from 0 to 1.
    No more than half of them shoot, because somebody has to stand in front.
    """
    now = replace(have)
    can = [(gamedata.kind(k), price) for k, price in prices.items()
           if gamedata.kind(k).map_move and "poisoncloud" not in gamedata.kind(k).abilities]        # a hydra poisons whoever stands beside it
    limit = {k.number: k.value(gamedata.LIMIT) for k, _ in can}
    tailor *= bool(foes)
    good = {k.number: strength.worth(k.number) ** (1 - tailor) * ((lineup.counts(k.number) * matchup.merit(k.number, foes)) ** tailor if tailor else 1) for k, _ in can}
    best = max(good.values(), default=0)
    can = [x for x in can if good[x[0].number] > 0.06 * best]           # who only gets in the way
    out: dict[int, int] = {}
    while sum(out.values()) < MOST_A_MONTH:
        fit = [(k, price) for k, price in can if price <= purse and k.arms <= now.arms and k.points <= now.points
               and k.holy <= max(0, now.holy) and not 0 < limit[k.number] <= out.get(k.number, 0)]
        if not fit:
            break
        if 2 * sum(n for k, n in out.items() if matchup.shoots(k)) >= sum(out.values()):
            fit = [x for x in fit if not matchup.shoots(x[0].number)] or fit
        k, price = max(fit, key=lambda x: good[x[0].number] ** (1 + 0.4 * taste)
                       / (x[1] / max(1, purse) + x[0].arms / max(1, now.arms) + x[0].points / max(1, now.points)))
        out[k.number] = out.get(k.number, 0) + 1
        purse, now.arms, now.points, now.holy = purse - price, now.arms - k.arms, now.points - k.points, now.holy - k.holy
    return out


def prey(m: Month, n: int) -> dict[int, float]:
    """Who soldiers from here are likely to meet."""
    return garrisons.prey(m.view, n, (m.memory.get("massing") or [0])[0])


BUYER = Part("buyer", "which soldiers to buy in a land for so much gold: {type: number}", scores="Recruiting")


@BUYER.version("greedy")
def levy(m: Month, province: int, purse: int, taste: float = 0.0, have: Means | None = None) -> dict[int, int]:
    return greedy(m.view, province, purse, taste, have, prey(m, province), m.dials.tailor)


def measured(m: Month, n: int, learn: bool = True) -> Means:
    """What this fort can spend, put right by what became of last month's queue: some nations do better than the rules say."""
    have, better = means(m.view, n), m.memory.setdefault("better", {})
    last, now = m.memory.get("queued", {}).get(str(n)), better.get(str(n), 1.05)
    if learn and last and last[2]:
        still = len(m.f.provinces[n].troops)
        now = min(1.5, now * 1.08) if not still else max(0.8, now * 0.93) if still > 0.25 * last[2] else now
    better[str(n)] = round(now, 3)
    return Means(have.arms * now, have.points * now, have.holy)
