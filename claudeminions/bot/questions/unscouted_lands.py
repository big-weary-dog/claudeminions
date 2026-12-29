"""Who may stand in a land that nobody has looked at, and how likely do we win against whoever that is?

Independent garrisons differ a lot, in number and in kind. The chance to win such a land is the average of the chances against all that could
stand there, which is not the chance against the average one: the surer we are of beating the average, the more the strong ones pull it down.
unseen.json holds 12 garrisons as recorded games met them, chosen so that their average is that of thousands, and says where
they came from. Terrain is left out: no record says where each was met.
"""
from __future__ import annotations

import json
from collections import Counter
from functools import lru_cache
from pathlib import Path

from ...dominions import game_tables
from . import fight_outcome, unit_strength

TABLE = Path(__file__).parents[2] / "battles" / "learned" / "unscouted_lands.json"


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
