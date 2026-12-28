"""How whole recorded games went: attacks, time, gold and lands, for the newest run of today's bot beside an older one."""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable

import numpy as np

from ...bot.decisions.swappable_parts import PARTS
from ...bot.decisions.temperament import STEWARD
from ...dominions import game_tables
from .. import measured_game
from .odds import start
from .stats import Cases, Row, average, ratio

LEAST, STRONG = 12, 20          # lands after twelve months that the guides ask for, and that they call strong (docs/bot/findings.md)
YEAR = 12


def whole(games: list[dict]) -> list[dict]:
    return [g for g in games if not g.get("stopped") and not g.get("gaps") and max(map(len, g["curves"].values())) > YEAR]


def current(games: list[dict]) -> str:
    """The newest run of a full year that was played with today's settings."""
    runs = [g for g in whole(games) if not g.get("mixed")]                  # two versions in one game say how they compare, not how good one is
    now = vars(STEWARD) | vars(STEWARD.dials) | {k: part.usual for k, part in PARTS.items()} | STEWARD.parts | measured_game.STANDARD
    fits = [g["tag"] for g in runs if g["dials"] and all(now.get(k) == v for k, v in g["dials"].items())]
    return fits[-1] if fits else next((g["tag"] for g in reversed(runs)), "")


def _name(nation: int) -> str:
    return game_tables.nation(nation).name


def group(nation: int) -> str:
    """Fixed from earlier games, so that a run cannot look better by what it calls hard."""
    return "top half" if nation in measured_game.LEADERS else "hard to play" if nation in measured_game.HARD else "middle"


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
