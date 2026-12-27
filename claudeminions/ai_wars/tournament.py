"""Is a start good, or was its nation? Play every nation from every start and find out.

Games come in Latin squares: with n players, n games in which each nation plays each
start exactly once. Averaging a start over a square cancels the nations out.

The unit is percent of an average player: +20 means the start's owner ends up with 20%
more than the mean of its game. Within one game these sum to zero, which the error
estimate allows for.
"""
from __future__ import annotations

import json
import random
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Sequence

import numpy as np
from scipy import stats as st

from ..dominions.map_writer import export
from ..map_maker.world.model import World
from .game_log import GameLog
from .play import Progress, home_kinds, map_mark, pick_nations, play_war

MAX_AT_ONCE = 3
LAST = 5                  # score the average of the last few turns, not one lucky moment
CLOSE_ENOUGH = 20.0       # percent: a start this near to average counts as fair
SURE = 0.95


@dataclass
class Result:
    metric: str
    games: int
    dropped: int                      # games left out because their square was not complete
    effects: list[float]              # per start, percent above or below an average player
    margin: float                     # 95% interval is effect +- margin, holding for all starts at once
    p_value: float                    # chance of differences this large if all starts were equal
    noise: float                      # typical swing of one player's result in one game, percent
    nations: dict[int, float]         # nation effects, same unit
    verdict: str
    starts: list[str] = field(default_factory=list)     # one plain line per start
    games_needed: int = 0             # rough number of games for a clear answer, 0 when there is one
    problems: list[str] = field(default_factory=list)   # why any game failed

    def to_dict(self) -> dict:
        return asdict(self)


def latin_square(n: int, rng: random.Random) -> list[list[int]]:
    """n games x n starts, each holding a nation index. Shuffled so neighbours vary too."""
    rows, cols, names = ([*range(n)] for _ in range(3))
    for order in (rows, cols, names):
        rng.shuffle(order)
    return [[names[(r + c) % n] for c in cols] for r in rows]


def score(log: GameLog, metric: str = "income") -> np.ndarray:
    """Each start's result in one game, as percent above or below that game's average."""
    raw = np.array([np.mean(log.series(n, metric)[-LAST:]) for n in log.nations], float)
    return 100 * (raw / raw.mean() - 1) if raw.mean() > 0 else np.zeros(len(raw))


def _whole_squares(logs: Sequence[GameLog]) -> list[GameLog]:
    """Logs in groups of n that really are Latin squares; the rest would let nations leak into starts."""
    groups: dict[int, list[GameLog]] = {}
    for log in logs:
        groups.setdefault(log.seed, []).append(log)
    out = []
    for group in groups.values():
        n = len(group[0].nations)
        if len(group) == n and all(len({g.nations[k] for g in group}) == n for k in range(n)):
            out += group
    return out


def analyse(logs: Sequence[GameLog], metric: str = "income") -> Result:
    """Separate start strength from nation strength. Expects one map and one set of nations."""
    good = _whole_squares(logs)
    if not good:
        return Result(metric, 0, len(logs), [], float("inf"), 1.0, float("inf"), {},
                      "No complete set of games, so nothing can be said.")
    n, games = len(good[0].nations), len(good)
    if any(set(g.nations) != set(good[0].nations) or g.starts != good[0].starts
           or g.settings.get("map") != good[0].settings.get("map") for g in good):
        raise ValueError("These games come from different maps or nations.")
    y = np.array([score(g, metric) for g in good])
    effect = y.mean(0)
    nations = {k: float(np.mean([y[i][g.nations.index(k)] for i, g in enumerate(good)])) for k in good[0].nations}
    left = y - effect - np.array([[nations[k] for k in g.nations] for g in good])
    df = (games - 2) * (n - 1)
    if df <= 0 or not np.any(left):
        return Result(metric, games, len(logs) - games, effect.round(1).tolist(), float("inf"), 1.0, float("inf"),
                      nations, "Not enough games to tell.", games_needed=2 * games)
    var = float((left ** 2).sum() / df)
    noise = var ** 0.5
    each = noise * ((1 - 1 / n) / games) ** 0.5
    margin = float(st.t.ppf(1 - (1 - SURE) / (2 * n), df)) * each
    p = float(st.f.sf(games * float((effect ** 2).sum()) / (n - 1) / var, n - 1, df))
    lines, clear = [], []
    for k, e in enumerate(effect):
        head = f"Start {k + 1}: {e:+.0f}% (between {e - margin:+.0f}% and {e + margin:+.0f}%)"
        if p < 1 - SURE and abs(e) > margin:
            clear.append(k)
            lines.append(f"{head}, {'stronger' if e > 0 else 'weaker'} than average")
        elif abs(e) + margin <= CLOSE_ENOUGH:
            lines.append(f"{head}, about average")
        else:
            lines.append(f"{head}, not enough games to tell")
    needed = 0
    if p < 1 - SURE:
        verdict = "The starts are not equal" + (": " + ", ".join(
            f"start {k + 1} is {'stronger' if effect[k] > 0 else 'weaker'}" for k in clear) if clear
            else ", but there are too few games to say which one stands out") + "."
    elif (np.abs(effect) + margin).max() <= CLOSE_ENOUGH:
        verdict = f"Fair: every start is within {CLOSE_ENOUGH:.0f}% of average."
    else:
        needed = int(np.ceil(games * (margin / (CLOSE_ENOUGH / 2)) ** 2 / n) * n)
        verdict = "Not enough games to tell the starts apart."
    return Result(metric, games, len(logs) - games, effect.round(1).tolist(), round(margin, 1), round(p, 4),
                  round(noise, 1), {k: round(v, 1) for k, v in nations.items()}, verdict, lines, needed)


