"""Look over our bots' shoulders: play a real game, write the board down every month, and print what looks like a blunder.

    python scripts/review.py play --maps out/mapnuke/nuke_a --seed 620001 --months 12 --tag before
    python scripts/review.py warn before                        # every kind of warning, how often, with examples
    python scripts/review.py read before --map nuke_a --nation 60 --months 3-8      # the board in words, about 600 words a month

A language model or a person reads the pages; the warnings are for what was found once and should not be read for again.
Each game is a file in out/review/TAG with its overview and pages beside it.
"""
from __future__ import annotations

import argparse
import ctypes
import json
import os
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

from pforge.players import gamedata, review                                    # noqa: E402

OUT = Path("out/review")


def free() -> float:
    """Gigabytes of memory that nobody uses."""
    if os.name != "nt":
        return os.sysconf("SC_AVPHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") / 2 ** 30
    state = (ctypes.c_ulonglong * 8)()
    ctypes.cast(state, ctypes.POINTER(ctypes.c_ulong))[0] = ctypes.sizeof(state)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(state))
    return state[2] / 2 ** 30


def play(args) -> None:
    for world in map(Path, args.maps):
        while free() < args.free:
            print(f"\rwaiting for {args.free} GB of memory, {free():.1f} are free ", end="", flush=True)
            time.sleep(10)
        place = OUT / args.tag
        place.mkdir(parents=True, exist_ok=True)
        name = f"{world.name}_{args.seed}"

        def tell(text: str, game: dict) -> None:
            print(text, flush=True)
            (place / f"{name}.json").write_text(json.dumps(game), "utf-8")
        game = review.play(world, args.seed, args.months, keep=place / name if args.keep else None, tell=tell)
        tell(f"{game['seconds']} seconds", game)
        (place / f"{name}.txt").write_text(review.overview(game), "utf-8")
        print(review.overview(game), flush=True)


def games(args) -> list[dict]:
    return [json.loads(f.read_text("utf-8")) for f in sorted((OUT / args.tag).glob("*.json")) if args.map in f.name]


def warn(args) -> None:
    found = defaultdict(list)
    for g in games(args):
        for w in review.warnings(g):
            if args.nation in (0, w.nation) and args.kind in w.kind:
                found[w.kind].append(f"{g['map']} {gamedata.nation(w.nation).name} month {w.month}: {w.text}")
    for kind, rows in sorted(found.items(), key=lambda x: -len(x[1])):
        print(f"{len(rows)} x {kind}, in {len({r.split(' month ')[0] for r in rows})} nations")
        for r in rows[:args.examples]:
            print("   ", r)


def read(args) -> None:
    first, _, last = args.months.partition("-")
    for g in games(args):
        for s in g["nations"].get(str(args.nation), []):
            if int(first) <= s["month"] <= int(last or first):
                print(review.page(g, args.nation, s["month"]))
                rows = Counter(f"{w.kind}: {w.text}" for w in review.warnings(g) if (w.nation, w.month) == (args.nation, s["month"]))
                print("\nWARNINGS", *(rows or ["none"]), sep="\n", end="\n\n" + "-" * 80 + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parts = parser.add_subparsers(required=True)
    p = parts.add_parser("play")
    p.add_argument("--maps", nargs="+", required=True)
    p.add_argument("--seed", type=int, default=620001)
    p.add_argument("--months", type=int, default=12)
    p.add_argument("--tag", default="review")
    p.add_argument("--free", type=float, default=2.5, help="gigabytes of free memory to wait for before each game")
    p.add_argument("--keep", action="store_true", help="keep every turn and order file")
    p.set_defaults(run=play)
    p = parts.add_parser("warn")
    p.add_argument("tag")
    p.add_argument("--map", default="")
    p.add_argument("--nation", type=int, default=0)
    p.add_argument("--kind", default="")
    p.add_argument("--examples", type=int, default=3)
    p.set_defaults(run=warn)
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
