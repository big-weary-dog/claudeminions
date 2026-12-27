"""Write a page that shows a recorded game month by month: what a nation saw, what it did and why, and how its battles went.

    python scripts/write_game_report.py list latemage_a                               # the games in a run, and how far everybody got
    python scripts/write_game_report.py write latemage_a --map big_b --seed 760001 --nation 60
    python scripts/write_game_report.py write latemage_a --best 3                     # the three best nations of the run
    python scripts/write_game_report.py play --map big_b --seed 760001 --nation 60    # play a new game first, a few minutes

Runs are the files of `scripts/measure_expansion.py ... --trace` in out/expansion. Pages go to out/game_reports.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

from claudeminions.bot_lab import game_report, measured_game  # noqa: E402
from claudeminions.dominions import game_tables  # noqa: E402

RUNS, OUT = Path("out/expansion"), Path("out/game_reports")


def games(run: str) -> list[dict]:
    file = Path(run) if run.endswith(".json") else RUNS / f"{run}.json"
    return json.loads(file.read_text("utf-8"))["games"]


def save(game: dict, nation: int, args) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    changed = game["settings"].get(str(nation), {})
    about = "Played with other settings than usual: " + ", ".join(f"{k} {v}" for k, v in changed.items()) + "." if changed else ""
    file = OUT / f"{game_tables.nation(nation).name.lower().replace(' ', '_').replace(chr(39), '')}_{game['map']}_{game['seed']}{args.mark}.html"
    file.write_text(game_report.page(game, nation, Path(args.maps) / game["map"], about), "utf-8")
    print(file, f"{file.stat().st_size // 1024} KB")


def show(args) -> None:
    for g in games(args.run):
        print(g["map"], g["seed"], "" if g.get("trace") else "(no trace, cannot be written)", ", ".join(f"{game_tables.nation(int(n)).name} ({n}) {c[-1]}" for n, c in g["curves"].items() if c))


def write(args) -> None:
    found = [(g["curves"][n][-1], int(n), g) for g in games(args.run) if g.get("trace") and args.map in g["map"] and args.seed in (0, g["seed"])
             for n in g["curves"] if g["curves"][n] and args.nation in (0, int(n))]
    if not found:
        sys.exit("No traced game like that. `list` shows what is there.")
    for _, n, g in sorted(found, key=lambda x: -x[0])[:args.best]:
        save(g, n, args)


def play(args) -> None:
    game = measured_game.play(Path(args.maps) / args.map, args.seed, args.months, {}, traced=True)
    RUNS.mkdir(parents=True, exist_ok=True)
    (RUNS / f"chronicle_{args.map}_{args.seed}.json").write_text(json.dumps({"games": [game]}), "utf-8")
    for n in game["curves"] if not args.nation else [args.nation]:
        save(game, int(n), args)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parts = parser.add_subparsers(required=True)
    p = parts.add_parser("list")
    p.add_argument("run")
    p.set_defaults(run_it=show)
    for name, run in (("write", write), ("play", play)):
        p = parts.add_parser(name)
        if name == "write":
            p.add_argument("run")
            p.add_argument("--best", type=int, default=1, help="how many pages, best nations first")
        else:
            p.add_argument("--months", type=int, default=12)
        p.add_argument("--map", required=name == "play", default="")
        p.add_argument("--seed", type=int, default=760001 if name == "play" else 0)
        p.add_argument("--nation", type=int, default=0)
        p.add_argument("--maps", default="out/mapnuke", help="the folder with the maps")
        p.add_argument("--mark", default="", help="added to the file name")
        p.set_defaults(run_it=run)
    args = parser.parse_args()
    args.run_it(args)


if __name__ == "__main__":
    main()
