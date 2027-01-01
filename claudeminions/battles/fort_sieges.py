"""What it takes to breach a fort and to storm it.

    months_to_breach(1, {67: 80}, {62: 10})             # 4: 80 men before a palisade with 10 inside
    gold_to_storm(3, {67: 80}, {62: 60})                # what such an army has to be worth to win four storms of five
    chance_to_storm(3, {67: 80}, {62: 60})              # and how likely this one wins

The numbers and where they come from: docs/bot/findings.md, "Storming a fort".
"""
from __future__ import annotations

import math
from collections.abc import Mapping, Sequence

from ..dominions import fort_types, game_tables
from . import unit_roles
from .soldier_worth import stake

GUARDS = 0, 10, 20, 30, 40                          # how strong the fort's own men are: palisade, fortress, castle, citadel
WORTH = 0, 450, 1050, 2300, 2750                    # and the gold that the fort is worth to its defenders
OURS = {"line": 0.95, "shoot": 1.5, "fly": 0.75, "ride": 0.55, "trample": 0.55}     # what a gold piece counts for in a storm. Archers never came alone
THEIRS = {"line": 1.15, "shoot": 2.1, "fly": 1.5, "ride": 1.1, "trample": 0.8}      # and for the defenders
OUR_ARMIES = 0.5                                    # an army as we have it in a war, of 2 to 28 types, is worth this share of what its types promise
MAGES_INSIDE = 1.0                                  # and the defenders' mages so many times what ours are worth at the front in the open
MINDLESS = 50                                       # their morale
UNKNOWN = 1.3                                       # how far what a fort really holds lies from what we think: the spread of its logarithm (232 storms after a lost one)
STEEP = 2.7                                         # by how much the odds of a storm rise with the logarithm of what we bring


def pull(men: Mapping[int, int]) -> float:
    """What these take off the walls in a month, commanders too. Fliers count twice, and masons, sappers or cave grubs have a bonus of their own."""
    return sum(n * _strength(game_tables.kind(k)) for k, n in men.items())


def mending(fort: int, inside: Mapping[int, int] = {}) -> float:
    """How much of the walls of this kind of fort is mended in a month, by its own men and those *inside*. They do half of what they would do to
    walls, the mindless an eighth of that, and animals and the undisciplined half of it."""
    out = 0.0
    for number, n in inside.items():
        k = game_tables.kind(number)
        share = (1 / 8 if k.morale >= MINDLESS else 1) * (1 / 2 if game_tables.ANIMAL in k.flags else 1) * (1 / 2 if "undisciplined" in k.abilities else 1)
        out += n * share * (_strength(k, "castledef"))
    return 1 + 2.6 * fort_types.kind(fort).guards + out / 2


def _strength(k: game_tables.Kind, bonus: str = "siegebonus") -> float:
    return k.strength ** 2 / 100 * (2 if k.flies else 1) + k.abilities.get(bonus, 0)


def months_to_breach(fort: int, ours: Mapping[int, int], inside: Mapping[int, int] = {}, walls: int | None = None) -> int | None:
    """After how many months of siege, the one of the arrival counted, the fort can be stormed. None if never. *walls* is what is left of them,
    if that is known. Spells are not counted."""
    left, gain = fort_types.kind(fort).walls if walls is None else walls, pull(ours) - mending(fort, inside)
    return 0 if left <= 0 else math.ceil(left / gain) if gain > 0 else None


def defence(fort: int, inside: Mapping[int, int] = {}, mages_inside: float = 0.0) -> float:
    """What a breached fort of this kind holds against a storm. *mages_inside* is the gold in soldiers that the mages in it are as good as."""
    guards = min(fort_types.kind(fort).guards, GUARDS[-1])
    step = max(i for i, g in enumerate(GUARDS[:-1]) if g <= guards)
    fort_gold = WORTH[step] + (WORTH[step + 1] - WORTH[step]) * (guards - GUARDS[step]) / (GUARDS[step + 1] - GUARDS[step])
    return fort_gold + gold(inside, THEIRS) + MAGES_INSIDE * mages_inside


def attack(ours: Mapping[int, int], mages: float = 0.0) -> float:
    """What these soldiers bring against it. *mages* is the gold in soldiers that ours are as good as: they add it, however good or bad the soldiers are."""
    return OUR_ARMIES * gold(ours, OURS) + mages


def odds(attack: float, defence: float, in_vain: Sequence[float] = ()) -> float:
    """How likely so much attack takes a breached fort. *in_vain* are the attacks that failed there: each makes it likelier that whoever is inside is
    stronger than we think, the more so the stronger it was. So the same army is worth less there with every storm that it loses."""
    if attack <= 0:
        return 0.0
    wins = lambda gold, holds: 1 / (1 + (holds / gold) ** STEEP)       # noqa: E731
    if not in_vain:
        return wins(attack, defence)
    likely = {holds: math.exp(-z * z / 2) * math.prod(1 - wins(gold, holds) for gold in in_vain)
              for z in (i / 4 for i in range(-16, 17)) for holds in [defence * math.exp(UNKNOWN * z)]}
    return min(wins(attack, defence), sum(p * wins(attack, holds) for holds, p in likely.items()) / sum(likely.values()))


def gold_to_storm(fort: int, ours: Mapping[int, int], inside: Mapping[int, int] = {}, chance: float = 0.8, mages_inside: float = 0.0) -> float:
    """What an army mixed like *ours* has to be worth in gold, commanders left out, to take a breached fort with this *chance* without mages."""
    if not (spent := gold(ours)):
        raise ValueError("Nobody to storm with.")
    return defence(fort, inside, mages_inside) * (chance / (1 - chance)) ** (1 / STEEP) * spent / attack(ours)


def chance_to_storm(fort: int, ours: Mapping[int, int], inside: Mapping[int, int] = {}, mages: float = 0.0, mages_inside: float = 0.0) -> float:
    """How likely this army takes a breached fort. Mages alone don't storm."""
    return odds(attack(ours, mages), defence(fort, inside, mages_inside)) if gold(ours) else 0.0


def gold(men: Mapping[int, int], counts: Mapping[str, float] | None = None) -> float:
    """What these soldiers cost, and creatures that nobody hires what soldiers as good cost, each sort weighed by *counts*."""
    return sum(n * stake(k) * (counts[unit_roles.role(k)] if counts else 1) for k, n in men.items())
