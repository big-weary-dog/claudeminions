"""How good is each part of our bot by itself? Reads what was recorded and plays nothing.

    report = measure(read(Path("out")))
    print(page(report))

Every number is worked out afresh by today's code from what the bot could see at the time, so a change in `matchup` or `clash` shows here at
once. What a measure means is in docs/SCORES.md. scripts/scores.py is the command for it.
"""
from __future__ import annotations

import json
import math
import random
import zlib
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, field
from functools import lru_cache
from pathlib import Path
from statistics import mean, stdev
from typing import NamedTuple

import numpy as np

from ..players import clash, gamedata, lineup, matchup
from ..players.ask import strength
from ..players.brain.parts import PARTS
from ..players.brain.temper import STEWARD
from ..players.dials import Dials
from ..players.forecast import MEN, RAW
from . import drill, trial
from ..players.ask.fights import PLAYED, UNSEEN

BANDS = (0, 0.1, 0.3, 0.7, 0.9, 1)
TWO_THIRDS = 0.6, 0.72          # what "about two in three" means
SURE = 0.9                      # from here on a fight is called one-sided
FOLDS = 8
DRAWS = 200                     # how often the cases are drawn again to see how far luck carries a score
LEAST, STRONG = 12, 20          # lands after twelve months that the guides ask for, and that they call strong (docs/PLAYERS.md)
YEAR = 12
ENOUGH = 200                    # attacks on nations, below which their odds say little
MANY = 5                        # so many tries of the same soldiers against the same enemy say whether a fight could go either way
FEW = 3                         # a kind of leader that is there more often than this fights as a soldier
FIGHTS = ("adding up", "playing through", "both")
NOT_MEASURED = (
    ("True toss-ups", "no staged fight was fought twice alike. Fight some 100 pairs ten times each, with the same orders and places"),
    ("Losses in real attacks", "only who won is noted. Note the gold of the attacker's dead in trial.play, from battle.fallen()"),
    ("Soldiers' gold lost per land taken", "needs the same"),
    ("Moves not made", "the plays that were passed over are not noted. Note the best few of `PLAN` each month, with their odds"),
    ("Recruits chosen", "what was on offer is not noted. Note the purse, the means and the offers of `BUYER` with what it picked"),
    ("Formations by themselves", "each was only tried together with its own orders. Stage the same orders in several formations"),
)


# what was recorded

@dataclass
class Records:
    drills: list[dict] = field(default_factory=list)        # staged fights, each with its "book"
    games: list[dict] = field(default_factory=list)         # each with its "tag" and "dials"
    files: dict[str, int] = field(default_factory=dict)     # how much each file held


def read(folder: Path) -> Records:
    """*folder* holds drills/*.jsonl and growth/*.json, as scripts/drill.py and scripts/growth.py leave them."""
    out = Records()
    for f in sorted(folder.glob("drills/*.jsonl")):
        rows = []
        for line in f.read_text("utf-8").splitlines():
            try:
                rows.append({**json.loads(line), "book": f.stem})
            except ValueError:                              # somebody is writing the last line just now
                continue
        out.drills += rows
        out.files[f.stem] = len(rows)
    for f in sorted(folder.glob("growth/*.json"), key=lambda f: (f.stat().st_mtime, f.name)):       # oldest first
        try:
            d = json.loads(f.read_text("utf-8"))
        except ValueError:
            continue
        out.games += [{**g, "tag": f.stem, "dials": d.get("dials", {}), **({"mixed": True} if d.get("mixed") else {})} for g in d["games"]]
        out.files[f.stem] = len(d["games"])
    return out


# scores and how far to trust them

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


# armies, as they were written down

def squads(text: str) -> list[drill.Squad]:
    """The other way round from `drill.Army.key`."""
    return drill.squads(text)