def tournament(world: World, games: int | None = None, turns: int = 25, *, nations: Sequence[int] | None = None,
               seed: int = 0, workers: int = MAX_AT_ONCE, out: str | Path | None = None,
               progress: Progress | None = None) -> tuple[Result, list[GameLog]]:
    """Play *games* games (rounded up to whole Latin squares) and analyse them.

    With *out*, every finished game is written there as JSON, and games already there are not
    played again, so a stopped tournament carries on where it left off.
    """
    kinds = home_kinds(world)
    n = len(kinds)
    if n < 2:
        raise ValueError("A tournament needs at least two starts.")
    if len(set(kinds)) > 1:
        raise ValueError("Land, sea and cave starts cannot swap nations, so this map has no fair rotation.")
    pool = list(nations) if nations else pick_nations(kinds, seed)
    squares = max(1, -(-(games or 3 * n) // n))
    rng = random.Random(seed)
    jobs = [(square, g, [pool[k] for k in row]) for square in range(squares)
            for g, row in enumerate(latin_square(n, rng))]
    folder = Path(out) if out else None
    if folder:
        folder.mkdir(parents=True, exist_ok=True)
    lock, done, stop = threading.Lock(), [0.0] * len(jobs), threading.Event()
    failures: list[str] = []

    def report(i: int, part: float, text: str) -> None:
        if stop.is_set():
            raise InterruptedError("The tournament was stopped.")
        if progress:
            with lock:
                done[i] = part
                progress(sum(done) / len(jobs), f"Game {i + 1} of {len(jobs)}. {text}")

    with tempfile.TemporaryDirectory(prefix="claude-arena-", ignore_cleanup_errors=True) as tmp:
        shipped = export(world, tmp, winter=False)
        mark = map_mark(shipped.folder)

        def play(i: int) -> GameLog | None:
            square, g, row = jobs[i]
            file = folder / f"game{square:02}_{g:02}.json" if folder else None
            if file and file.exists():
                log = GameLog.from_dict(json.loads(file.read_text("utf-8")))
                if log.nations != row or log.settings.get("turns") != turns or log.settings.get("map") != mark:
                    raise ValueError(f"{file.name} is from another map or another tournament. Use an empty folder.")
                return log
            try:
                log = play_war(shipped.folder, row, turns, square, progress=lambda f, t: report(i, f, t))
            except InterruptedError:
                raise
            except RuntimeError as exc:
                failures.append(f"Game {i + 1}: {exc}")
                return None
            if log.stopped:                                     # a short game would not compare
                failures.append(f"Game {i + 1}, after {len(log.turns)} turns: {log.stopped}")
                return None
            if file:
                file.write_text(json.dumps(log.to_dict()), "utf-8")
            return log

        with ThreadPoolExecutor(max(1, min(workers, MAX_AT_ONCE))) as crew:
            futures = [crew.submit(play, i) for i in range(len(jobs))]
            try:
                logs = [f.result() for f in futures]
            except BaseException:
                stop.set()
                for f in futures:
                    f.cancel()
                raise
    kept = [log for log in logs if log]
    if not kept:
        raise RuntimeError(f"No game finished. {failures[0] if failures else ''}")
    result = analyse(kept)
    result.dropped += len(jobs) - len(kept)
    result.problems = failures
    return result, kept


def compare(predicted: Sequence[Sequence[float]], measured: Sequence[Sequence[float]]) -> dict:
    """Does a prediction track the arena? One list per map, one number per start.

    Each map is centred first, because starts only compete within their map. The 95% interval
    is Fisher's, and it is wide with few starts, as it should be.
    """
    x = np.concatenate([np.asarray(v, float) - np.mean(v) for v in predicted])
    y = np.concatenate([np.asarray(v, float) - np.mean(v) for v in measured])
    free = len(x) - len(predicted)                      # centring costs one number per map
    if len(x) != len(y) or free < 4 or not x.std() or not y.std():
        return {"r": None, "low": None, "high": None, "p": None, "rank": None, "starts": len(x),
                "text": "Too few starts to compare."}
    r = float(np.corrcoef(x, y)[0, 1])
    half = 1.96 / max(1, free - 2) ** 0.5
    low, high = (float(np.tanh(np.arctanh(np.clip(r, -0.999, 0.999)) + s * half)) for s in (-1, 1))
    t = r * ((free - 1) / max(1e-9, 1 - r * r)) ** 0.5
    p = float(2 * st.t.sf(abs(t), free - 1))
    text = ("The prediction tracks the games." if low > 0 else "The prediction points the wrong way." if high < 0
            else "Not enough evidence that the prediction tracks the games.")
    return {"r": round(r, 2), "low": round(low, 2), "high": round(high, 2), "p": round(p, 3),
            "rank": round(float(st.spearmanr(x, y)[0]), 2), "starts": len(x), "text": text}
