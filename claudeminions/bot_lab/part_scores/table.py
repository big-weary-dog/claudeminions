"""How good is each part of our bot by itself? Reads what was recorded and plays nothing.

    report = measure(read(Path("out")))
    print(page(report))

Every number is worked out afresh by today's code from what the bot could see at the time, so a change in `matchup` or `clash` shows here at
once. What a measure means is in docs/bot/measures.md. scripts/score_parts.py is the command for it.
"""
from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

from ...battles.staged_battles import StageError
from .. import army_drills
from .compare_versions import MEASURES, Pair, compare, paired, reading, rows, side_by_side, stop_after, verdict
from .drills import orders, purchases
from .fights import Met, attack, met, sides, squads
from .games import LEAST, STRONG, YEAR, bot, current, group, whole
from .odds import attacks, calling, same_soldiers, staged, start, stated
from .stats import (
    BANDS, DRAWS, FOLDS, SURE, TWO_THIRDS, Cases, Row, _wide, average, bands, fit, gap, held_out, likelihood, ratio, skill)

NOT_MEASURED = (
    ("True toss-ups", "no staged fight was fought twice alike. Fight some 100 pairs ten times each, with the same orders and places"),
    ("Losses in real attacks", "only who won is noted. Note the gold of the attacker's dead in trial.play, from battle.fallen()"),
    ("Soldiers' gold lost per land taken", "needs the same"),
    ("Moves not made", "the plays that were passed over are not noted. Note the best few of `PLAN` each month, with their odds"),
    ("Recruits chosen", "what was on offer is not noted. Note the purse, the means and the offers of `raise_soldiers.able` with what `share_out` picked"),
    ("Formations by themselves", "each was only tried together with its own orders. Stage the same orders in several formations"),
)


# what was recorded

@dataclass
class Records:
    drills: list[dict] = field(default_factory=list)        # staged fights, each with its "book"
    games: list[dict] = field(default_factory=list)         # each with its "tag" and "dials"
    files: dict[str, int] = field(default_factory=dict)     # how much each file held


def read(folder: Path) -> Records:
    """*folder* holds drills/*.jsonl and expansion/*.json, as scripts/drill_armies.py and scripts/measure_expansion.py leave them."""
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
    if len({r.get("stage") for r in out.drills}) > 1:
        raise StageError(f"The books in {folder / 'drills'} were fought on unlike stages. They do not mix: keep the older ones elsewhere.")
    for f in sorted(folder.glob("expansion/*.json"), key=lambda f: (f.stat().st_mtime, f.name)):       # oldest first
        try:
            d = json.loads(f.read_text("utf-8"))
        except ValueError:
            continue
        out.games += [{**g, "tag": f.stem, "dials": d.get("dials", {}), **({"mixed": True} if d.get("mixed") else {})} for g in d["games"]]
        out.files[f.stem] = len(d["games"])
    return out


# all of it together

def measure(r: Records, tag: str = "", before: str = "") -> dict:
    """Every part by itself. *tag* is the run of the bot of today, *before* an older one to hold it against."""
    tag, met = tag or current(r.games), {g.key for g in army_drills.garrisons()}
    fights = [d for d in r.drills if d["foe"] in met]
    one, by = staged(fights) if fights else ([], {})
    two, real = attacks(r.games, tag) if r.games else ([], {})
    three, ends = bot(r.games, tag, before)
    rows = [x for x in [*one, *two, *orders(fights), *purchases(fights), *three] if x]
    order = list(dict.fromkeys(x.part for x in rows))
    rows.sort(key=lambda x: order.index(x.part))
    return {"rows": [asdict(x) for x in rows], "staged": by.get("bands", []), "real": real.get("bands", []), "stated": real.get("stated", []), "rivals": real.get("rivals", []),
            "bot": tag, "before": before, "whole": ends, "files": r.files,
            "missing": [list(x) for x in NOT_MEASURED]}


def versus(games: list[dict], a: str, b: str, parts: set[str]) -> list[str]:
    """What the run *b* does otherwise than *a*, in the measures under these headings, or in all if there are none."""
    one, two = (measure(Records(games=games), tag) for tag in (a, b))
    for report in (one, two):
        report["rows"] = [x for x in report["rows"] if not parts or x["part"] in parts]
    return compare(two, one)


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
    if report["whole"]:
        w = report["whole"]
        out += ["", f"Lands after {YEAR} months in {w['games']} games of run \"{report['bot']}\", weakest nations first"
                + (f" (baseline: {w['older']} games of \"{report['before']}\" from the same starts; in brackets all of its games)" if report["before"] else ""),
                *(f"  {n:14} {kind:13}{np.mean(a):5.1f}" + (f"  ({np.mean(b):.1f} in {len(b)})" if b else "") + (f"  {len(a)} games" if len(a) > 1 else "") for n, kind, a, b in w["nations"])]
    return "\n".join(out + ["", "Not measured", *(f"  {a}: {b}." for a, b in report["missing"])])


__all__ = ["Cases", "Records", "Row", "bands", "compare", "current", "held_out", "measure", "page", "read", "skill"]
