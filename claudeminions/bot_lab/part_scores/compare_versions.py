"""Two versions of the bot side by side from the same starts, the rule that says which wins, and what changed between two reports."""
from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from statistics import NormalDist, mean, stdev

import numpy as np

from .. import measured_game
from .stats import Row

MEASURES = {
    "lands": ("lands at the end, all nations", 1), "top": ("lands at the end, top half", 1),
    "forts": ("forts finished", 1), "building": ("forts under way", 1), "begun": ("forts, finished or begun", 1),
    "mages": ("mages", 1), "research": ("research levels", 1),
    "commanders": ("commanders lost in battle", -1), "soldiers": ("soldiers lost in battle", -1), "armies": ("armies lost whole", -1),
    "gold": ("gold unspent a month", -1),
}
LAST = {"forts": "forts done", "building": "forts building", "begun": "forts", "mages": "scholars", "research": "research"}  # as they stand at the end
SUMS = {"commanders": "commanders lost", "soldiers": "soldiers lost", "armies": "armies lost"}                                # over the whole game
EARLIEST = 6            # starts before a comparison may be stopped as hopeless
HOPELESS = 0.05         # it is stopped when a version that truly gains what is wanted would still get there with a smaller chance than this
LEAST_SPREAD = 1.0      # of the gap between starts, for that chance: a few starts may agree by luck
SETTLE = 5              # games below which two standard errors are themselves mostly guesswork: at 4 they should be 1.6 times as wide


def reading(g: dict, nation: str) -> dict[str, float | None]:
    """One nation's numbers in one game. None where the record does not say: old records lack several."""
    curve, rows = g["curves"][nation], [r for r in g["rows"] if r["nation"] == int(nation)]
    out: dict[str, float | None] = {"lands": curve[-1], "top": curve[-1] if int(nation) in measured_game.LEADERS else None}
    for name, key in LAST.items():
        out[name] = (rows[-1].get(key) if curve[-1] else 0) if rows and key in rows[-1] else None           # who was wiped out has nothing
    for name, key in SUMS.items():
        had = [r[key] for r in rows if key in r]
        out[name] = sum(had) if had else None
    out["gold"] = mean(r["left"] for r in rows) if rows else None
    return out


@dataclass
class Pair:
    """One measure in two versions, from the games both played. Games are the independent unit: nations in one share their luck."""
    a: float
    b: float
    gaps: list[float]           # b minus a, one for each game

    @property
    def gap(self) -> float:
        return mean(self.gaps)

    @property
    def margin(self) -> float:
        """Two standard errors of the paired difference."""
        return 2 * stdev(self.gaps) / len(self.gaps) ** 0.5 if len(self.gaps) > 1 else math.nan


def paired(one: list[dict], two: list[dict]) -> dict[str, Pair | None]:
    """Every measure for two lots of games, given in the same order of starts. A nation counts where both records have its number."""
    lots = {name: [] for name in MEASURES}
    for g, h in zip(one, two):
        both = [(reading(g, n), reading(h, n)) for n in g["curves"]]
        for name, lot in lots.items():
            had = [(x[name], y[name]) for x, y in both if x[name] is not None and y[name] is not None]
            if had:
                lot.append((mean(x for x, _ in had), mean(y for _, y in had)))
    return {name: Pair(mean(x for x, _ in lot), mean(y for _, y in lot), [y - x for x, y in lot]) if lot else None for name, lot in lots.items()}


def side_by_side(pairs: dict[str, Pair | None], a: str, b: str) -> list[str]:
    """The table of a comparison. A dash is a number that the records do not hold."""
    head = ["", a, b, "b - a", "± 2 s.e.", "games"]
    lines = [[MEASURES[n][0], "-", "-", "-", "-", "0"] if p is None else
             [MEASURES[n][0], f"{p.a:.1f}", f"{p.b:.1f}", f"{p.gap:+.1f}", "-" if math.isnan(p.margin) else f"{p.margin:.1f}", str(len(p.gaps))]
             for n, p in pairs.items()]
    wide = [max(len(x[i]) for x in [head, *lines]) for i in range(len(head))]
    return ["  ".join(t.ljust(w) if not i else t.rjust(w) for i, (t, w) in enumerate(zip(x, wide))) for x in [head, *lines]]


def _needed(p: Pair, distance: float) -> float:
    """How many games it takes for two standard errors to shrink below *distance*, if they keep spreading as they did."""
    return (2 * stdev(p.gaps) / distance) ** 2 if distance else math.inf


