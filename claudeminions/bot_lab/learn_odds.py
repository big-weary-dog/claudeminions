"""Learns the two halves of an odds calculator from recorded games, and judges each by itself and both together.

    lot = recorded(games)                               # attacks on independents, with what the bot had been told
    garrisons_met(f.fight for f in lot)                 # for questions/scouting.py: how garrisons with the same names have looked
    learn(cases, x)                                     # for `KNOWN` in battles/battle_forecast.py: who wins if both armies are known to a man
    judged(cases, x, lot, pool)                         # fights from starts that neither half has learned from

`learn_unit_lessons.py` learns the forecaster `taught` from fights as they were scouted. Here only the true garrison counts, so that doubt about who stands
there cannot get into the curve of the battle.
"""
from __future__ import annotations

import math
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import replace
from functools import lru_cache
from statistics import mean
from typing import NamedTuple

import numpy as np

from ..battles import quick_battle
from ..battles.battle_forecast import taught
from ..battles.unit_lessons import OURS, Lesson, Lessons, traits
from ..bot.questions import attack_odds, garrisons, scouting
from ..dominions import game_tables
from . import learn_unit_lessons
from .part_scores import table

PULL = 5                        # a garrison size learned from so many fights lies half-way between their middle and that of all
KEPT = scouting.PARTS           # garrisons kept for each two names
LEAST = 5                       # fewer than this were left over from an earlier fight
# What a won fight costs by odds against the true garrison, least squares over 12,666 fights won. (Against a scouted one it is .24 and 1.2.)
DEAD, EASE = 0.26, 1.55
MARGINS = 50, 30, 10            # what a scout next door, a scout inside and a spy are off by


class Told(NamedTuple):
    fight: dict
    start: str
    known: scouting.Known


class Judged(NamedTuple):
    """A fight, and what was said of it without having seen it."""
    fight: Told
    won: bool
    men: int
    taught: float               # the chance by today's `taught`
    both: attack_odds.Chance        # scouting and battle, each by itself, put together
    battle: float               # the chance if we had known them to a man
    glimpse: float              # the same forecast fed with the one garrison that scouts make likeliest


def recorded(games: Iterable[dict]) -> list[Told]:
    """Every attack on independents once for which the record says what the bot expected. Old records do not, and are left out."""
    out = {}
    for g in games:
        for f in g["fights"]:
            if f["foe"] <= 4 and f.get("ours") and f.get("theirs") and f.get("seen") and "likely" in f and (k := knew(f)):
                key = table.start(g), f["month"], f["nation"], str(sorted(f["ours"].items())), str(sorted(f["theirs"].items()))
                out.setdefault(key, Told(f, table.start(g), k))
    return list(out.values())


def knew(f: dict) -> scouting.Known | None:
    """What the bot knew. The record has only the middle and the doubt that came of it, but hardly two sets of reports give the same two numbers."""
    names = tuple(f["kinds"])
    if f.get("counted"):
        return scouting.Known(1, 1, 1, names, counted=tuple(sorted(there(f).items()))) if there(f) else None
    if not f["unsure"]:
        return scouting.Known(f["likely"], f["likely"], 1, names, 0)
    fits = [x for x in _sums_up().get((f["likely"], f["unsure"]), ()) if x[3] <= f["seen"] <= x[4]]
    if not fits:
        return None
    low, high, looks, _, _, margin = min(fits, key=lambda x: (-x[5], x[2], x[0]))
    return scouting.Known(low, high, looks, names, margin)


def there(f: dict) -> Counter:
    """Who really stood there, leaders included, horses not."""
    out = Counter()
    for g in table.met(f).truth:
        out[g.kind] += g.count
    return out


@lru_cache(None)
def _sums_up() -> dict[tuple[float, float], list[tuple]]:
    """Middle and doubt -> (low, high, looks, lowest report, highest report, margin), for all reports there can be."""
    out = defaultdict(list)
    for margin in MARGINS:
        for a in range(0, 410, 10):
            for b in range(a, min(410, int(a * 3.2) + 31), 10):
                low, high = garrisons.bounds(max(b, 1), margin)[0], garrisons.bounds(max(a, 1), margin)[1]
                for looks in range(1 if a == b else 2, 16) if low <= high + 0.5 else ():
                    middle, doubt = garrisons.between(low, max(low, high), looks)
                    out[round(middle, 1), round(doubt, 3)].append((low, max(low, high), looks, a, b, margin))
    return out


