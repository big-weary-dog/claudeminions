"""Draws and fights the staged battles that scripts/learn_staged_fights.py learns from. Starts the game; a few minutes for a thousand.

    python scripts/stage_fights_to_learn_from.py out/expansion/nuke_27dec.json out/expansion/base_27dec.json --to out/staged_fights/new.json

The games are records of scripts/measure_expansion.py, which are not in git. How the pairs are drawn is in claudeminions/bot_lab/fights_to_learn_from.py.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from claudeminions.battles import staged_battles  # noqa: E402
from claudeminions.bot_lab import fights_to_learn_from, real_armies  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("games", nargs="+", type=Path)
    ap.add_argument("--to", type=Path, required=True)
    ap.add_argument("--garrison", type=int, default=1400, help="fights drawn evenly by the true garrison")
    ap.add_argument("--report", type=int, default=1400, help="fights drawn evenly by the scout's report")
    ap.add_argument("--maps", nargs="+", type=Path, default=[Path("out/mapnuke"), Path("out/bench")], help="folders with the maps of those games")
    ap.add_argument("--world", type=Path, default=Path("out/Forge_Test"))
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--workers", type=int, default=2, help="games side by side")
    args = ap.parse_args()
    if args.to.exists():
        ap.error(f"{args.to} is there already.")
    met = []
    for file in args.games:
        world = json.loads(file.read_text("utf-8"))["games"][0]["map"]
        if not (folder := next((f for f in args.maps if (f / world).exists()), None)):
            ap.error(f"The map {world} of {file} is in none of the folders of --maps.")
        met += real_armies.pool([file], folder)[0]
    named = dict(zip(met, real_armies.scouted(args.games, met)))
    dice = random.Random(args.seed)
    lot = [x for by, many in ((fights_to_learn_from.GARRISON, args.garrison), (fights_to_learn_from.REPORT, args.report))
           for x in fights_to_learn_from.draw(dice, met, many, by, named.__getitem__)]
    print(f"{len(met)} recorded attacks, {len(lot)} new fights drawn", flush=True)
    staged_battles.AT_ONCE = args.workers
    rows = fights_to_learn_from.fight(lot, staged_battles.Stage(args.world, exact=False))
    args.to.parent.mkdir(parents=True, exist_ok=True)
    args.to.write_text(json.dumps(rows), "utf-8")
    print(f"{len(rows)} fought, {sum(r['won'] for r in rows)} won")


if __name__ == "__main__":
    main()
