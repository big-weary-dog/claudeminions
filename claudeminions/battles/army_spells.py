"""What the great spells of our mages are worth to an army in the open, as a share of its own gold in soldiers.

    worth("Fog Warriors", 4, 12000)             # Worth(share=0.22, low=0.14, high=0.30): as if the army had 22% more soldiers

Measured against enemies without mages, with armies of 1,000 to 12,000 gold and at most 8 mages who each have the spell scripted and the gems for it.
Outside that the nearest size and number count. The numbers and where they come from: docs/bot/findings.md, "Mages in the open".
"""
from __future__ import annotations

import math
from collections.abc import Sequence
from typing import NamedTuple

SIZES, MAGES = (1000, 4000, 12000), (1, 2, 4, 8)   # gold in soldiers, and mages, for which the margins were worked out
MOST = 2.0                                          # no army with more than three times the gold was tried
# ln(1 + share) = first x mages ** second x (gold / 4000) ** -third.  A second of 0: the whole field is covered at once, so one mage does it all.
SPELLS = {
    "Howl": (0.1629, 0, 0.541),
    "Curse of Stones": (0.1402, 0, 0.2574),
    "Fog Warriors": (0.1115, 0.5348, 0.143),
    "Marble Warriors": (0.0326, 0.6894, 0.2555),
    "Summon Earth Elemental": (0.0612, 0.8167, 0.9183),
    "Horde of Skeletons": (0.0657, 0.3603, 0.7971),
    "Flaming Arrows": (0.0307, 0.415, 0.0746),
    "Falling Fires": (0.013, 0.4187, 0.1237),
}
# Between which percents the share lies (95%): a row for each size, a pair for each number of mages, or one pair if their number does not matter
MARGINS = {
    "Howl": (((30, 57),),
             ((10, 24),),
             ((3, 15),)),
    "Curse of Stones": (((11, 42),),
                        ((8, 26),),
                        ((4, 26),)),
    "Fog Warriors": (((10, 24), (17, 32), (25, 47), (34, 75)),
                     ((9, 16), (13, 23), (19, 33), (26, 55)),
                     ((7, 14), (10, 20), (14, 30), (18, 50))),
    "Marble Warriors": (((1, 14), (3, 21), (4, 32), (7, 48)),
                        ((1, 7), (3, 10), (5, 15), (7, 24)),
                        ((1, 5), (2, 8), (4, 11), (5, 18))),
    "Summon Earth Elemental": (((19, 39), (36, 74), (70, 154), (142, 378)),
                               ((5, 10), (9, 16), (16, 28), (28, 57)),
                               ((1, 4), (3, 7), (5, 12), (9, 20))),
    "Horde of Skeletons": (((15, 30), (22, 38), (29, 52), (37, 78)),
                           ((5, 10), (6, 12), (8, 16), (10, 23)),
                           ((2, 5), (2, 6), (3, 8), (3, 11))),
    "Flaming Arrows": (((1, 10), (2, 11), (2, 14), (3, 19)),
                       ((1, 7), (1, 8), (2, 10), (3, 13)),
                       ((1, 6), (1, 7), (2, 9), (2, 13))),
    "Falling Fires": (((-2, 9), (-3, 9), (-6, 9), (-10, 10)),
                      ((0, 5), (-1, 5), (-2, 5), (-3, 7)),
                      ((0, 4), (0, 5), (-1, 6), (-1, 9))),
}


class Worth(NamedTuple):
    share: float
    low: float
    high: float


def worth(spell: str, mages: int, gold: float) -> Worth:
    """What *mages* with this spell add to an army with soldiers for so much *gold*, and the margin. KeyError for a spell that was not measured."""
    first, second, third = SPELLS[spell]
    if mages < 1:
        return Worth(0.0, 0.0, 0.0)
    mages, gold = min(mages, MAGES[-1]), min(max(gold, SIZES[0]), SIZES[-1])
    ends = [_between(gold, SIZES, [_between(mages, MAGES, [math.log1p(pair[end] / 100) for pair in row]) for row in MARGINS[spell]]) for end in (0, 1)]
    return Worth(*(min(MOST, math.expm1(log)) for log in (first * mages ** second * (gold / 4000) ** -third, *ends)))


def _between(x: float, marks: Sequence[int], values: Sequence[float]) -> float:
    """The value at *x*, on straight lines between those at the *marks*, by the logarithm of x. A single value holds everywhere."""
    for (a, one), (b, other) in zip(zip(marks, values), zip(marks[1:], values[1:])):
        if x <= b:
            return one + (other - one) * math.log(x / a) / math.log(b / a)
    return values[-1]
