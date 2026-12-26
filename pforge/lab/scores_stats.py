"""Scores and how far to trust them: cases that share their luck are drawn together, and odds are held out from what they are judged on."""
from __future__ import annotations

import math
import random
import zlib
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

import numpy as np

BANDS = (0, 0.1, 0.3, 0.7, 0.9, 1)
TWO_THIRDS = 0.6, 0.72          # what "about two in three" means
SURE = 0.9                      # from here on a fight is called one-sided
FOLDS = 8
DRAWS = 200                     # how often the cases are drawn again to see how far luck carries a score


@dataclass
class Row:
    part: str
    measure: str
    score: float
    baseline: float | None = None
    target: float | None = None
    cases: int = 0
    unsure: float = 0.0             # two standard errors
    form: str = "{:.0%}"
    up: bool = True                 # whether more is better
    ours: bool = True               # whether the target is our own proposal
    fitted: bool = False            # whether something in it was fitted to these very cases
    note: str = ""
    draws: list[float] = field(default_factory=list, repr=False)
    cast: int = 0                   # the same number means the same groups, drawn alike

    @property
    def key(self) -> str:
        return f"{self.part}: {self.measure}"

    @property
    def short(self) -> bool:
        """Whether it clearly misses its target."""
        return self.target is not None and (self.target - self.score) * (1 if self.up else -1) > self.unsure


def _wide(groups: int) -> float:
    """Two standard errors, wider for a handful of groups: with three games the usual two would promise far too much."""
    if groups < 3:
        return math.nan
    t = {1: 12.7, 2: 4.3, 3: 3.18, 4: 2.78, 5: 2.57, 6: 2.45, 7: 2.36, 8: 2.31, 9: 2.26}.get(groups - 1, 1.96 + 2.6 / (groups - 1))
    return t * math.sqrt(groups / (groups - 1))


class Cases:
    """Cases that belong together in *groups* are drawn together, because two fights of one game share their luck."""

    def __init__(self, groups: Iterable):
        names = [str(g) for g in groups]
        self.names = sorted(set(names))
        place = {n: i for i, n in enumerate(self.names)}
        self.group = np.array([place[n] for n in names], int)
        self.cast = zlib.crc32("\n".join(self.names).encode())
        k = len(self.names)
        self.often = np.random.default_rng(self.cast).multinomial(k, np.full(k, 1 / k), DRAWS).astype(float) if k else np.zeros((0, 0))

    def __len__(self) -> int:
        return len(self.group)

    def folds(self) -> np.ndarray:
        order = list(range(len(self.names)))
        random.Random(1).shuffle(order)
        fold = np.empty(len(order), int)
        fold[order] = np.arange(len(order)) % FOLDS
        return fold[self.group]

    def row(self, part: str, measure: str, stat: Callable[[np.ndarray], float], base: Callable[[np.ndarray], float] | float | None = None,
            target: float | None = None, cases: int | None = None, among: np.ndarray | None = None, **more) -> Row | None:
        """*stat* gets a weight for each case. *among* says which cases it looks at at all."""
        among = np.ones(len(self), bool) if among is None else among
        if not among.any():
            return None
        whole = among.astype(float)
        with np.errstate(invalid="ignore", divide="ignore"):
            draws = [float(stat(whole * w[self.group])) for w in self.often]
            score, low = float(stat(whole)), float(base(whole)) if callable(base) else base
        good = [d for d in draws if math.isfinite(d)]
        groups = len(set(self.group[among]))
        unsure = _wide(groups) * float(np.std(good)) if len(good) > 1 else math.nan
        return Row(part, measure, score, low, target, int(among.sum()) if cases is None else cases, unsure, draws=[round(d, 5) for d in draws],
                   cast=self.cast, **more)


def average(x) -> Callable[[np.ndarray], float]:
    x = np.asarray(x, float)
    return lambda w: (w * x).sum() / w.sum()


def ratio(top, bottom) -> Callable[[np.ndarray], float]:
    a, b = np.asarray(top, float), np.asarray(bottom, float)
    return lambda w: (w * a).sum() / (w * b).sum()


def skill(p, y, base) -> Callable[[np.ndarray], float]:
    """How much smaller the squared miss is than that of always saying the average: 1 is perfect, 0 is no use, below 0 is harm."""
    miss, other = (np.asarray(p) - y) ** 2, (np.asarray(base) - y) ** 2
    return lambda w: 1 - (w * miss).sum() / (w * other).sum()


def likelihood(p, y) -> Callable[[np.ndarray], float]:
    p = np.clip(p, 0.01, 0.99)
    return average(y * np.log(p) + (1 - y) * np.log(1 - p))


def _band(p: np.ndarray) -> np.ndarray:
    return np.clip(np.searchsorted(BANDS, p, "right") - 1, 0, len(BANDS) - 2)


def gap(p, y) -> Callable[[np.ndarray], float]:
    """How far the odds said are from the share won, averaged over the bands."""
    b, miss = _band(np.asarray(p)), np.asarray(p) - y
    return lambda w: sum(abs((w * miss)[b == i].sum()) for i in range(len(BANDS) - 1)) / w.sum()


def bands(p, y) -> list[dict]:
    """How often those with such odds really won, and last of all what "about two in three" looks like."""
    b, p, y = _band(np.asarray(p)), np.asarray(p), np.asarray(y)
    low, high = TWO_THIRDS
    some = [(BANDS[i], BANDS[i + 1], b == i) for i in range(len(BANDS) - 1)] + [(low, high, (p >= low) & (p < high))]
    return [{"from": a, "to": z, "fights": int(of.sum()), "said": float(p[of].mean()), "won": float(y[of].mean())} for a, z, of in some if of.any()]


def fit(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Weights that turn the columns of *x* into the odds of winning, by likelihood."""
    w = np.zeros(x.shape[1])
    for _ in range(25):
        p = 1 / (1 + np.exp(-np.clip(x @ w, -30, 30)))
        w += np.linalg.solve((x * (p * (1 - p))[:, None]).T @ x + 1e-3 * np.eye(len(w)), x.T @ (y - p) - 1e-3 * w)
    return w


def held_out(columns: list[np.ndarray], y: np.ndarray, fold: np.ndarray) -> np.ndarray:
    """For each case, the odds by weights that were fitted without its fold. No columns: the average of the others."""
    x, p = np.column_stack([np.ones(len(y)), *columns]), np.full(len(y), float(np.mean(y)) if len(y) else 0.0)
    for k in set(fold):
        out = fold == k
        if not out.all():
            p[out] = 1 / (1 + np.exp(-np.clip(x[out] @ fit(x[~out], y[~out]), -30, 30)))
    return p
