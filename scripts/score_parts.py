"""How good is each part of our bot? One table from what was recorded, without playing anything.

    python scripts/score_parts.py                                    reads out/drills and out/expansion
    python scripts/score_parts.py --data ../indies/out --before indies_tailor1
    python scripts/score_parts.py --against last                     and what changed since the last run
    python scripts/score_parts.py --against out/scores/2026-12-25_120000_fd61230.json

Every run is kept in out/scores. docs/bot/measures.md says what each measure means.

For whom the stated chance is wrong, by type of soldier, size of army, garrison and nation:

    python scripts/score_parts.py --said taught                      or another forecaster; --garrison true gives it those who really stood there

The scoreboard of how well the bot plays, from recorded games with a trace:

    python scripts/score_parts.py --board --bot dealing_a --before dealing_b          ten topics; --deep adds the tables under each
    python scripts/score_parts.py --page out/board.html --bot dealing_a               the same as one page
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")            # numpy sets aside a gigabyte for each process otherwise

from claudeminions.bot_lab.part_scores import said_against_won, table  # noqa: E402
from claudeminions.bot_lab.scoreboard import board, page, text  # noqa: E402

OUT = ROOT / "out" / "scores"


def commit() -> str:
    """Which code this is. A + says that something was changed since."""
    def git(*args: str) -> str:
        return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True, check=True).stdout.strip()
    try:
        return git("rev-parse", "--short", "HEAD") + "+" * bool(git("status", "--porcelain", "--untracked-files=no"))
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def show_board(found: table.Records, args) -> None:
    """The scoreboard on the terminal, as a page, or both."""
    tag = args.bot or table.current(found.games)
    maps = args.maps or next((m for m in (args.data / "mapnuke", ROOT / "out" / "mapnuke") if m.is_dir()), None)
    report = board.board(found.games, tag, args.before, maps)
    if not report["games"]:
        sys.exit(f"The run \"{tag}\" has no whole game of a year.")
    if args.board:
        print(text.text(report, args.deep))
    if args.page:
        args.page.parent.mkdir(parents=True, exist_ok=True)
        args.page.write_text(page.html(report), "utf-8", newline="\n")
        print(f"Page written to {args.page.resolve()}")


def show_said(found: table.Records, args) -> None:
    fights = said_against_won.recorded((g for g in found.games if not args.bot or g["tag"] == args.bot), args.garrison == "true")
    if not fights:
        sys.exit("No attack on independents is recorded with both armies.")
    if 0 < args.fights < len(fights):
        fights = [fights[i * len(fights) // args.fights] for i in range(args.fights)]
    with Pool(args.workers) as pool:
        said = said_against_won.chances(args.said, fights, pool)
    print(f"{len(fights)} attacks on independents, what \"{args.said}\" said of them ({args.garrison} garrisons) against what was won\n")
    print(said_against_won.page(said_against_won.lines(fights, said), args.most))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", type=Path, default=ROOT / "out", help="the folder with drills and expansion in it")
    ap.add_argument("--bot", default="", help="the run in expansion that shows today's bot; otherwise the newest with today's settings")
    ap.add_argument("--before", default="", help="an older run from the same starts, as the baseline for whole games")
    ap.add_argument("--against", help='an earlier report to compare with, or "last"')
    ap.add_argument("--board", action="store_true", help="the scoreboard of how well the bot plays, instead of the table of its parts")
    ap.add_argument("--deep", action="store_true", help="with --board: also the tables under each line")
    ap.add_argument("--page", type=Path, help="write the scoreboard, both depths, to this file as one page of HTML")
    ap.add_argument("--maps", type=Path, help="the folder of maps, for records that do not hold the capital's circle (default: mapnuke in --data)")
    ap.add_argument("--said", choices=said_against_won.FORECASTERS, help="for whom this forecaster's chance is wrong, instead of the table of parts")
    ap.add_argument("--garrison", choices=("scouted", "true"), default="scouted", help="with --said: what the forecaster is told")
    ap.add_argument("--fights", type=int, default=0, help="with --said: only so many, evenly drawn, for a slow forecaster")
    ap.add_argument("--most", type=int, default=10, help="with --said: lines for each way of sorting")
    ap.add_argument("--workers", type=int, default=3, help="with --said: processes")
    args = ap.parse_args()
    began, found = time.time(), table.read(args.data)
    if not found.drills and not found.games:
        sys.exit(f"Nothing is recorded in {args.data}.")
    tags = {g["tag"] for g in found.games}
    if wrong := [t for t in (args.bot, args.before) if t and t not in tags]:
        sys.exit(f"There is no run called {', '.join(wrong)}. There are: {', '.join(sorted(tags))}.")
    if args.said:
        return show_said(found, args)
    if args.board or args.page:
        return show_board(found, args)
    earlier = sorted(OUT.glob("*.json"))
    old = None
    if args.against:
        file = (earlier[-1] if earlier else None) if args.against == "last" else Path(args.against)
        if not file or not file.is_file():
            sys.exit("There is no earlier report to compare with.")
        old = json.loads(file.read_text("utf-8"))
    report = table.measure(found, args.bot, args.before) | {"date": time.strftime("%Y-%m-%d %H:%M:%S"), "commit": commit()}
    print(table.page(report))
    if old:
        print(f"\nSince {old['date']}, commit {old['commit']}" + ("" if old["files"] == report["files"] else ". Not the same recordings"))
        print("\n".join("  " + x for x in table.compare(report, old)) or "  nothing changed")
    OUT.mkdir(parents=True, exist_ok=True)
    file = OUT / f"{time.strftime('%Y-%m-%d_%H%M%S')}_{report['commit'].rstrip('+')}.json"
    file.write_text(json.dumps(report), "utf-8")
    print(f"\n{time.time() - began:.0f} s. Kept in {file}")


if __name__ == "__main__":
    main()
