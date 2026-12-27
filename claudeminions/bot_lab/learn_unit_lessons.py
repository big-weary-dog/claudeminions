"""Learns from recorded attacks what `unit_lessons.py` knows, and says honestly what that is worth.

    lot = cases(scores.read(folder).games)          # every attack on independents once, also if several bots made the same one
    x = sums(lot, pool)                             # the two numbers of `Forecast.parts`, for scouted and for true armies
    learn(lot, x).write()                           # the table, the blend and the curve
    held_out(lot, x, folds, pool)                   # odds and chances for fights that the table they come from has not seen

It is one fit by likelihood. A chance comes from both sides added up, the fight played through, the number of our men, and a number for each
type of soldier. The numbers of the types are pulled to 0, so that few fights move them little. Each fight is learned from twice, with half the
weight: once as we scouted it and once as it was. The types have the same numbers in both.
"""
from __future__ import annotations

import math
from collections import Counter
from collections.abc import Iterable
from dataclasses import replace
from typing import NamedTuple

import numpy as np

from ..battles import quick_battle
from ..battles.battle_forecast import MEN, RAW, Curve, Forecast, taught
from ..battles.unit_lessons import OURS, Lesson, Lessons, traits
from .part_scores import table

SHRINK_OURS, SHRINK = 2.0, 0.7              # how hard types are pulled to 0. Ours harder, because a nation that nobody has seen gains nothing from them
BASE = 4                                    # a constant, added up, played through, men
FEW = 3                                     # a type in fewer fights than this is left out
# The bot's dials compare odds with fixed numbers. So odds keep their scale: how fast they grow, and what odds of 1 with `MEN` soldiers mean.
ADDED = 0.72
AT_ONE = 0.736


class Case(NamedTuple):
    ours: quick_battle.Force
    truth: quick_battle.Force
    guess: quick_battle.Force
    men: int
    won: bool
    start: str                              # map and seed: the same garrisons stand in all games from one start
    nation: int


class Sums(NamedTuple):
    guess: np.ndarray                       # for each case what `Forecast.parts` says
    truth: np.ndarray


def cases(games: Iterable[dict], nations: bool = False) -> list[Case]:
    """Attacks on independents, or on other nations, where our army, the scouted and the true garrison were all written down."""
    out = {}
    for g in games:
        for f in g["fights"]:
            if (f["foe"] > 4) != nations or not f["ours"] or not f["theirs"]:
                continue
            a = table.met(f)
            men = round(quick_battle.men(a.ours))
            if a.truth and a.guess and men:
                key = table.start(g), f["month"], f["nation"], str(sorted(f["ours"].items())), str(sorted(f["theirs"].items()))
                out[key] = Case(a.ours, a.truth, a.guess, men, bool(f["won"]), table.start(g), f["nation"])
    return list(out.values())


def sums(lot: list[Case], pool) -> Sums:
    rows = np.array(pool.map(_sums, lot, 50))
    return Sums(rows[:, :2], rows[:, 2:])


def _sums(c: Case) -> tuple[float, ...]:
    return *RAW.parts(c.ours, c.guess), *RAW.parts(c.ours, c.truth)


def _base(x: np.ndarray, lot: list[Case]) -> np.ndarray:
    return np.column_stack([np.ones(len(lot)), x, np.log([c.men / MEN for c in lot])])


def _won(lot: list[Case]) -> np.ndarray:
    return np.array([c.won for c in lot], float)


