"""Let a scripted player play Dominions 6 with no window, and read its battles blow by blow.

    python scripts/players.py play out/Forge_Test --turns 20 --out out/headless
    python scripts/players.py battles out/headless --turn 12
    python scripts/players.py battles some/log.txt

play     hosts a new game against the computer: orders go straight into the order file.
battles  breaks down every battle in a kept turn or in any log the game wrote with -d.
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pforge.arena.play import AI_LEVELS, plane_files, read_links              # noqa: E402
from pforge.core import economy                                               # noqa: E402
from pforge.players.battle import read_battles, report                        # noqa: E402
from pforge.players.headless import play                                      # noqa: E402


def run_play(args) -> None:
    diary = play(args.map, args.turns, level=args.level, keep=args.out, say=lambda text: print(text, flush=True))
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "diary.json").write_text(json.dumps(asdict(diary) | {"map": str(args.map)}, indent=1, ensure_ascii=False), "utf-8")
    print(f"\n{diary.ended or 'All turns played.'} Every turn's files, logs and the diary are in {args.out}")


def run_battles(args) -> None:
    nations = {n: row["name"] for n, row in economy.nations().items()}
    names: dict[int, str] = {}
    diary = args.source / "diary.json"
    if diary.exists() and (folder := Path(json.loads(diary.read_text("utf-8"))["map"])).exists():
        names = read_links([f.read_text("latin-1") for f in plane_files(folder)])[1]
    logs = [args.source] if args.source.is_file() else sorted(args.source.glob("**/log.txt"))
    kinds: dict[int, str] = {}
    shown = 0
    for log in logs:
        turns = list(log.parent.glob("*.trn"))
        found = read_battles(log.read_text("utf-8", "replace"), names, turns[0].read_bytes() if len(turns) == 1 else None, kinds)
        if args.turn and log.parent.name != f"turn{args.turn + 1:03}":       # orders of turn N are fought on the way to N+1
            continue
        for b in found:
            if args.nation is None or args.nation in b.sides:
                print(report(b, nations, not args.short), end="\n\n")
                shown += 1
    print(f"{shown} battles.")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(required=True)
    p = sub.add_parser("play")
    p.add_argument("map", type=Path, help="a map folder this forge exported")
    p.add_argument("--turns", type=int, default=20)
    p.add_argument("--level", choices=AI_LEVELS, default="normal")
    p.add_argument("--out", type=Path, default=Path("out/headless"))
    p.set_defaults(run=run_play)
    p = sub.add_parser("battles")
    p.add_argument("source", type=Path, help="a folder written by play, or one log file")
    p.add_argument("--turn", type=int, help="only the battles fought when this turn's orders were carried out")
    p.add_argument("--nation", type=int, help="only battles of this nation id (Middle Age Ulm is 60)")
    p.add_argument("--short", action="store_true", help="leave out the round by round part")
    p.set_defaults(run=run_battles)
    args = parser.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
