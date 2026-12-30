"""What the great spells of our mages are worth to an army in the open, as a share of its own gold in soldiers.

    worth("Fog Warriors", 4, 12000)             # Worth(share=0.21, low=0.14, high=0.29): as if the army had 21% more soldiers

Measured against enemies without mages, with armies of 1,000 to 12,000 gold and at most 8 mages who each have the spell scripted and the gems for it.
Outside that the nearest size and number count. The numbers and where they come from: docs/bot/findings.md, "Mages in the open".
"""
from __future__ import annotations

import math
from typing import NamedTuple

SMALLEST, LARGEST, MOST_MAGES = 1000, 12000, 8
MOST = 2.0                                          # no army with more than three times the gold was tried
# ln(1 + share) = first x mages ** second x (gold / 4000) ** -third, and how far the first may be off, as a share of itself (95%).
# A second of 0: the whole field is covered at once, so one mage does it all.
SPELLS = {
    "Howl": (0.163, 0, 0.541, 0.42),
    "Curse of Stones": (0.140, 0, 0.257, 0.69),
    "Fog Warriors": (0.112, 0.535, 0.143, 0.32),
    "Marble Warriors": (0.033, 0.689, 0.256, 0.77),
    "Summon Earth Elemental": (0.061, 0.817, 0.918, 0.37),
    "Horde of Skeletons": (0.066, 0.360, 0.797, 0.41),
    "Flaming Arrows": (0.031, 0.415, 0.075, 0.82),
    "Falling Fires": (0.013, 0.419, 0.124, 2.1),
}


class Worth(NamedTuple):
    share: float
    low: float
    high: float


def worth(spell: str, mages: int, gold: float) -> Worth:
    """What *mages* with this spell add to an army with soldiers for so much *gold*, and the margin. KeyError for a spell that was not measured."""
    first, second, third, off = SPELLS[spell]
    if mages < 1:
        return Worth(0.0, 0.0, 0.0)
    log = first * min(mages, MOST_MAGES) ** second * (min(max(gold, SMALLEST), LARGEST) / 4000) ** -third
    return Worth(*(min(MOST, math.expm1(log * x)) for x in (1, 1 - off, 1 + off)))
