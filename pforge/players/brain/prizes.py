"""What a land is worth to us."""
from __future__ import annotations

import random
from typing import Callable

from ..ask import hiring, means
from ..party import Means
from . import buying, forecast
from .month import Month
from .parts import Part

TAX = 0.01                              # gold a month from each inhabitant
THRONE = 500                            # gold that a throne is worth to us
UNPAID = 400                            # income before the first month has paid, as `means.income` guesses with no record
UNCOUNTED = 100                         # resources of a land that no report has counted: the counted ones beside forts had a median of 112

PRIZE = Part("prize", "what each land is worth to us in gold, 0 for one we must not touch: a function of a `forecast.Target`",
             scores="Choosing moves")


def beside(m: Month, land: int) -> list[int]:
    """Our forts next to a land."""
    return [n for n in m.view.near(land) if n in m.view.mine and m.view.reports[n].fort]


def priced(m: Month, circle: Callable[[int], float]) -> Callable[[forecast.Target], float]:
    """What a land is worth in gold: what it pays in the months ahead, and *circle*: what it is worth besides for lying beside our forts."""
    v, d, luck = m.view, m.dials, {}
    aim, foes = m.memory.get("aim", 0), m.memory.get("foes", [])

    def gold_of(t: forecast.Target) -> float:
        rival = (t.holder or 0) > 4
        if t.land in m.claimed or rival and m.temper.only_provoked and t.holder not in foes and t.land != aim:     # no war that nobody asked for
            return 0.0
        if t.land not in luck:
            now = v.reports[t.land]
            gold = d.land + d.people * d.months * (now.population or 5000) * TAX + (THRONE if t.throne else 0)
            gold += circle(t.land)
            gold *= 4 if t.land == aim else 2 if t.holder in foes else 1
            luck[t.land] = gold * (m.temper.spite if rival else 1) * random.Random(1000 * m.seed + t.land).uniform(0.9, 1.1)
        return luck[t.land]
    return gold_of


@PRIZE.version("income")
def worth(m: Month) -> Callable[[forecast.Target], float]:
    """A land beside a fort, which draws on its resources, is worth `ring` gold more for each of them."""
    return priced(m, lambda land: m.dials.ring * (m.view.reports[land].resources or UNCOUNTED) if beside(m, land) else 0.0)


def shops(m: Month) -> list[tuple[int, dict[int, int], Means, float, dict[int, float]]]:
    """Our forts as a month's levy sees them, the capital first: (land, whom it raises, what it can spend, how much better than
    the rules it does, who they will meet). The third number is what `buying.measured` found, read without writing it."""
    if "shops" not in m.__dict__:
        v, better = m.view, m.memory.get("better", {})
        ours = sorted((n for n in v.mine if v.reports[n].fort and v.reports[n].fort_holder == m.f.nation), key=lambda n: (n != v.home, n))
        m.shops = [(n, hiring.hiring(v, n)["troops"], means.means(v, n), better.get(str(n), 1.05), buying.prey(m, n)) for n in ours]
    return m.shops


def raised(m: Month, land: int = 0) -> tuple[float, float]:
    """(liking, gold) of the best soldiers all our forts could raise in a month, with *land*'s resources too if one is named. They share
    the gold that next month's recruits are expected to cost (`levy` of the income), so no land counts for gold we do not have. The
    best basket, not the one bought one by one: that one gains and loses by chance when resources change (`buying.fullest`)."""
    ours = shops(m)
    stalls = [(prices, Means((have.arms + (means.drawn(m.view, n, land, UNCOUNTED) if land else 0)) * better, have.points * better, have.holy), foes)
              for n, prices, have, better, foes in ours]
    purse = m.dials.levy * (means.income(m.view) or UNPAID)
    lots, liking = buying.fullest(stalls, purse, m.elite, m.dials.tailor)
    return liking, sum(ours[at][1][k] * many for at, lot in enumerate(lots) for k, many in lot.items())


def levied_gold(m: Month, land: int) -> float:
    """What the soldiers that a land's resources add are worth, over the `months` that a land counts for. They are reckoned at what
    today's soldiers give for a gold piece, gold for gold like the land's taxes, which would pay for them."""
    known = m.__dict__.setdefault("levies", {})             # one month, asked many times
    if land not in known:
        if 0 not in known:
            known[0] = raised(m)
        (liking, gold), (more, spent) = known[0], raised(m, land)
        rate = (liking or more) / max(1.0, gold or spent)                   # liking for each piece of gold
        known[land] = m.dials.months * max(0.0, more - liking) / rate if rate else 0.0
    return known[land]


@PRIZE.version("levy")
def levy(m: Month) -> Callable[[forecast.Target], float]:
    """A land beside a fort is worth besides what its resources would really buy there: nothing where gold or points run out first."""
    return priced(m, lambda land: levied_gold(m, land) if beside(m, land) else 0.0)