def _judge(p: Pair | None, sign: int, amount: float, gain: bool) -> tuple[str, float, str]:
    """(met, not met or cannot tell; games needed to settle it; the figures). A gain has to reach *amount* and be clear of
    nothing. A measure to keep may lose *amount* at most, which holds or fails only if the margin lies wholly on one side."""
    if p is None:
        return "cannot tell", math.inf, "the records do not hold it"
    if len(p.gaps) < SETTLE:
        return "cannot tell", SETTLE, f"games counted: {len(p.gaps)}, at least {SETTLE} are needed"
    better, u = sign * p.gap, p.margin
    if gain:
        said = f"gain {better:+.1f} ± {u:.1f}, wanted {amount:g}"
        if better >= amount and better > u:
            return "met", 0, said
        if better + u < amount:
            return "not met", 0, said
        return "cannot tell", _needed(p, better if better >= amount else amount - better), said
    said = f"worse by {-better:+.1f} ± {u:.1f}, allowed {amount:g}"
    if -better + u <= amount:
        return "met", 0, said
    if -better - u > amount:
        return "not met", 0, said
    return "cannot tell", _needed(p, abs(amount + better)), said


def hopeless(gains: list[float], wanted: float, left: int) -> bool:
    """Whether the average gain can hardly reach *wanted* any more, with *left* starts to play. Asked after each start, in the order planned."""
    if len(gains) < EARLIEST or not left:
        return False
    short = len(gains) * (wanted - mean(gains))         # what the starts left have to bring beyond a true gain of the wanted size
    return NormalDist().cdf(-short / (max(LEAST_SPREAD, stdev(gains)) * left ** 0.5)) < HOPELESS


def stop_after(rule: dict, played: list[Sequence[dict] | None], planned: int) -> int | None:
    """After how many starts the comparison is hopeless by its win rule. *played* are the first starts of the plan, None for one that does not count."""
    (name, wanted), = rule["win"].items()
    gains: list[float] = []
    for n, two in enumerate(played, 1):
        if two and (p := paired([two[0]], [two[1]])[name]):
            gains.append(MEASURES[name][1] * p.gap)
        if hopeless(gains, wanted, planned - n):
            return n
    return None


def verdict(rule: dict, pairs: dict[str, Pair | None], stopped: dict | None = None) -> list[str]:
    """Whether the rule written down before playing was met. *rule* is {"win": {name: gain}, "keep": {name: most it may get worse}}.
    *stopped* is {"after": starts, "of": starts planned} if the comparison was given up as hopeless. It is lost then, whatever came in later."""
    asked = [(part, n, amount) for part in ("win", "keep") for n, amount in rule.get(part, {}).items()]
    found = [(MEASURES[n][0], _judge(pairs[n], MEASURES[n][1], amount, part == "win")) for part, n, amount in asked]
    out = [f"  {name}: {word} ({said})" for name, (word, _, said) in found]
    words = {word for _, (word, *_) in found}
    result = "NOT MET" if "not met" in words else "CANNOT BE TOLD YET" if "cannot tell" in words else "MET"
    if result == "CANNOT BE TOLD YET":
        need, have = max(games for _, (_, games, _) in found), max((len(p.gaps) for p in pairs.values() if p), default=0)
        result += (". More games will not settle it: see the lines below." if need > 1000 else
                   f": roughly {max(math.ceil(need), have + 1, SETTLE)} games would settle it, counted so far: {have}.")
    if stopped:
        result = f"NOT MET: stopped after {stopped['after']} of {stopped['of']} starts, by the rule. The gain wanted was out of reach (chance under {HOPELESS:.0%})."
    return [f"THE RULE IS {result}", *out]


def rows(report: dict) -> list[Row]:
    return [Row(**x) for x in report["rows"]]


def compare(new: dict, old: dict) -> list[str]:
    """What changed since an older report. The same cases are compared with themselves, so that their luck cancels out."""
    then, out = {x.key: x for x in rows(old)}, []
    for x in rows(new):
        if not (o := then.get(x.key)) or not (math.isfinite(x.score) and math.isfinite(o.score)):      # no score, nothing to compare
            continue
        change, alike = x.score - o.score, x.cast == o.cast and len(x.draws) == len(o.draws) > 1
        if alike:                                               # the same games were drawn for both, so the draws pair up game by game
            gaps = [a - b for a, b in zip(x.draws, o.draws) if math.isfinite(a) and math.isfinite(b)]
            few = math.isnan(x.unsure) or math.isnan(o.unsure)          # under three games the draws say nothing
            unsure = 2 * float(np.std(gaps)) if gaps and not few else math.nan
        else:
            unsure = math.hypot(x.unsure, o.unsure)
        if abs(change) < 1e-9:
            continue
        aim = 1.0 if x.note == "1 is right" else None
        better = abs(x.score - aim) < abs(o.score - aim) if aim is not None else (change > 0) == x.up
        word = ("better" if better else "worse") if abs(change) > unsure else "no clear difference"
        form = x.form.replace("+", "")
        paired_ = '' if alike else ', other cases, not paired'
        out.append(f"{x.key}: {form.format(o.score)} -> {form.format(x.score)} (± {form.format(unsure)}{paired_}): {word}")
    return out
