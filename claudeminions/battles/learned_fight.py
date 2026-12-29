"""Who wins and what a won fight costs, learned from fights that the game fought: random armies against random garrisons, never the attacks
that a bot chose.

    LEARNED.fight(ours, theirs)         # Said(win=0.71, dead=0.24)

A few small nets read the numbers of `fight_traits.py`, and their verdicts are averaged. scripts/learn_fights.py teaches them and says how far
off they are; here is only the sum that uses what they learned, so nobody needs a library for learning to play.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import NamedTuple

import numpy as np

from . import fight_traits, quick_battle

FILE = Path(__file__).parent / "learned" / "fights.npz"
FAR = 4.0                       # no number counts as further from the usual than so many times its spread


SURE = 0.001                    # nothing is said to be surer than this


class Said(NamedTuple):
    win: float                  # the chance that we win
    dead: float                 # the share of our gold that dies if we do


class Outdated(Exception):
    """The nets were taught with other numbers than fight_traits.py gives today."""


@dataclass(frozen=True)
class LearnedFight:
    file: Path = FILE

    @cached_property
    def _nets(self) -> tuple[np.ndarray, np.ndarray, list[tuple[np.ndarray, np.ndarray]]]:
        with np.load(self.file) as d:
            if tuple(d["names"]) != fight_traits.NAMES:
                raise Outdated(f"{self.file.name} was taught with other numbers than fight_traits.py gives. Run scripts/learn_fights.py.")
            layers = [(d[f"weights{i}"].astype(np.float32), d[f"bias{i}"].astype(np.float32)[:, None, :]) for i in range(int(d["layers"]))]
            return d["middle"], d["spread"], layers

    def read(self, rows: Sequence[Sequence[float]]) -> np.ndarray:
        """For each fight, given as `fight_traits.numbers`, the two answers of `Said`."""
        middle, spread, layers = self._nets
        x = np.clip((np.asarray(rows, np.float32) - middle) / spread, -FAR, FAR)[None]
        for i, (weights, bias) in enumerate(layers):
            x = x @ weights + bias                                      # one sheet for each net
            x = _rises(x) if i + 1 == len(layers) else x * _rises(x)
        out = x.mean(0)
        out[:, 0] = np.clip(out[:, 0], SURE, 1 - SURE)
        return out

    def fights(self, ours: quick_battle.Force, lot: Sequence[quick_battle.Force], ground: quick_battle.Ground = quick_battle.GROUND) -> list[Said]:
        """Against each of these garrisons. With nobody to fight we win, and with no soldiers we do not."""
        rows = [fight_traits.numbers(ours, theirs, ground) for theirs in lot]
        said = iter(self.read([r for r in rows if r]).tolist()) if any(rows) else iter(())
        nobody = Said(1 - SURE, 0.0) if any(not g.chief and g.count > 0 for g in ours) else Said(SURE, 1.0)
        return [Said(*next(said)) if r else nobody for r in rows]

    def fight(self, ours: quick_battle.Force, theirs: quick_battle.Force, ground: quick_battle.Ground = quick_battle.GROUND) -> Said:
        return self.fights(ours, [theirs], ground)[0]


def _rises(x: np.ndarray) -> np.ndarray:
    return 1 / (1 + np.exp(-np.clip(x, -30, 30)))


LEARNED = LearnedFight()
