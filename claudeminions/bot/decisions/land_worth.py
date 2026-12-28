"""What a land is worth to us."""
from __future__ import annotations

import random
from typing import Callable

from . import win_chances
from .month import Month

TAX = 0.01                              # gold a month from each inhabitant
THRONE = 500                            # gold that a throne is worth to us
UNCOUNTED = 100                         # resources of a land that no report has counted: the counted ones beside forts had a median of 112


def beside(m: Month, land: int) -> list[int]:
    """Our forts next to a land."""
    return [n for n in m.view.near(land) if n in m.view.mine and m.view.reports[n].fort]


def worth(m: Month) -> Callable[[win_chances.Target], float]:
    """What a land is worth in gold: what it pays in the months ahead, plus `ring` gold for each resource of a land beside a fort."""
    v, d, luck = m.view, m.dials, {}
    aim, foes = m.memory.get("aim", 0), m.memory.get("foes", [])

    def gold_of(t: win_chances.Target) -> float:
        rival = (t.holder or 0) > 4
        if t.land in m.claimed or rival and m.temper.only_provoked and t.holder not in foes and t.land != aim:     # no war that nobody asked for
            return 0.0
        if t.land not in luck:
            now = v.reports[t.land]
            gold = d.land + d.people * d.months * (now.population or 5000) * TAX + (THRONE if t.throne else 0)
            gold += d.ring * (now.resources or UNCOUNTED) if beside(m, t.land) else 0.0
            gold *= 4 if t.land == aim else 2 if t.holder in foes else 1
            luck[t.land] = gold * (m.temper.spite if rival else 1) * random.Random(1000 * m.seed + t.land).uniform(0.9, 1.1)
        return luck[t.land]
    return gold_of