def learn(lot: list[Case], x: Sums) -> Lessons:
    """What an attack on a nation is worth is not in here: `against_nations` finds that afterwards."""
    said, true = ([traits(c.ours, side) for c, side in zip(lot, sides)] for sides in ((c.guess for c in lot), (c.truth for c in lot)))
    fights = Counter(t for a, b in zip(said, true) for t in a.keys() | b.keys())
    names = [t for t, n in fights.items() if n >= FEW]
    at, n = {t: i for i, t in enumerate(names)}, len(lot)
    rows = np.zeros((2 * n, 2 * BASE + len(names)))                         # the scouted fights above, the true ones below
    rows[:n, :BASE], rows[n:, BASE:2 * BASE] = _base(x.guess, lot), _base(x.truth, lot)
    for i, found in enumerate(said + true):
        for t, share in found.items():
            if t in at:
                rows[i, 2 * BASE + at[t]] = share
    pull = np.array([1e-3] * 2 * BASE + [SHRINK_OURS if t.side == OURS else SHRINK for t in names])
    w = _ridge(rows, np.tile(_won(lot), 2), pull)
    blend, curve = shape(w[:BASE])
    return Lessons({t: Lesson(float(w[2 * BASE + i]) / curve.steep, fights[t]) for t, i in at.items()}, {"blend": blend._asdict(), "curve": curve.__dict__})


def _ridge(rows: np.ndarray, y: np.ndarray, pull: np.ndarray) -> np.ndarray:
    w = np.zeros(rows.shape[1])
    for _ in range(9):
        p = 1 / (1 + np.exp(-np.clip(rows @ w, -30, 30)))
        slope = (rows * (0.5 * p * (1 - p))[:, None]).T @ rows
        w += np.linalg.solve(slope + np.diag(pull), rows.T @ (0.5 * (y - p)) - pull * w)
    return w


def shape(w: np.ndarray) -> tuple[quick_battle.Blend, Curve]:
    """The same four weights, said as a blend and a curve."""
    one, added, edge, men = map(float, w)
    steep = added / ADDED
    even = (1 / AT_ONE - 1) ** (1 / steep)
    return quick_battle.Blend(ADDED, round(edge / steep, 3), round(one / steep + math.log(even), 3)), Curve(round(even, 3), round(steep, 3), round(men / steep, 3))


def plain(lot: list[Case], x: Sums) -> Forecast:
    """The rules alone, with the blend and the curve that suit these fights."""
    blend, curve = shape(table.fit(_base(x.guess, lot), _won(lot)))
    return Forecast(blend=blend, curve=curve)


def foretold(f: Forecast, lot: list[Case], x: np.ndarray) -> np.ndarray:
    """The odds of each scouted fight, from numbers that were worked out before."""
    return np.array([f.weigh(added, edge, c.ours, c.guess) for c, (added, edge) in zip(lot, x)])


def chances(curve: Curve, odds: np.ndarray, lot: list[Case], nation: bool = False) -> np.ndarray:
    return np.array([curve.chance(o, nation, c.men) for o, c in zip(odds, lot)])


def held_out(lot: list[Case], x: Sums, folds: np.ndarray, pool) -> dict[str, np.ndarray]:
    """For each fight its odds and its chance, by the rules alone and by what was learned, from other folds only."""
    jobs = [([c for c, o in zip(lot, folds != k) if o], Sums(x.guess[folds != k], x.truth[folds != k]),
             [c for c, o in zip(lot, folds == k) if o], x.guess[folds == k]) for k in sorted(set(folds))]
    out = {name: np.zeros((2, len(lot))) for name in ("raw", "taught")}
    for k, got in zip(sorted(set(folds)), pool.imap(_judge, jobs)):
        for name, p in got.items():
            out[name][:, folds == k] = p
    return out


def _judge(job: tuple) -> dict[str, np.ndarray]:
    lot, x, rest, seen = job
    out = {}
    for name, f in (("raw", plain(lot, x)), ("taught", taught(learn(lot, x)))):
        odds = foretold(f, rest, seen)
        out[name] = np.array([odds, chances(f.curve, odds, rest)])
    return out


def against_nations(f: Forecast, lot: list[Case], x: Sums) -> float:
    """What the same odds are worth against a nation: the one factor that makes the recorded results likeliest."""
    y, odds, tries = _won(lot), foretold(f, lot, x.guess), np.exp(np.linspace(math.log(0.05), math.log(2), 75))

    def likely(factor: float) -> float:
        p = chances(replace(f.curve, nations=factor), odds, lot, nation=True).clip(1e-6, 1 - 1e-6)
        return float((y * np.log(p) + (1 - y) * np.log(1 - p)).sum())
    return round(float(max(tries, key=likely)), 2)
