"""Does a changed bot still give the same orders? For work on the code that is meant to change nothing.

    python scripts/same.py record --maps out/mapnuke/nuke_a out/mapnuke/nuke_b      # once: plays a game on each map and keeps every month
    python scripts/same.py check 47484d6                                            # the bot of that commit against the one here
    python scripts/same.py check 47484d6 --now '{"plan": "alone"}'                  # what another version of a part changes

Both bots get the same turn files and the same memory, month by month, and also as other tempers, with commanders who are taken and with
errands from a player. Every order, note, order file and memory has to be the same.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import pickle
import subprocess
import sys
import tarfile
import tempfile
import time
from collections import Counter
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CODE = os.environ.get("BOT_CODE", str(ROOT))                  # whose bot this process runs
sys.path.insert(0, CODE)
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")            # numpy sets aside a gigabyte for each process otherwise

from pforge.players.bots import Bot                                           # noqa: E402

try:
    from pforge.players.brain.temper import STEWARD, TEMPERS, tuned
except ImportError:                                           # the bot from before it had parts
    from pforge.players.bots import STEWARD, TEMPERS
    from pforge.players.dials import tuned

try:
    from pforge.players.view import View
except ImportError:                                           # the bot from before the view had its own module
    from pforge.players.captain import View

KEPT = ROOT / "out" / "same"
SET = json.loads(os.environ.get("BOT_SET", "{}"))              # settings on top of all others
SEATS = ("steward", "raider", "steward", "schemer", "turtle", "reveller", "zealot", "sage")
OTHER = {"nerve": 0.9, "split": False, "gather": 2, "tailor": 0.5, "play": 0.5, "shape": "box", "fort_month": 3, "unseen_care": 1.0}


def temper(name: str):
    return STEWARD if name == "steward" else TEMPERS[name]


def record(args) -> None:
    from pforge.players.match import Match
    try:
        from pforge.lab import trial
    except ImportError:                                       # the bot from before the lab
        from pforge.players import trial
    KEPT.mkdir(parents=True, exist_ok=True)
    for at, world in enumerate(map(Path, args.maps)):
        who, months = trial.nations(world, args.seed), []
        with tempfile.TemporaryDirectory(prefix="same_", ignore_cleanup_errors=True) as place:
            match = Match.create(Path(place) / "game", world, who, seed=args.seed, own_god=False)
            bots = {n: Bot(temper(SEATS[(i + at) % len(SEATS)]), args.seed + n, {}) for i, n in enumerate(who)}
            for _ in range(args.months):
                turns = {}
                for n, bot in bots.items():
                    view = match.view(n)
                    if view.mine:
                        turns[n] = {"file": match.turn_file(n).read_bytes(), "home": view.home, "silent": view.silent,
                                    "temper": bot.temper.name, "seed": bot.seed, "memory": deepcopy(bot.memory)}
                        bot.turn(view)
                        match.save(view)
                done = match.host(replays=False)
                months.append({"turns": turns, "battles": done.battles})
                print(world.name, "month", done.turn - 1, {n: len(match.view(n).mine) for n in turns}, done.ended, flush=True)
                if done.ended:
                    break
                for n in turns:
                    bots[n].learn(n, done.battles)
            g = match.ground
            (KEPT / f"{world.name}_{args.seed}.pickle").write_bytes(pickle.dumps({"ground": (g.links, g.blocked, g.names, g.borders), "months": months}))


def ways(turn: dict, view) -> list[tuple]:
    """How this month is played: as it was, and in some other ways. (temper, seed, memory, taken, apart)"""
    names, seed = [*TEMPERS, "steward"], turn["seed"]
    people = [c.number for c in view.orders.commanders]
    rival = next((h for h in view.holders.values() if h > 4 and h != view.orders.nation), 0)
    beside = sorted({n for m in view.mine for n in view.near(m)} - view.mine)
    told = turn["memory"] | ({"bold": beside[0], "aim": beside[-1], "foes": [rival]} if beside else {})
    return [(temper(turn["temper"]), seed, turn["memory"], (), ()),
            (temper(names[(seed + view.orders.turn) % len(names)]), seed + 100, turn["memory"], (), ()),
            (STEWARD, seed + 200, told, people[::4], people[1::4]),
            (tuned(STEWARD, OTHER), seed + 300, turn["memory"], (), ())]


def replay(args) -> None:
    """Everything the bot of this process does in the recorded months, as JSON."""
    out, seconds = {}, 0.0
    with tempfile.TemporaryDirectory(prefix="same_") as place:
        for kept in sorted(KEPT.glob("*.pickle")):
            game = pickle.loads(kept.read_bytes())
            for month in game["months"]:
                for n, turn in month["turns"].items():
                    file = Path(place) / "turn.trn"
                    file.write_bytes(turn["file"])

                    def look():
                        view = View(file, *game["ground"])
                        view.home, view.silent = turn["home"], set(turn["silent"])
                        return view
                    for i, (who, seed, memory, taken, apart) in enumerate(ways(turn, look())):
                        view, bot = look(), Bot(tuned(who, SET), seed, json.loads(json.dumps(memory)))
                        began = time.perf_counter()
                        notes = bot.turn(view, set(taken), set(apart))
                        seconds += time.perf_counter() - began
                        after = deepcopy(bot.memory)
                        bot.learn(n, month["battles"])
                        out[f"{kept.stem} nation {n} month {view.orders.turn} as {i} {who.name}"] = {
                            "orders": getattr(bot, "month", bot).given, "notes": notes, "memory": after, "learnt": bot.memory,
                            "file": hashlib.sha1(view.orders.data()).hexdigest()}
    Path(args.out).write_text(json.dumps({"months": out, "seconds": seconds}), "utf-8")


def check(args) -> None:
    results = []
    with tempfile.TemporaryDirectory(prefix="same_") as place:
        old = Path(place) / "old"
        tar = subprocess.run(["git", "-C", str(ROOT), "archive", args.commit, "pforge"], capture_output=True, check=True).stdout
        tarfile.open(fileobj=io.BytesIO(tar)).extractall(old, filter="data")
        for code, settings in ((old, args.was), (ROOT, args.now)):
            to = Path(place) / "out.json"
            subprocess.run([sys.executable, __file__, "replay", str(to)], env=os.environ | {"BOT_CODE": str(code), "BOT_SET": json.dumps(settings)}, check=True)
            results.append(json.loads(to.read_text("utf-8")))
    before, now = results
    wrong = [(k, part) for k, had in before["months"].items() for part, x in had.items() if now["months"].get(k, {}).get(part) != x]
    for k, part in wrong[:args.show]:
        a, b = before["months"][k][part], now["months"].get(k, {}).get(part)
        print(f"{k}: {part} differ")
        if isinstance(a, dict) and isinstance(b, dict):
            a, b = ({x: v for x, v in one.items() if other.get(x) != v} for one, other in ((a, b), (b, a)))
        elif isinstance(a, list) and isinstance(b, list):
            at = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
            a, b = a[at:at + 2], b[at:at + 2]
        print(f"  {args.commit}: {str(a)[:500]}\n  here: {str(b)[:500]}")
    months = before["months"]
    kinds = Counter(o["do"] for m in months.values() for o in m["orders"])
    print(f"{len({k.split(' as ')[0] for k in months})} months of {len({k.split()[2] for k in months})} nations, each played in several ways, {len(months)} in all: {sum(kinds.values())} orders and "
          f"{sum(len(m['notes']) for m in months.values())} notes. Seconds for each month: {before['seconds'] / len(months):.3f} before, {now['seconds'] / len(months):.3f} now.")
    print("  " + ", ".join(f"{k} {n}" for k, n in kinds.most_common()))
    print(f"DIFFERENT: {len({k for k, _ in wrong})} months, in " + ", ".join(f"{part} {n}" for part, n in Counter(part for _, part in wrong).most_common()) if wrong else "All the same.")
    sys.exit(bool(wrong))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(required=True)
    p = sub.add_parser("record")
    p.add_argument("--maps", nargs="+", required=True)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--months", type=int, default=14)
    p.set_defaults(run=record)
    p = sub.add_parser("check")
    p.add_argument("commit")
    p.add_argument("--show", type=int, default=5, help="how many differences to print")
    p.add_argument("--was", type=json.loads, default={}, help='settings for the bot of that commit, like {"nerve": 1.0}')
    p.add_argument("--now", type=json.loads, default={}, help="settings for the bot here")
    p.set_defaults(run=check)
    p = sub.add_parser("replay")
    p.add_argument("out")
    p.set_defaults(run=replay)
    args = ap.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
