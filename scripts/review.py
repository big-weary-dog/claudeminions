"""Look over our bots' shoulders: play a real game, write the board down every month, and print what looks like a blunder.

    python scripts/review.py play --maps out/mapnuke/nuke_a --seed 620001 --months 12 --tag before
    python scripts/review.py warn before                        # every kind of warning, how often, with examples
    python scripts/review.py compare before after               # the same per hundred nation-months, side by side
    python scripts/review.py read before --map nuke_a --nation 60 --months 3-8      # the board in words, about 600 words a month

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

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

from pforge.lab import blunders, review                                                  # noqa: E402
from pforge.players import gamedata                                                      # noqa: E402

OUT = Path("out/review")


def play(args) -> None:
    for world in map(Path, args.maps):
        place = OUT / args.tag
        place.mkdir(parents=True, exist_ok=True)
        name = f"{world.name}_{args.seed}"

        def tell(text: str, game: dict) -> None:
            print(text, flush=True)
            (place / f"{name}.json").write_text(json.dumps(game), "utf-8")
        game = review.play(world, args.seed, args.months, keep=place / name if args.keep else None, tell=tell)
        tell(f"{game['seconds']} seconds", game)
        text = review.overview(game, blunders.warnings(game))
        (place / f"{name}.txt").write_text(text, "utf-8")
        print(text, flush=True)


def games(args) -> list[dict]:
    return [json.loads(f.read_text("utf-8")) for f in sorted((OUT / args.tag).glob("*.json")) if args.map in f.name]


def warn(args) -> None:
    found = defaultdict(list)
    for g in games(args):
        for w in blunders.warnings(g):
            if args.nation in (0, w.nation) and args.kind in w.kind:
                found[w.kind].append(f"{g['map']} {gamedata.nation(w.nation).name} month {w.month}: {w.text}")
    for kind, rows in sorted(found.items(), key=lambda x: -len(x[1])):
        print(f"{len(rows)} x {kind}, in {len({r.split(' month ')[0] for r in rows})} nations")
        for r in rows[:args.examples]:
            print("   ", r)


def compare(args) -> None:
    """How often each warning comes up per hundred nation-months, before and after a change."""
    rates = {}
    for args.tag in args.tags:
        played = games(args)
        months = sum(len(m) for g in played for m in g["nations"].values()) or 1
        rates[f"{args.tag} ({months})"] = {k: 100 * n / months for k, n in Counter(w.kind for g in played for w in blunders.warnings(g)).items()}
    print(" " * 46, *(f"{tag:>18}" for tag in rates))
    for kind in blunders.RULES:
        if any(kind in row for row in rates.values()):
            print(f"{kind:46}", *(f"{row.get(kind, 0):18.1f}" for row in rates.values()))


def read(args) -> None:
    first, _, last = args.months.partition("-")
    for g in games(args):
        for s in g["nations"].get(str(args.nation), []):
            if int(first) <= s["month"] <= int(last or first):
                print(review.page(g, args.nation, s["month"]))
                rows = Counter(f"{w.kind}: {w.text}" for w in blunders.warnings(g) if (w.nation, w.month) == (args.nation, s["month"]))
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
