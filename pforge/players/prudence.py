"""What the war plan takes into account besides the worth of each land: small rules, each with a switch in `Dials`.

    careful(plays, turn, dials)     # `early`: in the first months only attacks that are likely to be won
"""
from __future__ import annotations


def careful(plays: list, turn: int, dials) -> list:
    """Without the attacks due up to month `early` that are not likely to be won (`Play.sure`). Of 236 such attacks in the
    first three months, two in five were won, and hardly any had a better land next door: soldiers wait for the next recruits."""
    return [p for p in plays if p.sure or turn + p.months > dials.early]
