"""Is a decision worth what the bot thinks it is? Real games are played on from the same month twice, with and without it.

    python scripts/fork.py play --maps out/mapnuke/big_a --seeds 1 --change dealing=weighed --tag deals
    python scripts/fork.py show deals

--at gives the months in which the change is tried, each in a copy of the game, and --after how many months are then played as usual.
`show` holds what was promised against what came of it. Nations that did nothing else that month show what luck alone does.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from multiprocessing import Pool
from pathlib import Path
from statistics import mean, stdev

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import growth                                                               # noqa: E402
from pforge.lab import fork                                                 # noqa: E402

OUT = ROOT / "out" / "fork"


def one(job: tuple) -> dict:
    world, seed, at, after, change, usual = job
    try:
        return {"rows": fork.play(Path(world), seed, at, after, change, usual)}
    except Exception as exc:                        # one broken game must not take the others down with it
        return {"rows": [], "failed": f"{Path(world).name} seed {seed}: {type(exc).__name__}: {exc}"}


def play(args) -> None:
    jobs = [(m, s, args.at, args.after, dict(args.change), dict(args.usual)) for s in args.seeds for m in args.maps]
    rows, failed = [], []
    OUT.mkdir(parents=True, exist_ok=True)
    with Pool(min(args.workers, len(jobs))) as pool:
        for got in pool.imap_unordered(one, jobs):
            rows += got["rows"]
            failed += [got["failed"]] if "failed" in got else []
            print(got.get("failed") or f"{len(got['rows'])} nations compared, {sum(r['changed'] for r in got['rows'])} with other orders", flush=True)
            growth.write_whole(OUT / f"{args.tag}.json", json.dumps({"change": dict(args.change), "failed": failed, "rows": rows}))
    show([args.tag])


def gain(row: dict, what: str, month: int = -1) -> float:
    return row["with"][month][what] - row["without"][month][what]


def said(name: str, xs: list[float]) -> str:
    return f"{name} {mean(xs):+.2f} ± {2 * stdev(xs) / len(xs) ** .5:.2f}" if len(xs) > 1 else f"{name} too few"


def show(tags: list[str]) -> None:
    for tag in tags:
        rows = json.loads((OUT / f"{tag}.json").read_text(encoding="utf8"))["rows"]
        new = [r for r in rows if r["changed"]]
        print(f"\n{tag}: with the change less without it, margins are two standard errors")
        for name, some in (("other orders", new), ("same orders, only luck", [r for r in rows if not r["changed"]])):
            print(f"  {name}, {len(some)}:", ", ".join(said(k, [gain(r, k) for r in some]) for k in ("lands", "soldiers", "heads", "gold", "mages")) if some else "")
        if len(new) > 1:
            print("  lands by month after:", ", ".join(said(str(i + 1), [gain(r, "lands", i) for r in new]) for i in range(len(new[0]["with"]))))
        ranked = sorted((r for r in new if r["promised"]), key=lambda r: r["promised"])
        for i in range(3 if len(ranked) > 8 else 0):
            some = ranked[i * len(ranked) // 3:(i + 1) * len(ranked) // 3]
            print(f"  promised {mean(r['promised'] for r in some):5.0f} gold, {len(some)}:", said("lands", [gain(r, "lands") for r in some]))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="do", required=True)
    p = sub.add_parser("play")
    p.add_argument("--maps", nargs="+", required=True)
    p.add_argument("--seeds", nargs="+", type=int, default=[1])
    p.add_argument("--at", nargs="+", type=int, default=[3, 4, 5, 6, 7, 8])
    p.add_argument("--after", type=int, default=4)
    p.add_argument("--change", nargs="+", type=growth.setup, required=True, metavar="NAME=VALUE", help="what is different in that one month")
    p.add_argument("--usual", nargs="*", type=growth.setup, default=[], metavar="NAME=VALUE", help="how everybody plays otherwise, if not as today")
    p.add_argument("--workers", type=int, default=3)
    p.add_argument("--tag", required=True)
    p = sub.add_parser("show")
    p.add_argument("tags", nargs="+")
    args = ap.parse_args()
    play(args) if args.do == "play" else show(args.tags)


if __name__ == "__main__":
    main()
