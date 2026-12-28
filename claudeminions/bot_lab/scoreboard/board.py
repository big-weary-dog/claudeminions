"""One scoreboard with two depths, from recorded games with a trace: ten topics that say how well the bot plays, and under each the tables
that lead to the module that answers for it.

    report = board(read(Path("out")).games, "dealing_a", before="dealing_b")
    print(text(report, deep=True))          # scores_board_text
    html(report)                            # scores_board_page

A case is a start: a map and its seed. Margins are two standard errors with each start counted as one case, and the change against an earlier
run is paired start by start.
"""
from __future__ import annotations

from pathlib import Path

from ..part_scores.games import whole
from ..part_scores.odds import start
from . import breakdowns as deep
from .certainty import FEW_STARTS, change, found
from .lines import TOPICS, Number

# what a dash means, and what would have to be written down
NOT_RECORDED = (
    "Capital's resources and recruitment points unused: noted since bot_lab/measured_game.py writes "
    "\"home arms\", \"arms free\", \"home points\", \"points free\".",
    "Capital's circle: without \"circle\" in the rows it is worked out from the trace and the map file, "
    "and after 12 months misses lands lost in the last month.",
    "Gold of soldiers lost covers attacks only: who fell defending is noted as a count (\"soldiers lost\"), not by type.",
    "Lands taken without a battle are not among the attacks.",
    "The capital's home needs a game played with --trace; soldiers' gold in no attack, its causes and gold without a commander need one played since the trace notes gold.",
)


def _number(n: Number, runs: deep.Runs) -> dict:
    now, then = runs.count(lambda g: n.count(g, runs.maps))
    got = found(now)
    gap, unsure = change(now, then)
    verdict = ""
    if gap is not None and unsure is not None and n.up is not None:
        verdict = "no clear difference" if abs(gap) <= unsure else "better" if (gap > 0) == n.up else "worse"
    short = got.value is not None and n.target is not None and (n.target - got.value) * (1 if n.up else -1) > (got.margin or 0)
    return {"key": n.key, "name": n.name, "up": n.up, "value": got.value, "margin": got.margin, "cases": got.cases, "change": gap,
            "change_margin": unsure,
            "verdict": verdict, "short": short, "shown": deep.shown(got.value, n.form), 
            "shown_margin": deep.plus_minus(got.margin, n.form) if got.value is not None else "",
            "shown_change": deep.signed(gap, n.form), 
            "shown_change_margin": deep.plus_minus(unsure, n.form) if gap is not None else "", "target": n.aim or "-"}


def board(games: list[dict], tag: str, before: str = "", maps: Path | None = None) -> dict:
    """*games* are records as `table.read` gives them; *tag* is the run that is judged, *before* one to hold it against, *maps* the folder
    of maps, only needed for records that do not hold the capital's circle."""
    now = [g for g in whole(games) if g["tag"] == tag]
    starts = {start(g) for g in now}
    then = [g for g in whole(games) if before and g["tag"] == before and start(g) in starts]
    runs = deep.Runs(now, then, maps)
    below = deep.tables(runs)
    topics = [{"key": t.key, "name": t.name, "modules": t.modules, "numbers": [_number(n, runs) for n in t.numbers],
               "tables": below[t.key]} for t in TOPICS]
    return {"run": tag, "before": before if then else "", "games": len(now), "starts": len(starts), "shared": len({start(g) for g in then}),
            "nations": sum(len(g["curves"]) for g in now), "few": len(starts) < FEW_STARTS, "topics": topics, "missing": list(NOT_RECORDED)}
