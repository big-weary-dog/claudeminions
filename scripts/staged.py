"""Stage a fight in the real Dominions 6, with no window, and see who wins and where everyone stood.

    python scripts/staged.py "40 Militia" "15 Heavy Infantry" --times 20
    python scripts/staged.py "20 Warden of Avalon line" "8 Jotun Herse box 5 0" --bless 2

An army is one or more squads with commas between them: how many, which troops (a name or a number), and then, if you like, the formation,
how far ahead, how far sideways, the order and the target: "20 Militia line 3 -4 hold and attack/closest".
--times repeats the fight and counts who wins. --bless shows where everyone stood after that many rounds (sacred troops only).
"""
from __future__ import annotations

import argparse
import re
import sys
import tempfile
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pforge.players import codes, gamedata                                    # noqa: E402
from pforge.players.staged import LEFT, Fight, Squad, Stage, StageError, picture   # noqa: E402

SQUAD = re.compile(rf"(\d+) (.+?)(?: ({'|'.join(sorted(codes.FORMATIONS, key=len, reverse=True))}))?(?: (-?\d+) (-?\d+))?(?: ([a-z ]+)/([a-z ]+))?$")


def squads(text: str) -> list[Squad]:
    out = []
    for part in text.split(","):
        m = SQUAD.match(part.strip())
        if not m:
            raise StageError(f'"{part.strip()}" is not a squad. Write for example "20 Militia line".')
        kind = int(m[2]) if m[2].isdigit() else next((k.number for k in gamedata.kinds() if k.name.lower() == m[2].lower()), 0)
        if not kind:
            raise StageError(f"No troops are called {m[2]}.")
        out.append(Squad(kind, int(m[1]), m[3] or "box", int(m[4] or 0), int(m[5] or 0), m[6] or "attack", m[7] or "closest"))
    return out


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
            results = Stage(args.world, Path(folder)).fight([fight] * args.times)
    except (StageError, gamedata.DataError, OSError) as e:
        sys.exit(str(e))
    won = Counter("left" if r.battle.winner == LEFT else "right" for r in results)
    print(f"The left wins {won['left']} and the right {won['right']} of {len(results)}.")
    if args.bless is not None:
        print(picture(results[0]))


if __name__ == "__main__":
    main()
