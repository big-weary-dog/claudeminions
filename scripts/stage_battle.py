"""Stage a fight in the real Dominions 6, with no window, and see who wins and where everyone stood.

    python scripts/stage_battle.py "40 30" "15 39" --times 20
    python scripts/stage_battle.py "20 Warden of Avalon line" "8 437 box 5 0" --bless 2

An army is one or more squads with commas between them: how many, which troops (a number, or a name that only one type has), and then, if you like, the formation,
how far ahead, how far sideways, the order and the target: "20 Militia line 3 -4 hold and attack/closest".
--times repeats the fight and counts who wins. --bless shows where everyone stood after that many rounds (sacred troops only).
"""
from __future__ import annotations

import argparse
import sys
import tempfile
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from claudeminions.battles.staged_battles import LEFT, Fight, Stage, StageError, picture  # noqa: E402
from claudeminions.bot_lab.army_drills import DrillError, squads  # noqa: E402
from claudeminions.dominions import game_tables  # noqa: E402


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("left")
    p.add_argument("right")
    p.add_argument("--world", type=Path, default=Path("out/Forge_Test"), help="a map to fight on")
    p.add_argument("--times", type=int, default=1)
    p.add_argument("--guards", type=int, default=0, help="province defence on the right")
    p.add_argument("--bless", type=int, choices=range(5), help="show the squares after this many rounds")
    args = p.parse_args()
    try:
        with tempfile.TemporaryDirectory(prefix="stage_", ignore_cleanup_errors=True) as folder:
            fight = Fight(squads(args.left), squads(args.right), args.guards, args.bless)
            results = Stage(args.world, Path(folder), exact=False).fight([fight] * args.times)
    except (DrillError, StageError, game_tables.DataError, OSError) as e:
        sys.exit(str(e))
    won = Counter("left" if r.battle.winner == LEFT else "right" for r in results)
    print(f"The left wins {won['left']} and the right {won['right']} of {len(results)}.")
    for side in ("left", "right"):
        if short := [r.missing[side] for r in results if r.missing.get(side)]:
            print(f"In {len(short)} of them fewer fought on the {side} than were ordered. Missing in the first: "
                  + ", ".join(f"{n} {game_tables.kind(k).name} ({k})" for k, n in short[0].items()))
    if args.bless is not None:
        print(picture(results[0]))


if __name__ == "__main__":
    main()
