"""Learns `KNOWN` and `TAUGHT` anew from staged fights, on top of what recorded attacks had taught them.

    lot = read(path)                        # staged fights of armies as the bot draws them up
    held_out(lot, KNOWN)                    # the chance of each fight, from a table that has not seen it
    learn(lot, KNOWN).write(path)           # the table, the blend and the curve that take its place

A chance comes from both sides added up, the fight played through, the number of our men, what the old table says, and a new number for each type.
The new numbers are pulled to 0, so a type with few fights keeps nearly its old one. `KNOWN` learns from the true garrisons of all fights. `TAUGHT`
learns from the scouts' reports, and only from fights drawn evenly by what it says itself: fights drawn by the true garrison hide how well a report tells
strong from weak. What an attack costs is learned after that, by the new odds and the size of the army.

It starts from the tables that are there, so running it twice on the same fights counts them twice. scripts/learn_unit_lessons.py and scripts/learn_odds.py start
them anew from recorded attacks, without staged fights: run this after them.
"""
from __future__ import annotations

import json
import math
from collections import Counter
from dataclasses import replace
from itertools import product
from pathlib import Path
from typing import NamedTuple

import numpy as np

from ..battles import quick_battle
from ..battles.battle_forecast import MEN, RAW, Curve, Forecast
from ..battles.unit_lessons import Lesson, Lessons, traits
from .army_drills import Army, Garrison
from .learn_unit_lessons import BASE, FEW, _ridge, shape

PULL = 5.0                      # how hard the new numbers are pulled to 0. From 2 to 12 the forecast of unseen fights is nearly the same
FOLDS = 10
MOST = 0.5                      # no fight that we win is taken to cost a greater share


class Fight(NamedTuple):
    ours: quick_battle.Force
    theirs: quick_battle.Force  # who stood there, or what the scouts said of them
    won: bool
    lost: float                 # the share of our soldiers' gold that died
    pair: str                   # the same soldiers against the same garrison have the same


def read(path: Path, told: bool = False) -> list[Fight]:
    """Rows as `{"army", "foe", "told", "won", "lost", "drawn by"}`. With *told* only fights drawn by the scouts' reports, and against those."""
    out = []
    for r in json.loads(Path(path).read_text("utf-8")):
        army, foe = Army.read("", r["army"]), Garrison.read(r["foe"])
        ours = quick_battle.drawn(sum((Counter({s.kind: s.count}) for s in army.squads), Counter()), Counter(army.leaders))
        if told and r["drawn by"] != "report":
            continue
        there = r["told"] if told else [*((k, n, False) for k, n in foe.troops), *((k, n, True) for k, n in Counter(foe.chiefs).items())]
        theirs = [(quick_battle.chief if chief else quick_battle.wild)(k, n) for k, n, chief in there]
        out.append(Fight(ours, theirs, bool(r["won"]), min(1.0, r["lost"]), f"{r['army']} against {r['foe']}"))
    return out


def left_out(path: Path) -> str:
    """What somebody must know who is about to put a table from recorded attacks alone in the place of this one."""
    if "staged fights" not in Lessons.read(path).about["made from"]:
        return ""
    return f"WARNING: {Path(path).name} had learned from staged fights as well, and this one has not. Now run scripts/learn_staged_fights.py FIGHTS --write."


def learn(lot: list[Fight], old: Forecast) -> Lessons:
    return _learn(lot, _base(lot, old), old)


def held_out(lot: list[Fight], old: Forecast) -> list[tuple[float, float]]:
    """The chance and the share lost of each fight, learned from the others. A pair is never on both sides."""
    base, folds = _base(lot, old), {p: i % FOLDS for i, p in enumerate(sorted({f.pair for f in lot}))}
    at, out = np.array([folds[f.pair] for f in lot]), [(0.0, 0.0)] * len(lot)
    for k in range(FOLDS):
        lessons = _learn([f for f, a in zip(lot, at) if a != k], base[at != k], old)
        new = replace(old, lessons=lessons, blend=quick_battle.Blend(**lessons.about["blend"]), curve=Curve(**lessons.about["curve"]))
        for i in np.flatnonzero(at == k):
            men = quick_battle.men(lot[i].ours)
            odds = new.weigh(base[i, 1], base[i, 2], lot[i].ours, lot[i].theirs)
            out[i] = new.curve.chance(odds, men=men), new.curve.losses(odds, men=men)
    return out


def _base(lot: list[Fight], old: Forecast) -> np.ndarray:
    return np.array([(1.0, *RAW.parts(f.ours, f.theirs), math.log(quick_battle.men(f.ours) / MEN), old.lessons(f.ours, f.theirs)) for f in lot])


def _learn(lot: list[Fight], base: np.ndarray, old: Forecast) -> Lessons:
    found = [traits(f.ours, f.theirs) for f in lot]
    fights = Counter(t for a in found for t in a)
    at = {t: i for i, t in enumerate(t for t, n in fights.items() if n >= FEW)}
    types = np.zeros((len(lot), len(at)))
    for i, some in enumerate(found):
        for t, share in some.items():
            if t in at:
                types[i, at[t]] = share
    rows, won = np.hstack([base, types]), np.array([f.won for f in lot], float)
    w = _ridge(rows, won, np.array([1e-3] * (BASE + 1) + [PULL] * len(at)) / 2)                 # `_ridge` counts each fight for half
    blend, curve = shape(w[:BASE])
    nations = old.curve.nations ** (old.curve.steep / curve.steep)                              # nothing new about them: the same step in chances
    odds = np.exp((rows @ w - w[3] * base[:, 3]) / curve.steep) * curve.even
    curve = _costs(replace(curve, nations=round(nations, 3)), odds, np.exp(base[:, 3]), np.array([f.lost for f in lot]), won > 0)
    was = old.lessons.table
    table = {t: Lesson(float((w[BASE] * was[t].worth if t in was else 0) + (w[BASE + 1 + at[t]] if t in at else 0)) / curve.steep,
                       (was[t].fights if t in was else 0) + fights[t]) for t in {**was, **at}}
    return Lessons(table, {"blend": blend._asdict(), "curve": curve.__dict__})


def _costs(curve: Curve, odds: np.ndarray, size: np.ndarray, lost: np.ndarray, won: np.ndarray) -> Curve:
    """The numbers of `Curve.toll` and `Curve.wreck` that miss least."""
    def miss(d: float, e: float, s: float) -> float:
        return float(((np.minimum(MOST, d * odds[won] ** -e * size[won] ** s) - lost[won]) ** 2).sum())

    def miss_beaten(b: float, e: float) -> float:
        return float(((np.minimum(1, b * odds[~won] ** -e) - lost[~won]) ** 2).sum())
    steps = np.arange(0, 1.65, 0.1)
    dead, ease, big = min(product(np.arange(0.1, 0.41, 0.02), steps, np.arange(0, 0.41, 0.05)), key=lambda x: miss(*x))
    beaten, spared = min(product(np.arange(0.4, 0.81, 0.02), steps), key=lambda x: miss_beaten(*x))
    return replace(curve, **{k: round(float(v), 2) for k, v in dict(dead=dead, ease=ease, most=MOST, size=big, beaten=beaten, spared=spared).items()})