def garrisons_met(fights: Iterable[dict]) -> list[dict]:
    """The rows of scouting.json, by the names that scouts gave: those are not always the two most common types.

    How big they are is said against all recorded ones, because the bot picks weak lands to attack: that shifts all of them, and not the
    difference between two sorts."""
    lots = defaultdict(dict)
    for f in fights:
        a = table.met(f)
        led, men = Counter({g.kind: g.count for g in a.truth if g.chief}), Counter({g.kind: g.count for g in a.truth if not g.chief})
        if sum((led + men).values()) >= LEAST and men:
            g = scouting.Garrison(tuple(sorted(led.items())), tuple(sorted(men.items())))
            lots[tuple(f["kinds"])][g] = math.log(g.units)
    size = {names: list(lot.values()) for names, lot in lots.items()}
    middle = mean(x for lot in size.values() for x in lot)
    return [{"names": list(names), "met": len(lot),
             "size": round(garrisons.USUAL * math.exp(sum(x - middle for x in size[names]) / (len(lot) + PULL)), 1),
             "garrisons": [g._asdict() for g in typical(list(lot))]} for names, lot in sorted(lots.items())]


def typical(lot: list[scouting.Garrison], many: int = KEPT) -> list[scouting.Garrison]:
    """A few that stand for all: from the one with the fewest gold's worth to a head to the one with the most, evenly."""
    def worth(g):
        return sum(max(1, game_tables.gold(k)) * n for k, n in g.troops) / sum(n for _, n in g.troops)
    lot = sorted(lot, key=lambda g: (round(worth(g), 3), str(g)))
    return [lot[int((i + 0.5) / min(many, len(lot)) * len(lot))] for i in range(min(many, len(lot)))]


def learn(lot: list[learn_unit_lessons.Case], x: np.ndarray) -> Lessons:
    """As `learn_unit_lessons.learn`, but from the true garrisons only."""
    found = [traits(c.ours, c.truth) for c in lot]
    fights = Counter(t for a in found for t in a)
    names = [t for t, n in fights.items() if n >= learn_unit_lessons.FEW]
    at = {t: i for i, t in enumerate(names)}
    rows = np.zeros((len(lot), learn_unit_lessons.BASE + len(names)))
    rows[:, :learn_unit_lessons.BASE] = learn_unit_lessons._base(x, lot)
    for i, some in enumerate(found):
        for t, share in some.items():
            if t in at:
                rows[i, learn_unit_lessons.BASE + at[t]] = share
    pull = np.array([1e-3] * learn_unit_lessons.BASE + [learn_unit_lessons.SHRINK_OURS if t.side == OURS else learn_unit_lessons.SHRINK for t in names])
    w = learn_unit_lessons._ridge(rows, learn_unit_lessons._won(lot), pull / 2)         # `_ridge` counts each fight for half
    blend, curve = learn_unit_lessons.shape(w[:learn_unit_lessons.BASE])
    curve = replace(curve, dead=DEAD, ease=EASE)
    return Lessons({t: Lesson(float(w[learn_unit_lessons.BASE + i]) / curve.steep, fights[t]) for t, i in at.items()},
                   {"blend": blend._asdict(), "curve": curve.__dict__})


def judged(lot: list[learn_unit_lessons.Case], x: learn_unit_lessons.Sums, told: list[Told], pool, most: int = 4000) -> list[Judged]:
    """Both halves and `taught` on up to *most* fights, evenly drawn, each learned without all fights from the same starts."""
    fold = dict(zip((c.start for c in lot), table.Cases([c.start for c in lot]).folds()))
    of = np.array([fold[c.start] for c in lot])
    some = told[::max(1, math.ceil(len(told) / most))]
    jobs = [([c for c, o in zip(lot, of) if o != k], learn_unit_lessons.Sums(x.guess[of != k], x.truth[of != k]),
             garrisons_met(t.fight for t in told if fold.get(t.start) != k), [t for t in some if fold.get(t.start) == k]) for k in sorted(set(of))]
    return [j for part in pool.imap(_judge, jobs) for j in part]


def _judge(job: tuple) -> list[Judged]:
    lot, x, rows, rest = job
    today, known = taught(learn_unit_lessons.learn(lot, x)), taught(learn(lot, x.truth))
    scouting.use(rows)
    out = []
    for t in rest:
        for c in learn_unit_lessons.cases([{"fights": [t.fight], "map": t.start, "seed": 0}]):
            say = lambda by, foe: by.curve.chance(by.odds(c.ours, foe), men=c.men)              # noqa: E731
            both = attack_odds.chance(c.ours, scouting.possible(t.known), c.men, known)
            out.append(Judged(t, c.won, c.men, say(today, c.guess), both, say(known, c.truth), say(known, c.guess)))
    return out


def held(told: Iterable[Told]) -> list[tuple[int, float, bool, bool, bool]]:
    """Scouting alone: for each fight the looks, by how much the middle number missed the truth, and whether that was in the 50% range, in the 90%
    range, and above the middle. Lands that were counted or are known exactly say nothing."""
    out = []
    for t in told:
        truth = sum(there(t.fight).values())
        if t.known.counted or t.known.high - t.known.low < 0.5 or truth < LEAST:
            continue
        below = sum(w for n, w in scouting.sizes(t.known) if n < truth)
        middle = scouting.few(scouting.sizes(t.known), 1)[0]
        out.append((t.known.looks, abs(middle / truth - 1), 0.25 <= below <= 0.75, 0.05 <= below <= 0.95, below > 0.5))
    return out
