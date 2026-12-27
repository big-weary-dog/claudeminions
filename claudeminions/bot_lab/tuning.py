"""Learn from many noisy trials which settings help, choose what to try next, and say it on one page.

A result is explained as: who played (the nation, on that map) + what each knob adds + luck. A knob may help up to a point and then
hurt, so each number gets a straight and a curved part. Both start from the belief that a knob does nothing, and only evidence
moves them. New trials are drawn from what is still possible (Thompson sampling), so the search spends its games on promising
settings, and never stops looking elsewhere.
"""
from __future__ import annotations

import random
from collections import Counter, defaultdict
from dataclasses import dataclass
from statistics import mean

import numpy as np

from ..bot.bot_settings import KNOBS, Knob
from ..bot.decisions.temperament import setting
from .measured_game import IDLE

WORTH = {"forts": 1.0, "scholars": 0.2}         # in lands: land won by never building forts or hiring mages is no bargain
BELIEF = 0.8                                    # lands: how much one knob may plausibly add, before any evidence
PLACE, SEAT = 5.0, 2.0                          # the same for the nation, and for the nation on one map
CAUTION = 1.5                                   # standard errors taken off a gain before we believe in it
CHANGED = 0.35                                  # share of the knobs that a random trial changes
SURE = 2.0                                      # standard errors before we call it more than luck


@dataclass(frozen=True)
class Trial:
    nation: int
    world: str
    seed: int
    settings: dict
    lands: float                # the average over the second half of the game: steadier than the last month alone
    forts: float
    scholars: float

    @property
    def score(self) -> float:
        return self.lands + sum(getattr(self, k) * v for k, v in WORTH.items())