def sides(d: dict) -> tuple[list[clash.Group], list[clash.Group]]:
    """Both armies of a staged fight."""
    ours = [clash.Group(s.kind, s.count, s.x, s.order, s.target) for s in squads(d["army"])]
    ours.append(clash.chief(strength.LEADER, 1 + (len(ours) - 1) // 5))
    head, troops = d["foe"].split(": ")
    theirs = [clash.wild(*map(int, t.split("x"))) for t in troops.split()]
    return ours, theirs + [clash.chief(k, n) for k, n in Counter(map(int, head.split("+"))).items()]


def _dismounted(army: dict) -> Counter:
    """The turn file lists horses as units of their own. Everything else here names only the rider."""
    out = Counter({int(k): n for k, n in army.items()})
    out -= Counter({m: n for k, n in list(out.items()) if (m := gamedata.kind(k).value(gamedata.MOUNT)) > 0})
    return out


@lru_cache(None)
def _leaders() -> frozenset[int]:
    lot = [gamedata.nation(n) for n in range(5, 150) if _nation(n)]
    out = {k for n in lot for some in (n.commanders, n.open_commanders, n.coast_commanders, n.home_commanders) for k in some}
    met = drill.garrisons()
    return frozenset(out | {k for g in met for k in g.chiefs} - {k for g in met for k, _ in g.troops})


def _nation(n: int) -> bool:
    try:
        return bool(gamedata.nation(n).name)
    except Exception:                                                                               # noqa: BLE001  not every number is a nation
        return False


@lru_cache(None)
def _by_name() -> dict[str, int]:
    out = {k.name: k.number for k in reversed(gamedata.kinds())}
    return out | {gamedata.kind(k).name: k for g in drill.garrisons() for k, _ in g.troops}


def _heads(army: Counter) -> Counter:
    """Who leads them, as far as their types tell."""
    return Counter({k: n for k, n in army.items() if k in _leaders() and n <= FEW})


class Met(NamedTuple):
    """A real attack as armies: ours, what stood there, and what the scouts let us expect. Empty if nobody wrote it down."""
    ours: list[clash.Group]
    truth: list[clash.Group]
    guess: list[clash.Group]
    named: int                  # how many of those who stood there were of a type that scouts had named


def met(f: dict) -> Met:
    men = _dismounted(f["ours"])
    heads = _heads(men)
    men -= heads
    ours = clash.drawn(dict(men), dict(heads or {strength.LEADER: 1}))
    there = _dismounted(f["theirs"])
    chiefs = Counter(f["chiefs"]) if "chiefs" in f else _heads(there)       # older games did not note them
    there -= chiefs
    truth = [clash.wild(k, n) for k, n in there.items()] + [clash.chief(k, n) for k, n in chiefs.items()] if there else []
    names = {gamedata.kind(int(k)).name: int(k) for k in f["theirs"]}
    kinds = [k for n in f.get("kinds", []) if (k := names.get(n) or _by_name().get(n))]
    plain = [k for k in kinds if not gamedata.kind(k).mage]
    guess, fear = [], Dials().mage_fear if len(plain) < len(kinds) else 1.0
    if plain and f["seen"]:                                                 # as in ask/fights.py
        guess = [clash.wild(k, round(_likely(f) * fear / len(plain), 1)) for k in plain] + [clash.chief(strength.LEADER, 2)]
    return Met(ours, truth, guess, sum(n for k, n in there.items() if gamedata.kind(k).name in f.get("kinds", [])))


def _likely(f: dict) -> float:
    """How many the bot expected. Older games noted only the last report."""
    return (f.get("likely") or f.get("seen", 0)) * UNSEEN


def attack(f: dict) -> dict:
    """A real attack: how many there were, and the two numbers our odds are made of, for what the scouts said and for what stood there."""
    a = met(f)
    return {"men": _men(a.ours), "there": _men(a.truth), "seen": f.get("seen", 0), "likely": f.get("likely") or _likely(f), "won": f["won"], "named": a.named, "armies": a,
            "guess": RAW.parts(a.ours, a.guess) if a.guess else None, "truth": RAW.parts(a.ours, a.truth) if a.truth else None}


def _men(army: list[clash.Group]) -> int:
    return round(sum(g.count for g in army if not g.chief))


# the parts

def _common(y: np.ndarray) -> Callable[[np.ndarray], float]:
    """How often whoever says the commonest result every time is right."""
    return lambda w: max((w * y).sum(), (w * (1 - y)).sum()) / w.sum()


def _odds_rows(part: str, c: Cases, y: np.ndarray, p: np.ndarray, fitted: str) -> list[Row | None]:
    """Everything about how good stated odds are, next to the skill itself."""
    sure, toss = np.maximum(p, 1 - p) >= SURE, (p >= 0.3) & (p <= 0.7)
    lost, right = (p > 0.5) != y, (p > 0.5) == y
    ought = float(np.minimum(p, 1 - p)[sure].mean()) if sure.any() else None
    return [
        c.row(part, "said against won, average gap", gap(p, y), gap(np.full(len(y), 0.5), y), 0.03, up=False, fitted=True, form="{:.1%}", note="baseline says 50% to all"),
        c.row(part, "called one-sided, but lost by that side", average(lost), lambda w: 1 - _common(y)(w), ought, among=sure, up=False, fitted=True,
              form="{:.1%}", note="target: as often as its own odds say"),
        c.row(part, "winner right, one-sided fights", average(right), _common(y), None if ought is None else 1 - ought, among=sure, fitted=True),
        c.row(part, "winner right, toss-ups (30-70%)", average(right), _common(y), None, among=toss, fitted=True, note="near 50% is honest"),
        c.row(part, "dares to call one-sided", average(sure), 0.0, None, fitted=True, note=fitted),
    ]


def calling(part: str, c: Cases, y: np.ndarray, x: np.ndarray, others: list[np.ndarray], targets: tuple[float, float], note: str) -> tuple[list[Row | None], np.ndarray]:
    """Three ways to state odds, their weights fitted without the fights they are judged on. Also the odds of the best of them, both together."""
    fold, rows = c.folds(), []
    base = held_out([], y, fold)
    for name, cols in zip(FIGHTS, ([x[:, 0]], [x[:, 1]], [x[:, 0], x[:, 1]])):
        p = held_out(cols + others, y, fold)
        rows.append(c.row(part, f"skill of the odds, {name}", skill(p, y, base), 0.0, targets[0], fitted=True, form="{:.2f}", note=note))
    rows.append(c.row(part, "log-likelihood, both", likelihood(p, y), likelihood(base, y), targets[1], fitted=True, form="{:.3f}"))
    return rows + _odds_rows(part, c, y, p, "both together, like the rows above"), p


def staged(drills: list[dict]) -> tuple[list[Row | None], dict]:
    c, y, lost = Cases(d["foe"] for d in drills), np.array([d["won"] for d in drills], float), np.array([d["lost"] for d in drills], float)
    armies = [sides(d) for d in drills]
    x = np.array([RAW.parts(*a) for a in armies])
    rows, p = calling("Odds, staged", c, y, x, [], (0.35, -0.5), "enemies held out")
    looks = [clash.outlook(*a) for a in armies]
    base = held_out([], y, c.folds())
    rows.insert(3, c.row("Odds, staged", "skill as clash.outlook states them", skill([o.win for o in looks], y, base), 0.0, 0.35, fitted=True, form="{:.2f}",
                         note="nothing held out"))
    went = same_soldiers(drills)
    one, two, toss, sure = went == 1, went == 2, (p >= 0.3) & (p <= 0.7), np.maximum(p, 1 - p) >= SURE
    if one.any() and two.any():
        note = f"same soldiers, {MANY}+ orders"
        for name, some in (("always went one way", one), ("went both ways", two)):
            rows.append(c.row("Odds, staged", f"winner right, {name}", average((p > 0.5) == y), _common(y), None, among=some, fitted=True, note=note))
        rows.append(c.row("Odds, staged", "always went one way, called toss-up", average(toss), average(toss)(two.astype(float)), None, among=one, up=False, fitted=True,
                          note="merely unsure. Baseline: those that went both ways"))
        rows.append(c.row("Odds, staged", "called toss-up, really went both ways", average(two), average(two)((went > 0).astype(float)), None, among=toss & (went > 0),
                          fitted=True, note="baseline: all with so many orders"))
        rows.append(c.row("Odds, staged", "called one-sided, really went both ways", average(two), average(two)((went > 0).astype(float)), None,
                          among=sure & (went > 0), up=False, fitted=True, note="the same"))
    # losses
    fold, mean = c.folds(), np.zeros(len(y))
    for k in set(fold):
        mean[fold == k] = lost[fold != k].mean() if (fold != k).any() else lost.mean()
    foretold = np.array([o.lost for o in looks])
    odds = [PLAYED.weigh(*two, *a) for two, a in zip(x, armies)]
    rule = np.array([PLAYED.curve.losses(o, men=_men(a[0])) for o, a in zip(odds, armies)])
    for name, q in (("played through", foretold), ("the bot's rule", rule)):
        rows.append(c.row("Losses, staged", f"miss in share of gold lost, {name}", average(abs(q - lost)), average(abs(mean - lost)), 0.15, up=False,
                          fitted=True, form="{:.3f}", note="baseline: always the average"))
    rows.append(c.row("Losses, staged", "foretold for each one lost", ratio(foretold, lost), None, 1.0, fitted=True, form="{:.2f}", note="1 is right"))
    return rows, {"bands": bands(p, y), "odds": p}


def same_soldiers(drills: list[dict]) -> np.ndarray:
    """For each fight, how the same soldiers did against the same enemy under different orders, the nearest thing to a fight that was repeated:
    1 always the same result, 2 now this and now that, 0 too few tries."""
    lots, out = defaultdict(list), np.zeros(len(drills), int)
    for i, d in enumerate(drills):
        lots[tuple((s.count, s.kind) for s in squads(d["army"])), d["foe"]].append(i)
    for lot in lots.values():
        if len(lot) >= MANY:
            out[lot] = len({drills[i]["won"] for i in lot})
    return out


def start(g: dict) -> str:
    """Several versions of the bot played from the same start, where the same garrisons stand. Such games belong together."""
    return f"{g['map']} {g['seed']}"


def stated(a: dict, nation: bool = False) -> float:
    """The chance of winning that the bot of today acts on, given what the scouts said."""
    return PLAYED.curve.chance(PLAYED.weigh(*a["guess"], a["armies"].ours, a["armies"].guess), nation, a["men"])


def attacks(games: list[dict], tag: str = "") -> tuple[list[Row | None], dict]:
    part, everyone = "Odds, real attacks", [(g, f) for g in games for f in g["fights"]]
    free = [(g, f) for g, f in everyone if f["foe"] <= 4]
    listed = [(g, f, attack(f)) for g, f in free if f.get("ours")]       # the oldest records do not list armies
    unlisted = [f["won"] for _, f in free if not f.get("ours")]
    some = [x for x in listed if x[2]["guess"]]
    rows, more = [], {"unlisted": [len(unlisted), float(np.mean(unlisted)) if unlisted else 0.0]}
    if some:
        c, y = Cases(start(g) for g, *_ in some), np.array([f["won"] for _, f, _ in some], float)
        x, men = np.array([a["guess"] for *_, a in some]), np.log([max(1, a["men"]) / MEN for *_, a in some])
        rows, p = calling(part, c, y, x, [men], (0.15, -0.35), "whole starts held out")
        base, fold = held_out([], y, c.folds()), c.folds()
        said = np.array([stated(a) for *_, a in some])
        now = [c.row(part, "skill of the bot's chance, which it acts on", skill(said, y, base), 0.0, 0.15, fitted=True, form="{:.2f}", note="nothing held out"),
               c.row(part, "the bot's chance: said against won, gap", gap(said, y), gap(np.full(len(y), 0.5), y), 0.03, up=False, fitted=True, form="{:.1%}",
                     note="baseline says 50% to all")]
        mine = np.array([g["tag"] == tag and bool(f.get("odds")) for g, f, _ in some])
        if mine.any():                                          # the odds noted then: averaged scouting, but the code of that day
            then = np.array([PLAYED.curve.chance(f.get("odds") or 1, men=a["men"]) for _, f, a in some])
            now.append(c.row(part, f"the bot's chance on odds noted in {tag}", skill(then, y, base), 0.0, 0.15, among=mine, fitted=True, form="{:.2f}",
                             note="knows averaged scouting"))
        known = np.array([a["truth"] is not None for *_, a in some])
        if known.any():
            t = np.array([a["truth"] or (0, 0) for *_, a in some])
            q = np.zeros(len(y))
            q[known] = held_out([t[known, 0], t[known, 1], men[known]], y[known], fold[known])
            now.append(c.row(part, "skill if scouts saw everything", skill(q, y, base), skill(p, y, base), None, among=known, fitted=True, form="{:.2f}",
                             note="baseline: with real scouting"))
        rows[3:3] = now
        more |= {"bands": bands(p, y), "stated": bands(said, y)}
    rivals = [(g, f, a) for g, f in everyone if f["foe"] > 4 and f.get("ours") and (a := attack(f))["guess"]]
    if rivals:
        c, y = Cases(start(g) for g, *_ in rivals), np.array([f["won"] for _, f, _ in rivals], float)
        said, few = np.array([stated(a, True) for *_, a in rivals]), "too few to judge" if len(rivals) < ENOUGH else ""
        rows += [c.row("Odds, against nations", "skill of the bot's chance", skill(said, y, np.full(len(y), y.mean())), 0.0, None, fitted=True, form="{:.2f}", note=few),
                 c.row("Odds, against nations", "wins foretold for each one won", ratio(said, y), None, None, fitted=True, form="{:.2f}", note=few or "1 is right")]
        more["rivals"] = bands(said, y)
    looks = [(g, a) for g, _, a in listed if a["there"]]
    if looks:
        c = Cases(start(g) for g, _ in looks)
        seen, there = np.array([a["seen"] for _, a in looks], float), np.array([a["there"] for _, a in looks], float)
        guess, looked = np.array([a["likely"] for _, a in looks], float), seen > 0
        fold, usual = c.folds(), np.full(len(looks), there.mean())
        for k in set(fold):
            if (looked & (fold != k)).any():
                usual[fold == k] = there[looked & (fold != k)].mean()
        named = np.array([a["named"] or 0 for _, a in looks], float)
        rows += [
            c.row("Scouting", "miss in soldiers, per garrison", average(abs(guess - there)), average(abs(usual - there)), 10, among=looked, up=False, form="{:.1f}",
                  note="baseline: always the average garrison"),
            c.row("Scouting", "guessed within a quarter", average(abs(guess - there) <= there / 4), average(abs(usual - there) <= there / 4), 0.6, among=looked),
            c.row("Scouting", "guessed for each one there", ratio(guess, there), None, 1.0, among=looked, form="{:.2f}", fitted=True, note="1 is right"),
            c.row("Scouting", "soldiers whose type was named", ratio(named, there), None, 0.9, among=looked),
            c.row("Scouting", "attacks where a scout had looked", average(looked), None, 0.95),
        ]
    return rows, more


def orders(drills: list[dict]) -> list[Row | None]:
    """Staged fights that differ only in what one squad was told."""
    lots = defaultdict(dict)
    for d in drills:
        army, words = squads(d["army"]), d["army"].split(", ")
        for i, s in enumerate(army):
            rest = *words[:i], (s.kind, s.count), *words[i + 1:]
            lots[rest, d["foe"]][s.order, s.target, s.formation] = d
    told = lambda part: (lineup.ORDERS[part].order, lineup.ORDERS[part].target, lineup.ORDERS[part].formation)      # noqa: E731
    sets = [(lineup.role(next(x[0] for x in rest if type(x) is tuple)), foe, lot) for (rest, foe), lot in lots.items() if len(lot) > 1]
    plain, rows = told("line"), []
    for part in lineup.ORDERS:
        some = [(foe, lot) for p, foe, lot in sets if p == part and told(part) in lot]
        if not some:
            continue
        c = Cases(foe for foe, _ in some)
        chosen = [lot[told(part)]["won"] for _, lot in some]
        rest = [np.mean([d["won"] for k, d in lot.items() if k != told(part)]) for _, lot in some]
        rows.append(c.row("Orders", f"won with the chosen ones, {part}", average(chosen), average(rest), None, fitted=True, note="baseline: the others tried"))
    some = [(p, foe, lot) for p, foe, lot in sets if told(p) != plain and told(p) in lot and plain in lot]
    if some:
        c = Cases(foe for _, foe, _ in some)
        gain = np.array([float(lot[told(p)]["won"]) - lot[plain]["won"] for p, _, lot in some])
        rows.append(c.row("Orders", "wins gained over plain ones", average(gain), 0.0, 0.1, fitted=True, form="{:+.0%}", note="hold, then attack the closest"))
    some = [(p, foe, lot) for p, foe, lot in sets if len(lot) >= MANY]
    if some:
        c = Cases(foe for _, foe, _ in some)
        picked = [max(lot.values(), key=lambda d: clash.outlook(*sides(d)).edge)["won"] for _, _, lot in some]
        rows.append(c.row("Orders", "won if picked by playing through", average(picked), average([np.mean([d["won"] for d in lot.values()]) for *_, lot in some]),
                          None, fitted=True, note="baseline: any of them"))
    return rows


def purchases(drills: list[dict]) -> list[Row | None]:
    """Books in which armies of one price raced each other: does our estimate prefer the ones that win?"""
    books, rows = defaultdict(lambda: defaultdict(list)), []
    for d in drills:
        books[d["book"]][d["foe"]].append(d)
    lots = []
    for book in books.values():
        alike = Counter((tuple((s.count, s.kind) for s in squads(d["army"])), foe) for foe, lot in book.items() for d in lot)
        if max(alike.values()) == 1:                                    # no army came twice with other orders
            lots += [(foe, lot) for foe, lot in book.items() if len(lot) >= MANY]
    if not lots:
        return []
    c, best, first, pairs, total = Cases(foe for foe, _ in lots), [], [], [], []
    for _, lot in lots:
        odds = np.array([RAW.parts(*sides(d))[0] for d in lot])
        won = np.array([d["won"] for d in lot], bool)
        best.append(won[odds.argmax()])
        first.append(won.mean())
        apart = odds[won][:, None] - odds[~won][None, :]
        pairs.append((apart > 0).sum() + 0.5 * (apart == 0).sum())
        total.append(apart.size)
    rows.append(c.row("Recruiting", "better army of two rated higher", ratio(pairs, total), 0.5, 0.85, cases=int(sum(total)), fitted=True,
                      note="what one capital can buy in two months, the same enemy"))
    rows.append(c.row("Recruiting", "won by the purchase rated best", average(best), average(first), 0.9, fitted=True, note="baseline: any purchase"))
    return rows


def whole(games: list[dict]) -> list[dict]:
    return [g for g in games if not g.get("stopped") and not g.get("gaps") and max(map(len, g["curves"].values())) > YEAR]


def current(games: list[dict]) -> str:
    """The newest run of a full year that was played with today's settings."""
    runs = [g for g in whole(games) if not g.get("mixed")]                  # two versions in one game say how they compare, not how good one is
    now = vars(STEWARD) | vars(STEWARD.dials) | {k: part.usual for k, part in PARTS.items()} | STEWARD.parts
    fits = [g["tag"] for g in runs if g["dials"] and all(now.get(k) == v for k, v in g["dials"].items())]
    return fits[-1] if fits else next((g["tag"] for g in reversed(runs)), "")


def _name(nation: int) -> str:
    name = gamedata.nation(nation).name
    try:
        return name.encode("latin-1").decode("utf-8")           # gamedata reads the e with an accent in Pyrene as two letters
    except UnicodeError:
        return name


def group(nation: int) -> str:
    """Fixed from earlier games, so that a run cannot look better by what it calls hard."""
    return "top half" if nation in trial.LEADERS else "hard to play" if nation in trial.HARD else "middle"


def _ends(games: list[dict]) -> list[tuple[dict, int, int]]:
    return [(g, int(n), c[YEAR] if len(c) > YEAR else 0) for g in games for n, c in g["curves"].items()]       # who was wiped out has nothing


def bot(games: list[dict], tag: str, before: str = "") -> tuple[list[Row | None], dict]:
    """How whole games went. *before* is an older run, of which only the games from the same starts count."""
    now = [g for g in whole(games) if g["tag"] == tag]
    starts = {start(g) for g in now}
    old = [g for g in whole(games) if g["tag"] == before and start(g) in starts]
    if not now:
        return [], {}
    def base(count: Callable[[list[dict]], float]) -> float | None:
        return count(old) if old else None
    def months(lot):
        return [(g, r) for g in lot for r in g["rows"] if r["month"] <= YEAR]
    def free(lot):
        return [(g, f) for g in lot for f in g["fights"] if f["foe"] <= 4]
    share = lambda lot, top, bottom: sum(top(r) for _, r in months(lot)) / max(1, sum(bottom(r) for _, r in months(lot)))        # noqa: E731
    c, m = Cases(start(g) for g, _ in free(now)), Cases(start(g) for g, _ in months(now))
    rs = [r for _, r in months(now)]
    has = lambda r: r["idle"] != "no army"                                                                                      # noqa: E731
    e = Cases(start(g) for g, *_ in _ends(now))
    paid = [sum(r["soldiers"] for r in g["rows"] if r["nation"] == n and r["month"] <= YEAR) for g, n, _ in _ends(now)]
    taken = lambda lot: sum(max(0, x - 1) for *_, x in _ends(lot))                                                              # noqa: E731
    rows = [
        c.row("Choosing moves", "attacks won", average([f["won"] for _, f in free(now)]), base(lambda lot: np.mean([f["won"] for _, f in free(lot)])), 0.9),
        m.row("Choosing moves", "months an army stood and nobody attacked", ratio([has(r) and not r["attacks"] for r in rs], [has(r) for r in rs]),
              base(lambda lot: share(lot, lambda r: has(r) and not r["attacks"], has)), 0.1, up=False),
        m.row("Choosing moves", "of these, strong enough but stayed", ratio([r["idle"].startswith("strong") for r in rs], [bool(r["idle"]) and has(r) for r in rs]),
              base(lambda lot: share(lot, lambda r: r["idle"].startswith("strong"), lambda r: bool(r["idle"]) and has(r))), None, up=False,
              cases=sum(bool(r["idle"]) and has(r) for r in rs)),
        e.row("Recruiting", "gold for soldiers per land gained", ratio(paid, [max(0, x - 1) for *_, x in _ends(now)]),
              base(lambda lot: sum(r["soldiers"] for _, r in months(lot)) / max(1, taken(lot))), None, up=False, form="{:.0f}"),
        m.row("Recruiting", "gold left unspent each month", ratio([r["left"] for r in rs], [r["gold"] for r in rs]),
              base(lambda lot: share(lot, lambda r: r["left"], lambda r: r["gold"])), 0.1, up=False, note="saving for a fort counts too"),
    ]
    def lands(name: str, among: Callable[[int], bool], note: str, target: float | None = LEAST) -> Row | None:
        old_ = [x for _, n, x in _ends(old) if among(n)]
        return e.row("Whole bot", name, average([x for *_, x in _ends(now)]), float(np.mean(old_)) if old_ else None, target,
                     among=np.array([among(n) for _, n, _ in _ends(now)]), form="{:.1f}", ours=False, note=note)
    rows.append(lands("LANDS AFTER 12 MONTHS, TOP HALF OF NATIONS", lambda n: group(n) == "top half", f"the headline. {LEAST} is the guides' least, {STRONG} is strong"))
    rows += [lands(f"lands after 12 months, {name}", lambda n, name=name: name in (group(n), "all"), "", LEAST if name == "all" else None)
             for name in ("middle", "hard to play", "all")]
    for least in (LEAST, STRONG):
        rows.append(e.row("Whole bot", f"nations with {least} lands or more, all", average([x >= least for *_, x in _ends(now)]),
                          base(lambda lot, least=least: np.mean([x >= least for *_, x in _ends(lot)])), None))
    ends, was = defaultdict(list), defaultdict(list)
    for lot, into in ((now, ends), ([g for g in whole(games) if g["tag"] == before], was)):
        for _, n, x in _ends(lot):
            into[n].append(x)
    return rows, {"nations": [[_name(n), group(n), ends[n], was.get(n, [])] for n in sorted(ends, key=lambda n: (np.mean(ends[n]), n))], "games": len(now), "older": len(old)}


# all of it together

def measure(r: Records, tag: str = "", before: str = "") -> dict:
    """Every part by itself. *tag* is the run of the bot of today, *before* an older one to hold it against."""
    tag, met = tag or current(r.games), {g.key for g in drill.garrisons()}
    fights = [d for d in r.drills if d["foe"] in met]
    one, by = staged(fights) if fights else ([], {})
    two, real = attacks(r.games, tag) if r.games else ([], {})
    three, ends = bot(r.games, tag, before)
    rows = [x for x in [*one, *two, *orders(fights), *purchases(fights), *three] if x]
    order = list(dict.fromkeys(x.part for x in rows))
    rows.sort(key=lambda x: order.index(x.part))
    return {"rows": [asdict(x) for x in rows], "staged": by.get("bands", []), "real": real.get("bands", []), "stated": real.get("stated", []), "rivals": real.get("rivals", []),
            "unlisted": real.get("unlisted", [0, 0.0]), "bot": tag, "before": before, "whole": ends, "files": r.files,
            "missing": [list(x) for x in NOT_MEASURED]}


def versus(games: list[dict], a: str, b: str, parts: set[str]) -> list[str]:
    """What the run *b* does otherwise than *a*, in the measures under these headings, or in all if there are none."""
    one, two = (measure(Records(games=games), tag) for tag in (a, b))
    for report in (one, two):
        report["rows"] = [x for x in report["rows"] if not parts or x["part"] in parts]
    return compare(two, one)


# two versions side by side, and the rule that says which wins

# name -> (what it says, +1 if more is better). `--win` and `--keep` of scripts/growth.py use these names.
MEASURES = {
    "lands": ("lands at the end, all nations", 1), "top": ("lands at the end, top half", 1),
    "forts": ("forts finished", 1), "building": ("forts under way", 1), "begun": ("forts, finished or begun", 1),
    "mages": ("mages", 1), "research": ("research levels", 1),
    "commanders": ("commanders lost in battle", -1), "soldiers": ("soldiers lost in battle", -1), "armies": ("armies lost whole", -1),
    "gold": ("gold unspent a month", -1),
}
LAST = {"forts": "forts done", "building": "forts building", "begun": "forts", "mages": "scholars", "research": "research"}  # as they stand at the end
SUMS = {"commanders": "commanders lost", "soldiers": "soldiers lost", "armies": "armies lost"}                                # over the whole game
SETTLE = 5              # games below which two standard errors are themselves mostly guesswork: at 4 they should be 1.6 times as wide


def reading(g: dict, nation: str) -> dict[str, float | None]:
    """One nation's numbers in one game. None where the record does not say: old records lack several."""
    curve, rows = g["curves"][nation], [r for r in g["rows"] if r["nation"] == int(nation)]
    out: dict[str, float | None] = {"lands": curve[-1], "top": curve[-1] if int(nation) in trial.LEADERS else None}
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


def verdict(rule: dict, pairs: dict[str, Pair | None]) -> list[str]:
    """Whether the rule written down before playing was met. *rule* is {"win": {name: gain}, "keep": {name: most it may get worse}}."""
    asked = [(part, n, amount) for part in ("win", "keep") for n, amount in rule.get(part, {}).items()]
    found = [(MEASURES[n][0], _judge(pairs[n], MEASURES[n][1], amount, part == "win")) for part, n, amount in asked]
    out = [f"  {name}: {word} ({said})" for name, (word, _, said) in found]
    words = {word for _, (word, *_) in found}
    result = "NOT MET" if "not met" in words else "CANNOT BE TOLD YET" if "cannot tell" in words else "MET"
    if result == "CANNOT BE TOLD YET":
        need, have = max(games for _, (_, games, _) in found), max((len(p.gaps) for p in pairs.values() if p), default=0)
        result += (". More games will not settle it: see the lines below." if need > 1000 else
                   f": roughly {max(math.ceil(need), have + 1, SETTLE)} games would settle it, counted so far: {have}.")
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


def _table(head: list[str], lines: list[list[str]]) -> list[str]:
    wide = [max(len(x[i]) for x in [head, *lines]) for i in range(len(head))]
    row = lambda x: "  ".join(t.ljust(w) if i < 2 or i == len(head) - 1 and i > 5 else t.rjust(w) for i, (t, w) in enumerate(zip(x, wide))).rstrip()      # noqa: E731
    return [row(head), row(["-" * w for w in wide]), *map(row, lines)]


def page(report: dict) -> str:
    lines = []
    for x in rows(report):
        show = lambda v: "-" if v is None else x.form.format(v)                                             # noqa: E731, B023
        aim = show(x.target) + ("" if x.target is None or not x.ours else "?") + (" !" if x.short else "")
        unsure = "?" if math.isnan(x.unsure) else "±" + x.form.replace("+", "").format(x.unsure)
        lines.append([x.part, x.measure + (" *" if x.fitted else ""), show(x.score), unsure, show(x.baseline), aim, str(x.cases), x.note])
    out = _table(["part", "measure", "score", "unsure", "baseline", "target", "cases", "note"], lines)
    out += ["", "* something in it was fitted to these cases, so it is flattered.  ? our own proposal.  ! clearly short of the target."]
    for name, key in (("Staged fights, odds from both, enemies held out", "staged"), ("Real attacks, odds from both, whole starts held out", "real"),
                      ("Real attacks, the chance the bot acts on, nothing held out", "stated"), ("Attacks on nations, the bot's chance", "rivals")):
        if report[key]:
            out += ["", name, *(f"  {b['from']:4.0%} to {b['to']:4.0%}: {b['fights']:5} fights, said {b['said']:4.0%}, won {b['won']:4.0%}"
                                 + "  (about two in three)" * ((b["from"], b["to"]) == TWO_THIRDS) for b in report[key])]
    if report["unlisted"][0]:
        out += ["", "Left out: {} real attacks without a list of who fought, {:.0%} of them won.".format(*report["unlisted"])]
    if report["whole"]:
        w = report["whole"]
        out += ["", f"Lands after {YEAR} months in {w['games']} games of run \"{report['bot']}\", weakest nations first"
                + (f" (baseline: {w['older']} games of \"{report['before']}\" from the same starts; in brackets all of its games)" if report["before"] else ""),
                *(f"  {n:14} {kind:13}{np.mean(a):5.1f}" + (f"  ({np.mean(b):.1f} in {len(b)})" if b else "") + (f"  {len(a)} games" if len(a) > 1 else "") for n, kind, a, b in w["nations"])]
    return "\n".join(out + ["", "Not measured", *(f"  {a}: {b}." for a, b in report["missing"])])


__all__ = ["Cases", "Records", "Row", "bands", "compare", "current", "held_out", "measure", "page", "read", "skill"]
