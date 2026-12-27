"""Look over our bots' shoulders: play a real game, write the board down every month, and print what looks like a blunder.

    python scripts/review_game.py play --maps out/mapnuke/nuke_a --seed 620001 --months 12 --tag before
    python scripts/review_game.py warn before                        # every kind of warning, how often, with examples
    python scripts/review_game.py compare before after               # the same per hundred nation-months, side by side
    python scripts/review_game.py read before --map nuke_a --nation 60 --months 3-8      # the board in words, about 600 words a month

A language model or a person reads the pages; the warnings are for what was found once and should not be read for again.
Each game is a file in out/review/TAG with its overview and pages beside it.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

from claudeminions.bot_lab import find_blunders, game_diary  # noqa: E402
from claudeminions.bot_lab.part_scores import table  # noqa: E402
from claudeminions.dominions import game_tables  # noqa: E402

OUT = Path("out/review")


def play(args) -> None:
    for world in map(Path, args.maps):
        place = OUT / args.tag
        place.mkdir(parents=True, exist_ok=True)
        name = f"{world.name}_{args.seed}"

        def tell(text: str, game: dict) -> None:
            print(text, flush=True)
            (place / f"{name}.json").write_text(json.dumps(game), "utf-8")
        game = game_diary.play(world, args.seed, args.months, keep=place / name if args.keep else None, tell=tell)
        tell(f"{game['seconds']} seconds", game)
        text = game_diary.overview(game, find_blunders.warnings(game))
        (place / f"{name}.txt").write_text(text, "utf-8")
        print(text, flush=True)


def games(args) -> list[dict]:
    return [json.loads(f.read_text("utf-8")) for f in sorted((OUT / args.tag).glob("*.json")) if args.map in f.name]


def warn(args) -> None:
    found = defaultdict(list)
    for g in games(args):
        for w in find_blunders.warnings(g):
            if args.nation in (0, w.nation) and args.kind in w.kind:
                found[w.kind].append(f"{g['map']} {game_tables.nation(w.nation).name} month {w.month}: {w.text}")
    for kind, rows in sorted(found.items(), key=lambda x: -len(x[1])):
        print(f"{len(rows)} x {kind}, in {len({r.split(' month ')[0] for r in rows})} nations")
        for r in rows[:args.examples]:
            print("   ", r)


def per_hundred(game: dict) -> dict[str, float]:
    """How often each warning comes up per hundred nation-months of one game."""
    months = sum(len(m) for m in game["nations"].values()) or 1
    return {k: 100 * n / months for k, n in Counter(w.kind for w in find_blunders.warnings(game)).items()}


def compare(args) -> None:
    """How often each warning comes up per hundred nation-months, before and after a change. Only games that every tag played to
    the end count, each against the game from the same start, and the margin is two standard errors of those differences."""
    runs = []
    for args.tag in args.tags:
        all_ = games(args)
        runs.append({(g["map"], g["seed"]): g for g in all_ if not g["stopped"]})
        if len(all_) > len(runs[-1]):
            print(f"{args.tag}: left out {len(all_) - len(runs[-1])} games that ended early")
    same = sorted(set.intersection(*(set(r) for r in runs)))
    if not same:
        print("No game from the same start was played to the end by all of them.")
        return
    rates = [[per_hundred(r[k]) for k in same] for r in runs]
    print(f"{len(same)} games, each counted once. Warnings per hundred nation-months; ± is two standard errors of the paired difference.")
    print(" " * 46, f"{args.tags[0]:>12}", *(f"{tag:>12} {'change ± 2 s.e.':>16}" for tag in args.tags[1:]))
    for kind in find_blunders.RULES:
        had = [[g.get(kind, 0) for g in lot] for lot in rates]
        if any(map(any, had)):
            line = f"{kind:46} {mean(had[0]):12.1f}"
            for lot in had[1:]:
                pair = table.Pair(0, 0, [b - a for a, b in zip(had[0], lot)])
                line += f" {mean(lot):12.1f} {f'{pair.gap:+.1f} ± {pair.margin:.1f}':>16}"
            print(line)


def read(args) -> None:
    first, _, last = args.months.partition("-")
    for g in games(args):
        for s in g["nations"].get(str(args.nation), []):
            if int(first) <= s["month"] <= int(last or first):
                print(game_diary.page(g, args.nation, s["month"]))
                rows = Counter(f"{w.kind}: {w.text}" for w in find_blunders.warnings(g) if (w.nation, w.month) == (args.nation, s["month"]))
                print("\nWARNINGS", *(rows or ["none"]), sep="\n", end="\n\n" + "-" * 80 + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parts = parser.add_subparsers(required=True)
    p = parts.add_parser("play")
    p.add_argument("--maps", nargs="+", required=True)
    p.add_argument("--seed", type=int, default=620001)
    p.add_argument("--months", type=int, default=12)
    p.add_argument("--tag", default="review")
    p.add_argument("--keep", action="store_true", help="keep every turn and order file")
    p.set_defaults(run=play)
    p = parts.add_parser("warn")
    p.add_argument("tag")
    p.add_argument("--map", default="")
    p.add_argument("--nation", type=int, default=0)
    p.add_argument("--kind", default="")
    p.add_argument("--examples", type=int, default=3)
    p.set_defaults(run=warn)
    p = parts.add_parser("compare")
    p.add_argument("tags", nargs="+")
    p.add_argument("--map", default="")
    p.set_defaults(run=compare)
    p = parts.add_parser("read")
    p.add_argument("tag")
    p.add_argument("--nation", type=int, required=True)
    p.add_argument("--map", default="")
    p.add_argument("--months", default="1-99")
    p.set_defaults(run=read)
    args = parser.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
