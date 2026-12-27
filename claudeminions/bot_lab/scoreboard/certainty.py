"""A measure as a ratio of sums over cases, how sure it is, and how it changed. One start (a map and its seed) is one independent case,
because every nation in a game shares its luck.
"""
from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Iterable
from statistics import stdev
from typing import NamedTuple

FEW_STARTS = 5              # below this two standard errors are mostly guesswork (the same bar as `compare_versions.SETTLE`)


class Ob(NamedTuple):
    """One thing that was counted. A value is the sum of *top* over the sum of *bottom*; the rest says what it can be split by."""
    start: str
    top: float
    bottom: float = 1.0
    nation: int = 0
    month: int = 0
    size: int = 0               # soldiers in the party
    foe: str = ""


class Found(NamedTuple):
    value: float | None
    margin: float | None = None     # two standard errors
    starts: int = 0
    cases: float = 0.0              # the sum of the bottoms


def _sums(obs: Iterable[Ob]) -> dict[str, list[float]]:
    out: dict[str, list[float]] = defaultdict(lambda: [0.0, 0.0])
    for o in obs:
        out[o.start][0] += o.top
        out[o.start][1] += o.bottom
    return out


def _pull(sums: dict[str, list[float]], starts: list[str]) -> tuple[float | None, list[float]]:
    """The value over these starts, and how far each start pulls it (the usual way to get the error of a ratio from clusters)."""
    top, bottom = sum(sums[s][0] for s in starts), sum(sums[s][1] for s in starts)
    if not bottom:
        return None, []
    value = top / bottom
    return value, [(sums[s][0] - value * sums[s][1]) * len(starts) / bottom for s in starts]


def _two_errors(pulls: list[float]) -> float | None:
    return 2 * stdev(pulls) / math.sqrt(len(pulls)) if len(pulls) >= FEW_STARTS else None


def found(obs: Iterable[Ob]) -> Found:
    sums = _sums(obs)
    starts = sorted(sums)
    value, pulls = _pull(sums, starts)
    return Found(value, _two_errors(pulls) if value is not None else None, len(starts), sum(b for _, b in sums.values()))


def change(now: Iterable[Ob], then: Iterable[Ob]) -> tuple[float | None, float | None]:
    """Now less then, and two standard errors of that difference, on the starts that both runs played. Paired start by start, so that
    what the map and its first turn did cancels out."""
    a, b = _sums(now), _sums(then)
    both = sorted(s for s in set(a) & set(b) if a[s][1] and b[s][1])
    one, two = _pull(a, both), _pull(b, both)
    if one[0] is None or two[0] is None:
        return None, None
    return one[0] - two[0], _two_errors([x - y for x, y in zip(one[1], two[1])])


def split(obs: Iterable[Ob], by) -> dict:
    """The observations in groups, by *by* of each."""
    out = defaultdict(list)
    for o in obs:
        out[by(o)].append(o)
    return dict(out)