def trials(game: dict) -> list[Trial]:
    full, out = max(map(len, game["curves"].values())), []
    for n, curve in game["curves"].items():
        late = (curve + [0] * (full - len(curve)))[full // 2:]
        last = next((r for r in reversed(game["rows"]) if str(r["nation"]) == n), {})
        alive = len(curve) == full
        out.append(Trial(int(n), game["map"], game["seed"], game["settings"][n], mean(late), last.get("forts", 0) * alive, last.get("scholars", 0) * alive))
    return out


def _shape(knob: Knob, value) -> list[float]:
    if knob.words:
        return [float(value == w) for w in knob.words]
    x = 2 * (value - knob.low) / (knob.high - knob.low) - 1
    return [x, x * x]


class Model:
    """What the trials say about each knob. *usual* is the temper that all settings are changes to."""

    def __init__(self, found: list[Trial], usual, knobs: tuple[Knob, ...] = KNOBS, measure: str = "score"):
        self.usual, self.knobs, self.count = usual, knobs, len(found)
        self.spans, at = {}, 0
        for k in knobs:
            width = len(_shape(k, setting(usual, k.name)))
            self.spans[k.name] = slice(at, at + width)
            at += width
        places = {p: i for i, p in enumerate(sorted({(t.nation,) for t in found} | {(t.nation, t.world) for t in found}))}
        self.width, size = at, at + 1 + len(places)
        rows, got = np.zeros((len(found), size)), np.array([getattr(t, measure) for t in found], float)
        for row, t in zip(rows, found):
            row[:at] = self.features(t.settings)
            row[at] = 1
            row[at + 1 + places[t.nation,]] = row[at + 1 + places[t.nation, t.world]] = 1
        belief = np.array([BELIEF] * at + [50.0] + [PLACE if len(p) == 1 else SEAT for p in places])
        luck = max(0.5, float(got.std())) if len(found) else 1.0
        for _ in range(20):                                     # how much is luck comes out of the trials themselves
            grip = rows.T @ rows / luck ** 2 + np.diag(belief ** -2)
            self.cover = np.linalg.inv(grip)
            self.mean = self.cover @ (rows.T @ got) / luck ** 2
            used = size - float(np.trace(self.cover @ np.diag(belief ** -2)))
            fresh = max(0.3, (float(((got - rows @ self.mean) ** 2).sum()) / max(1.0, len(found) - used)) ** 0.5) if len(found) else 1.0
            if abs(fresh - luck) < 1e-3:
                break
            luck = fresh
        self.luck = luck

    def features(self, settings: dict) -> np.ndarray:
        """How far these settings are from the usual ones, which are all zeros."""
        out = np.zeros(self.width)
        for k in self.knobs:
            if k.name in settings:
                out[self.spans[k.name]] = np.subtract(_shape(k, settings[k.name]), _shape(k, setting(self.usual, k.name)))
        return out

    def gain(self, settings: dict) -> tuple[float, float]:
        """What these settings add to the usual ones, and the standard error of that."""
        x = self.features(settings)
        return float(x @ self.mean[:self.width]), float(x @ self.cover[:self.width, :self.width] @ x) ** 0.5

    def options(self, knob: Knob, steps: int = 9) -> list:
        return list(knob.words) or list(dict.fromkeys(knob.fit(float(x)) for x in np.linspace(knob.low, knob.high, steps)))

    def best(self) -> dict:
        """The settings to keep: only knobs where even a cautious reading says that the change helps."""
        out = {}
        for k in self.knobs:
            low, value = max(((g - CAUTION * e, v) for v in self.options(k) for g, e in [self.gain({k.name: v})]), key=lambda x: x[0])
            if low > 0 and value != setting(self.usual, k.name):
                out[k.name] = value
        return out

    def guess(self, dice: random.Random) -> dict:
        """The best settings in one of the worlds that the evidence still allows."""
        world = np.random.default_rng(dice.getrandbits(32)).multivariate_normal(
            self.mean[:self.width], self.cover[:self.width, :self.width], method="eigh")
        out = {}
        for k in self.knobs:
            value = max(self.options(k), key=lambda v: float(self.features({k.name: v}) @ world))
            if value != setting(self.usual, k.name):
                out[k.name] = value
        return out


def stray(dice: random.Random, knobs: tuple[Knob, ...] = KNOBS) -> dict:
    """The usual settings with some knobs turned at random."""
    return {k.name: k.draw(dice) for k in knobs if dice.random() < CHANGED}


def plan(nations: list[int], model: Model | None, dice: random.Random) -> dict[int, dict]:
    """Settings for each nation of the next game: one plays as usual, two at random, the others what looks best."""
    out = [{}, stray(dice), stray(dice)] + [model.guess(dice) if model else stray(dice) for _ in range(len(nations) - 3)]
    dice.shuffle(out)
    return dict(zip(nations, out))


# the page

def show(value) -> str:
    return f"{value:g}" if isinstance(value, (int, float)) and not isinstance(value, bool) else str(value)


def knobs_page(found: list[Trial], usual, knobs: tuple[Knob, ...] = KNOBS) -> list[str]:
    parts = {m: Model(found, usual, knobs, m) for m in ("score", "lands", "forts", "scholars")}
    model, rows = parts["score"], []
    for k in knobs:
        now = setting(usual, k.name)
        curve = {v: model.gain({k.name: v}) for v in model.options(k)}
        value = max(curve, key=lambda v: curve[v][0])
        worst = min(curve, key=lambda v: curve[v][0])
        firm = max((abs(g) / e for g, e in curve.values() if e > 0), default=0)
        rows.append((firm, max(g for g, _ in curve.values()) - min(g for g, _ in curve.values()), k, now, value, curve[value], worst, curve[worst]))
    rows.sort(key=lambda r: (-(r[0] >= SURE), -r[1]))
    out = [f"{len(found)} trials. One result is off by about {model.luck:.1f} just by luck.",
           "Score = lands (average of the second half) + " + " + ".join(f"{v:g} x {k}" for k, v in WORTH.items())
           + ". Gains are against the settings of now, give or take 2 standard errors."]
    if rows[0][0] >= SURE:
        out += ["", "| Knob | Now | Best | Gain | Of that lands / forts / mages | Worst | Loss | What it is |", "|---|---|---|---|---|---|---|---|"]
    for _, _, k, now, value, (g, e), worst, (b, be) in [r for r in rows if r[0] >= SURE]:
        split = " / ".join(f"{parts[m].gain({k.name: value})[0]:+.1f}" for m in ("lands", "forts", "scholars"))
        out.append(f"| {k.name} | {show(now)} | {show(value)} | {g:+.2f} ± {2 * e:.2f} | {split} | {show(worst)} | {b:+.2f} ± {2 * be:.2f} | {k.about} |")
    quiet = [r[2].name for r in rows if r[0] < SURE]
    return out + ["", "No clear effect yet: " + (", ".join(quiet) or "none") + "."]


def weak_page(games: list[dict], names) -> list[str]:
    """Where the bot does badly whatever its settings: work for a person, or for Claude. *names* turns a nation's number into words."""
    rows, fights = [r for g in games for r in g["rows"]], [f for g in games for f in g["fights"]]
    found = [t for g in games for t in trials(g)]
    lands, by = defaultdict(list), defaultdict(list)
    for t in found:
        lands[t.nation].append(t.lands)
    for r in rows:
        by[r["nation"]].append(r)
    middle, half = mean(t.lands for t in found), max(r["month"] for r in rows) // 2
    out = [f"**Nations**, weakest first (lands in the second half, soldiers in month {half}, months without an attack, gold unspent):", ""]
    for n, some in sorted(lands.items(), key=lambda x: mean(x[1]))[:6]:
        army = [r["army"] for r in by[n] if r["month"] == half] or [0]
        out.append(f"- {names(n)}: {mean(some):.1f} (all: {middle:.1f}), {mean(army):.0f} soldiers, {np.mean([not r['attacks'] for r in by[n]]):.0%} idle, "
                   f"{mean(r['left'] for r in by[n]):.0f} gold")
    out += ["", "**Why nobody attacked** (share of all months):", ""]
    for a, b in ((1, 4), (5, 8), (9, 99)):
        some = [r for r in rows if a <= r["month"] <= b]
        why = Counter(r["idle"] for r in some if r["idle"])
        if some:
            out.append(f"- months {a}-{min(b, max(r['month'] for r in rows))}: " + ", ".join(f"{k} {why[k] / len(some):.0%}" for k in IDLE))
    lost = defaultdict(int)
    for g in games:
        for c in g["curves"].values():
            for i, (x, y) in enumerate(zip(c, c[1:])):
                lost[i // 4] += max(0, x - y)
    free = [f for f in fights if f["foe"] <= 4]
    out += ["", f"**Lands lost again** per nation: {sum(lost.values()) / max(1, len(found)):.1f}. Leaderless soldiers a month: {mean(r['waiting'] for r in rows):.0f}. "
            f"Gold unspent: {mean(r['left'] for r in rows):.0f}.", "", "**Attacks on free people**, by the odds we believed in:", ""]
    for a, b in ((0, 1.2), (1.2, 1.5), (1.5, 2), (2, 3), (3, 1e9)):
        some = [f for f in free if a <= f["odds"] < b]
        if len(some) >= 10:
            out.append(f"- {a:g} to {b:g}: won {np.mean([f['won'] for f in some]):.0%} of {len(some)}" if b < 1e9 else f"- {a:g} and more: won {np.mean([f['won'] for f in some]):.0%} of {len(some)}")
    kinds = defaultdict(list)
    for f in free:
        for k in set(f["kinds"]):
            kinds[k].append(f["won"])
    usual = np.mean([f["won"] for f in free]) if free else 0
    traps = sorted(((np.mean(w), len(w), k) for k, w in kinds.items() if len(w) >= 12 and (usual - np.mean(w)) * len(w) ** 0.5 > SURE * 0.5), key=lambda x: x[0])[:8]
    return out + ["", f"**Harder than they look** (we win {usual:.0%} in general): " + (", ".join(f"{k} {w:.0%} of {n}" for w, n, k in traps) or "nobody stands out") + "."]


def compare(old: list[Trial], new: list[Trial], measure: str) -> tuple[float, float, int]:
    """The same nation in the same place with both settings: the average gain, two standard errors, and how many pairs."""
    before = {(t.world, t.seed, t.nation): getattr(t, measure) for t in old}
    games = defaultdict(list)                                   # nations of one game share its luck, so whole games are counted
    for t in new:
        if (t.world, t.seed, t.nation) in before:
            games[t.world, t.seed].append(getattr(t, measure) - before[t.world, t.seed, t.nation])
    gaps = [mean(g) for g in games.values()]
    return (mean(gaps) if gaps else 0.0, 2 * float(np.std(gaps, ddof=1)) / len(gaps) ** 0.5 if len(gaps) > 1 else float("inf"), len(gaps))
