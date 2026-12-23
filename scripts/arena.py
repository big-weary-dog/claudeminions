"""Let the real Dominions 6 play on a forged map, computer against computer.

    python scripts/arena.py war --seed 7 --turns 30 --out wars/seven
    python scripts/arena.py fair --seed 7 --games 12 --out wars/seven
    python scripts/arena.py score wars/seven wars/eight

war    plays one war and writes replay.json, replay.gif and the story.
fair   plays every nation from every start and says whether the starts are equal.
       Run it again with the same --out to carry on where it stopped.
score  checks the forge's own balance numbers against finished "fair" folders.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import fields
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pforge.arena import GameLog, analyse, compare, ready, tournament          # noqa: E402
from pforge.arena.replay import save_gif, war                                 # noqa: E402
from pforge.core.config import MapConfig                                      # noqa: E402
from pforge.evaluate import evaluate                                          # noqa: E402
from pforge.pipeline import forge_one                                         # noqa: E402

PREDICTIONS = {"balance score": lambda p: p["standing"], "opening simulation": lambda p: p["relative"]["opening income"],
               "ring gold": lambda p: p["relative"]["ring gold"], "territory": lambda p: p["relative"]["territory value"]}


def world_from(settings: dict):
    return forge_one(MapConfig(**settings))


def settings_from(args) -> dict:
    return {"seed": args.seed, "players": args.players, "provinces_per_player": args.provinces, "candidates": 1,
            "winter": False, "underworld": args.underworld}


def reporter():
    last = [0.0]

    def say(part: float, text: str = "") -> None:
        if time.time() - last[0] > 5:
            last[0] = time.time()
            print(f"{part:4.0%}  {text}", flush=True)
    return say


def play_war(args) -> None:
    world = world_from(settings_from(args))
    replay = war(world, reporter(), args.turns)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "replay.json").write_text(json.dumps(replay), "utf-8")
    save_gif(replay, world, args.out / "replay.gif")
    print(f"\n{world.name}. {replay['note']}\n\n{' '.join(replay['story'])}\n\nSaved in {args.out}")


def play_fair(args) -> None:
    settings = settings_from(args) | {"province_px": 90}
    args.out.mkdir(parents=True, exist_ok=True)
    world = world_from(settings)
    note = args.out / "world.json"
    if not note.exists():                       # keep the first: it describes the map the games were played on
        note.write_text(json.dumps({"settings": settings, "players": evaluate(world).to_dict()["players"]}), "utf-8")
    result, logs = tournament(world, args.games, args.turns, seed=args.seed, workers=args.at_once,
                              out=args.out, progress=reporter())
    show(result)
    print(f"{sum(g.seconds for g in logs) / len(logs):.0f} seconds a game on average.")


def show(result) -> None:
    print(f"\n{result.verdict} ({result.games} games, scored by {result.metric})")
    print("\n".join(f"  {line}" for line in result.starts))
    if result.dropped:
        print(f"  {result.dropped} games left out, because a set only counts when it is complete.")
    for problem in result.problems:
        print(f"  {problem}")
    if result.games_needed:
        print(f"  About {result.games_needed} games should settle it.")


def score_folders(args) -> None:
    predicted, measured = {k: [] for k in PREDICTIONS}, []
    for folder in args.folders:
        logs = [GameLog.from_dict(json.loads(f.read_text("utf-8"))) for f in sorted(folder.glob("game*.json"))]
        result = analyse(logs, args.metric)
        if not result.effects:
            print(f"{folder}: no complete set of games, skipped.")
            continue
        players = json.loads((folder / "world.json").read_text("utf-8"))["players"]
        measured.append(result.effects)
        for name, pick in PREDICTIONS.items():
            predicted[name].append([pick(p) for p in players])
        print(f"{folder}:", end="")
        show(result)
    if not measured:
        sys.exit("Nothing to compare.")
    print("\nDo the forge's own numbers predict the games?")
    for name, values in predicted.items():
        c = compare(values, measured)
        if c["r"] is None:
            print(f"  {name}: {c['text']}")
        else:
            print(f"  {name}: r = {c['r']:+.2f} (between {c['low']:+.2f} and {c['high']:+.2f}, {c['starts']} starts). {c['text']}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="what", required=True)
    for name, run, turns in (("war", play_war, 30), ("fair", play_fair, 25)):
        p = sub.add_parser(name)
        p.set_defaults(run=run)
        p.add_argument("--seed", type=int, default=1)
        p.add_argument("--players", type=int, default=4)
        p.add_argument("--provinces", type=int, default=12, help="provinces per player")
        p.add_argument("--turns", type=int, default=turns)
        p.add_argument("--underworld", action="store_true")
        p.add_argument("--out", type=Path, required=True)
        if name == "fair":
            p.add_argument("--games", type=int, default=12)
            p.add_argument("--at-once", type=int, default=3, help="games side by side, at most 3")
    p = sub.add_parser("score")
    p.set_defaults(run=score_folders)
    p.add_argument("folders", type=Path, nargs="+")
    p.add_argument("--metric", default="income", choices=["income", "provinces", "army"])
    args = parser.parse_args()
    if args.what != "score" and (why := ready()):
        sys.exit(why)
    try:
        args.run(args)
    except (RuntimeError, ValueError, OSError) as exc:
        sys.exit(str(exc))


assert {"seed", "players", "underworld"} <= {f.name for f in fields(MapConfig)}

if __name__ == "__main__":
    main()
