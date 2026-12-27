"""How good are the odds: in staged fights, and in the real attacks of recorded games. Also the miss in losses and in scouting."""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable

import numpy as np

from ..players import clash
from ..players.ask.fights import PLAYED
from ..players.forecast import MEN, RAW
from .scores_fights import _men, attack, sides, squads
from .scores_stats import SURE, Cases, Row, average, bands, gap, held_out, likelihood, ratio, skill

ENOUGH = 200                    # attacks on nations, below which their odds say little
MANY = 5                        # so many tries of the same soldiers against the same enemy say whether a fight could go either way
FIGHTS = ("adding up", "playing through", "both")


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
        now = [c.row(part, "skill of the bot's chance, which it acts on", skill(said, y, base), 0.0, 0.15, fitted=True, form="{:.2f}", note="worked out again from the record; nothing held out"),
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
