"""Who may stand in a land that nobody has looked at, and how likely do we win against whoever that is?

Independent garrisons differ a lot, in number and in kind. The chance to win such a land is the average of the chances against all that could
stand there, which is not the chance against the average one: the surer we are of beating the average, the more the strong ones pull it down.
unseen.json holds 12 garrisons as recorded games met them, chosen so that their average is that of thousands, and says where
they came from. Terrain is left out: no record says where each was met.
"""
from __future__ import annotations

import json
from collections import Counter
from dataclasses import asdict, dataclass
from functools import lru_cache
from pathlib import Path

from ...battles.battle_forecast import MEN, Curve
from ...dominions import game_tables
from . import fight_outcome, unit_strength

TABLE = Path(__file__).parents[2] / "battles" / "learned" / "unscouted_lands.json"
SURE = 1e-6                     # so near to certain is no number of odds: the curve cannot be turned round there


@lru_cache(None)
def garrisons() -> tuple[tuple[tuple[int, ...], tuple[tuple[int, int], ...]], ...]:
    """The commanders and the soldiers of each, all equally likely."""
    return tuple((tuple(g["chiefs"]), tuple(map(tuple, g["troops"]))) for g in json.loads(TABLE.read_text("utf-8"))["garrisons"])


def foes(land: int, throne: bool, mage_fear: float, beaten: float | None = None) -> list[fight_outcome.Foe]:
    """Whoever may stand in *land*, each as likely as the next, reckoned as `fights.Foe.of` reckons those that scouts have counted.
    *beaten* is the health of an army of ours that they beat: nobody there is weaker than that."""
    out = []
    for chiefs, troops in garrisons():
        kinds = Counter({k: n for k, n in troops if not game_tables.kind(k).mage})
        men = sum(n for _, n in troops)
        plain = might = sum(unit_strength.mounted(k) * n for k, n in troops) + sum(unit_strength.mounted(k) for k in chiefs)
        might = max(might, (beaten or 0) * unit_strength.PER_HEALTH) * (fight_outcome.THRONE_GUARD if throne else 1)
        if any(game_tables.kind(k).mage for k in chiefs):
            might *= mage_fear
        units = men + len(chiefs)
        out.append(fight_outcome.Foe(land, units, might, men * might / plain, {k: n / sum(kinds.values()) for k, n in kinds.items()}))
    return out


@dataclass(frozen=True)
class Spread(Curve):
    """A curve for a fight against one of several: *among* says what the odds against each are, as a multiple of the odds we state."""
    among: tuple[float, ...] = (1.0,)
    units: float = 0                # how many stand there on average

    def fought(self, odds: float, nation: bool, men: float) -> list[tuple[float, float]]:
        """The chance against each, and the odds against each. In one go, because a month asks this tens of thousands of times."""
        here = odds * (self.nations if nation else 1) * (max(men, 1) / MEN) ** self.few
        if here <= 0:
            return [(0.0, 0.0)] * len(self.among)
        base = (self.even / here) ** self.steep
        return [(1 / (1 + base * x ** -self.steep), odds * x) for x in self.among]

    def chance(self, odds: float, nation: bool = False, men: float = MEN) -> float:
        return sum(p for p, _ in self.fought(odds, nation, men)) / len(self.among)

    def losses(self, odds: float, nation: bool = False, men: float = MEN) -> float:
        return sum(p * Curve.toll(self, x, men) + (1 - p) * self.wreck(x) for p, x in self.fought(odds, nation, men)) / len(self.among)

    def toll(self, odds: float, men: float = MEN) -> float:
        """The dead of a fight we win, where the fights we are likelier to win count for more."""
        won = self.fought(odds, False, men)
        return sum(p * Curve.toll(self, x, men) for p, x in won) / max(SURE, sum(p for p, _ in won))


def averaged(curve: Curve, odds: list[float], units: float, men: float) -> tuple[float, Spread]:
    """The odds against one known enemy that would be won as often as these are on average, and the curve that goes with them."""
    p = min(1 - SURE, max(SURE, sum(curve.chance(x, men=men) for x in odds) / len(odds)))
    scale = (max(men, 1) / MEN) ** curve.few
    same = curve.even / scale * (p / (1 - p)) ** (1 / curve.steep)
    return same, Spread(**asdict(curve), among=tuple(max(SURE, x / same) for x in odds), units=units)
