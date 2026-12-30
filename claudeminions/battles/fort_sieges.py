"""What it takes to breach a fort and to storm it.

    months_to_breach(1, {67: 80}, {62: 10})             # 4: 80 men before a palisade with 10 inside
    gold_to_storm(3, {67: 80}, {62: 60})                # what such an army has to be worth to win four storms of five
    chance_to_storm(3, {67: 80}, {62: 60})              # and how likely this one wins

The numbers and where they come from: docs/bot/findings.md, "Storming a fort".
"""
from __future__ import annotations

import math
from collections.abc import Mapping

from ..dominions import fort_types, game_tables
from . import unit_roles

GUARDS = 0, 10, 20, 30, 40                          # how strong the fort's own men are: palisade, fortress, castle, citadel
WORTH = 0, 450, 1050, 2300, 2750                    # and the gold that the fort is worth to its defenders
OURS = {"line": 0.95, "shoot": 1.5, "fly": 0.75, "ride": 0.55, "trample": 0.55}     # what a gold piece counts for in a storm. Archers never came alone
THEIRS = {"line": 1.15, "shoot": 2.1, "fly": 1.5, "ride": 1.1, "trample": 0.8}      # and for the defenders
MIXED = -0.31                                       # an army of n types counts for n to this power. More than two types had only the computer's armies
STEEP = 2.7                                         # by how much the odds of a storm rise with the logarithm of the gold


def pull(men: Mapping[int, int]) -> float:
    """What an army takes off the walls in a month. Whoever mends them does half as much. Fliers count twice, by the manual."""
    return sum(n * k.strength ** 2 * (2 if k.flies else 1) for kind, n in men.items() for k in [game_tables.kind(kind)]) / 100


def mending(fort: int, inside: Mapping[int, int] = {}) -> float:
    """How much of the walls of this kind of fort is mended in a month, by its own men and those *inside*."""
    return 1 + 2.6 * fort_types.kind(fort).guards + pull(inside) / 2


def months_to_breach(fort: int, ours: Mapping[int, int], inside: Mapping[int, int] = {}, walls: int | None = None) -> int | None:
    """After how many months of siege, the one of the arrival counted, the fort can be stormed. None if never. *walls* is what is left of them,
    if that is known. Commanders, siege engines and spells are not counted."""
    left, gain = fort_types.kind(fort).walls if walls is None else walls, pull(ours) - mending(fort, inside)
    return 0 if left <= 0 else math.ceil(left / gain) if gain > 0 else None


def gold_to_storm(fort: int, ours: Mapping[int, int], inside: Mapping[int, int] = {}, chance: float = 0.8, mages_inside: float = 0.0) -> float:
    """What an army mixed like *ours* has to be worth in gold, commanders left out, to take a breached fort with this *chance* without mages.
    *mages_inside* is the gold in soldiers that the defenders' mages are as good as."""
    guards = min(fort_types.kind(fort).guards, GUARDS[-1])
    step = max(i for i, g in enumerate(GUARDS[:-1]) if g <= guards)
    fort_gold = WORTH[step] + (WORTH[step + 1] - WORTH[step]) * (guards - GUARDS[step]) / (GUARDS[step + 1] - GUARDS[step])
    against = fort_gold + gold(inside, THEIRS) + mages_inside
    if not (spent := gold(ours)):
        raise ValueError("Nobody to storm with.")
    return against * (chance / (1 - chance)) ** (1 / STEEP) * spent / (gold(ours, OURS) * sum(n > 0 for n in ours.values()) ** MIXED)


def chance_to_storm(fort: int, ours: Mapping[int, int], inside: Mapping[int, int] = {}, mages: float = 0.0, mages_inside: float = 0.0) -> float:
    """How likely this army takes a breached fort: `gold_to_storm` the other way round. *mages* is the gold in soldiers that its mages are as good as,
    *mages_inside* that of the defenders'."""
    if not gold(ours):
        return 0.0
    return 1 / (1 + (gold_to_storm(fort, ours, inside, 0.5, mages_inside) / (gold(ours) + mages)) ** STEEP)


def gold(men: Mapping[int, int], counts: Mapping[str, float] | None = None) -> float:
    """What these soldiers cost, each sort weighed by *counts*."""
    return sum(n * game_tables.gold(k) * (counts[unit_roles.role(k)] if counts else 1) for k, n in men.items())
