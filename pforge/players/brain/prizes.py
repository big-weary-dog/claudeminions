"""What a land is worth to us."""
from __future__ import annotations

import random
from typing import Callable

from . import forecast
from .month import Month
from .parts import Part

TAX = 0.01                              # gold a month from each inhabitant
THRONE = 500                            # gold that a throne is worth to us

PRIZE = Part("prize", "what each land is worth to us in gold, 0 for one we must not touch: a function of a `forecast.Target`",
             scores="Choosing moves")


@PRIZE.version("income")
def worth(m: Month) -> Callable[[forecast.Target], float]:
    """What a land is worth to us in gold: what it pays in the months ahead, and more beside a fort, which draws on its resources."""
    v, d, luck = m.view, m.dials, {}
    aim, foes = m.memory.get("aim", 0), m.memory.get("foes", [])

    def gold_of(t: forecast.Target) -> float:
        rival = (t.holder or 0) > 4
        if t.land in m.claimed or rival and m.temper.name == "steward" and t.holder not in foes and t.land != aim:     # no war that nobody asked for
            return 0.0
        if t.land not in luck:
            now = v.reports[t.land]
            gold = d.land + d.people * d.months * (now.population or 5000) * TAX + (THRONE if t.throne else 0)
            if any(v.reports[n].fort for n in v.near(t.land) if n in v.mine):
                gold += d.ring * (now.resources or 100)
            gold *= 4 if t.land == aim else 2 if t.holder in foes else 1
            luck[t.land] = gold * (m.temper.spite if rival else 1) * random.Random(1000 * m.seed + t.land).uniform(0.9, 1.1)
        return luck[t.land]
    return gold_of
