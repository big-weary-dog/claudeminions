"""What the war plan takes into account besides the worth of each land: small rules, each with a switch in `Dials`.

    together(near, steps)           # `mates`: which parties of one place may go together without the strongest of them
    promised(worth, months, dials)  # `promise`: marches to a later attack often end somewhere else
    careful(plays, turn, dials)     # `early`: in the first months only attacks that are likely to be won
"""
from __future__ import annotations


def together(near: list[int], steps: list[int]) -> set[tuple[int, ...]]:
    """Neighbours in strength among those who stand at the meeting place already, strongest first. The plan itself always
    starts from the strongest, so that the second and third could not join while the first goes elsewhere."""
    here = [i for i in near if steps[i] == 0]
    return {tuple(here[a:b]) for a in range(1, len(here)) for b in range(a + 2, len(here) + 1)}


def promised(worth: float, months: int, dials) -> float:
    """Of 352 marches to a later attack, 244 attacked the land they were for."""
    return worth * dials.promise if months else worth


def careful(plays: list, turn: int, dials) -> list:
    """Without the attacks due up to month `early` that are not likely to be won (`Play.sure`). Of 236 such attacks in the
    first three months, two in five were won, and hardly any had a better land next door: soldiers wait for the next recruits."""
    return [p for p in plays if p.sure or turn + p.months > dials.early]
