"""What a search for magic sites can still bring in a land, in gems a month."""
from __future__ import annotations

from collections import Counter
from functools import lru_cache

from ...dominions import game_tables
from ...dominions.game_tables import PATHS

A_LAND = 0.27           # sites of one path that a land has, with those nobody has found: counted in ten games, see docs/bot/findings.md
DEEPEST = 4             # a mage of this level finds every site of his path


@lru_cache(None)
def shares(path: str) -> dict[int, tuple[float, float]]:
    """level -> (the part of this path's hidden sites that have it, the gems that one of them gives). Sites of level 0 are seen by everybody."""
    sites, number = [], 1
    while True:
        try:
            sites.append(game_tables.site(number))
        except game_tables.DataError:
            break
        number += 1
    count, gems = Counter(), Counter()
    for s in sites:
        if s.path == path and 0 < s.level <= DEEPEST:
            count[s.level] += 1
            gems[s.level] += sum(s.gems.values())
    return {n: (count[n] / count.total(), gems[n] / count[n]) for n in count}


@lru_cache(None)
def gems(path: str, seen: int, level: int) -> float:
    """What a mage of this *level* finds on average where the path has been searched up to the level *seen*."""
    return A_LAND * sum(share * each for n, (share, each) in shares(path).items() if seen < n <= level)


def paths(levels: dict[str, int]) -> dict[str, int]:
    """The paths that find sites with gems: nobody finds one with a priest's magic."""
    return {p: min(n, DEEPEST) for p, n in levels.items() if n > 0 and p in PATHS and p != "holy"}
