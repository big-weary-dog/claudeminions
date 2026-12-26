"""How good is each part of our bot? One table from what was recorded, without playing anything.

    python scripts/scores.py                                    reads out/drills and out/growth
    python scripts/scores.py --data ../indies/out --before indies_tailor1
    python scripts/scores.py --against last                     and what changed since the last run
    python scripts/scores.py --against out/scores/2026-12-25_120000_fd61230.json

Every run is kept in out/scores. docs/SCORES.md says what each measure means.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")            # numpy sets aside a gigabyte for each process otherwise

from pforge.lab import scores                                                # noqa: E402

OUT = ROOT / "out" / "scores"


def commit() -> str:
    """Which code this is. A + says that something was changed since."""
    def git(*args: str) -> str:
        return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True, check=True).stdout.strip()
    try:
        return git("rev-parse", "--short", "HEAD") + "+" * bool(git("status", "--porcelain", "--untracked-files=no"))
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", type=Path, default=ROOT / "out", help="the folder with drills and growth in it")
    ap.add_argument("--bot", default="", help="the run in growth that shows today's bot; otherwise the newest with today's settings")
    ap.add_argument("--before", default="", help="an older run from the same starts, as the baseline for whole games")
    ap.add_argument("--against", help='an earlier report to compare with, or "last"')
    args = ap.parse_args()
    began, found = time.time(), scores.read(args.data)
    if not found.drills and not found.games:
        sys.exit(f"Nothing is recorded in {args.data}.")
    tags = {g["tag"] for g in found.games}
    if wrong := [t for t in (args.bot, args.before) if t and t not in tags]:
        sys.exit(f"There is no run called {', '.join(wrong)}. There are: {', '.join(sorted(tags))}.")
    earlier = sorted(OUT.glob("*.json"))
    old = None
    if args.against:
        file = (earlier[-1] if earlier else None) if args.against == "last" else Path(args.against)
        if not file or not file.is_file():
            sys.exit("There is no earlier report to compare with.")
        old = json.loads(file.read_text("utf-8"))
    report = scores.measure(found, args.bot, args.before) | {"date": time.strftime("%Y-%m-%d %H:%M:%S"), "commit": commit()}
    print(scores.page(report))
    if old:
        print(f"\nSince {old['date']}, commit {old['commit']}" + ("" if old["files"] == report["files"] else ". Not the same recordings"))
        print("\n".join("  " + x for x in scores.compare(report, old)) or "  nothing changed")
    OUT.mkdir(parents=True, exist_ok=True)
    file = OUT / f"{time.strftime('%Y-%m-%d_%H%M%S')}_{report['commit'].rstrip('+')}.json"
    file.write_text(json.dumps(report), "utf-8")
    print(f"\n{time.time() - began:.0f} s. Kept in {file}")


if __name__ == "__main__":
    main()
