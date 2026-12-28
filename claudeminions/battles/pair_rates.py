"""How fast two kinds of soldiers wear each other down while the ranks behind them fill every gap: what army_battle.py goes by.

    t = pair_rates(fighter(40), fighter(18))
    t[RESTED, 2, 0]                         # a square of each, first round: [falls, wounds, health lost] a man, for the first and for the second

Played with the rules of square_matchup.py, only that whoever falls is replaced at once, so the front never empties. Who steps in is rested as long as
others stood behind, else he has fought since the start: that is counted apart for each side, and the army fight mixes the two.
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np

from .fighter import Fighter
from .square_matchup import _Fight

ROUNDS = 12                                     # counted; later rounds are like the last
CROWDS = (8, 1), (3, 1), (1, 1), (1, 3), (1, 8)     # squares of the first and of the second
RESTED, FIRST_TIRED, SECOND_TIRED = range(3)    # who fills the gaps
GAMES = 60                                      # how often each is played, and half as often at 8 to 1
FALLS, WOUNDS, HEALTH = range(3)


def health(one: Fighter) -> float:
    """What has to go before he is gone for good, with his mount, his lives to spare and his second shape."""
    return sum(b.health for b in one.bodies) * (1 + one.lives) + (health(one.second) if one.second else 0)


class _Front(_Fight):
    """Two sides that never empty. Counts by side and round what they lose."""

    def __init__(self, one: Fighter, two: Fighter, many: tuple[int, int], games: int, tired: int):
        super().__init__(one, two, many, games)
        self.count = np.zeros((ROUNDS, 2, 3))
        self.now, self.tired_side, self.health = 0, tired - 1, (health(one), health(two))
        self.tiring = [np.array([b.tiring for b in f.bodies] + [0.0] * (s.width - len(f.bodies))) for s, f in zip(self.sides, (one, two))]

    def wear(self) -> np.ndarray:
        everywhere = np.arange(self.games)
        for self.now in range(ROUNDS):
            for who in (self.now % 2, 1 - self.now % 2):
                self._turn(who, everywhere)
            for side, other in (self.sides, self.sides[::-1]):
                self._breathe(side, other)
                self._pass(side)
        return self.count / self.games / np.array([s.many for s in self.sides])[None, :, None]

    def _wound(self, side, g, man, j, much, cause) -> None:
        k, real = self.sides.index(side), much > 0
        if real.any():
            self.count[self.now, k, WOUNDS] += real.sum()
            self.count[self.now, k, HEALTH] += np.minimum(much, np.maximum(side.left[g, man, j], 0))[real].sum() / self.health[k]
        super()._wound(side, g, man, j, much, cause)

    def _fall(self, side, g, man, j) -> None:
        super()._fall(side, g, man, j)
        gone = ~side.up[g, man]
        if not gone.any():
            return
        k = self.sides.index(side)
        a, m = np.unique(np.stack([g[gone], man[gone]]), axis=1)
        self.count[self.now, k, FALLS] += len(a)
        side.up[a, m], side.fresh[a, m], side.raging[a, m] = True, False, False
        side.shape[a, m] = side.lost_lives[a, m] = 0
        side.left[a, m] = side.health[:side.width]
        side.dose[a, m] = side.press[a, m] = 0
        side.tired[a, m] = np.minimum(99, self.tiring[k] * self.now) if k == self.tired_side else 0
        side.shield[a, m] = 1


@lru_cache(20_000)
def pair_rates(one: Fighter, two: Fighter) -> np.ndarray:
    """[who fills the gaps, crowd, round, side that loses, (falls, wounds, health)] for one man in the front of that side."""
    return np.array([[_Front(one, two, (x * one.fits, y * two.fits), GAMES if max(x, y) < 8 else GAMES // 2, tired).wear() for x, y in CROWDS]
                     for tired in (RESTED, FIRST_TIRED, SECOND_TIRED)])
