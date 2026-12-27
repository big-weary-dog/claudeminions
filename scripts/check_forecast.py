"""Is the stated chance to win right? Fights thousands of armies against garrisons in the real game, over the whole range of stated chances.

    python scripts/check_forecast.py fight                          # 4,000 fights and the verdict; again: goes on where it stopped
    python scripts/check_forecast.py fight --now 500                # only so many of them this time
    python scripts/check_forecast.py fight --casters --fights 1000  # garrisons with a mage or priest, kept apart and without a say
    python scripts/check_forecast.py judge                          # today's forecast on the fights that are there. Plays nothing

The rule, for each tenth of stated chance and each sort of our troops: OFF if won minus said is beyond 10 points and its margin together.
Exit code 1 if anything is off, 2 if there are too few fights to say. Run it before merging a change to the forecast, with another --seed than
the last one, and after every update of Dominions, with a new --book. The fights stay in out/.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from claudeminions.battles import staged_battles  # noqa: E402
from claudeminions.bot_lab import army_drills, forecast_check  # noqa: E402
from claudeminions.dominions import game_tables  # noqa: E402


def tell_refused(place: army_drills.Range) -> None:
    """Fights that others than those ordered fought, by cause, with those of earlier runs."""
    kept = place.book.with_suffix(".refused.jsonl")
    with kept.open("a", encoding="utf-8") as out:
        for r in place.stage.refused:
            who = [{s: dict(n) for s, n in side.items()} for side in (r.missing, r.strangers)]
            out.write(json.dumps({"why": r.spoiled, "province": r.battle.province, "won": r.battle.winner == staged_battles.LEFT, "missing": who[0], "strangers": who[1]}) + "\n")
    rows = [json.loads(line) for line in kept.read_text("utf-8").splitlines()]
    print(f"{len(rows)} tries refused so far:")
    for why, n in Counter(r["why"] for r in rows).most_common():
        print(f"  {why}: {n}, won {sum(r['won'] for r in rows if r['why'] == why)}")


def show(book: Path) -> int:
    lot = forecast_check.read(book) if book.exists() else []
    lines, right = forecast_check.judge(lot)
    print(f"{len(lot)} fights. Won minus said, in points, ± two standard errors by types of garrison:")
    for x in lines:
        print(f"{x}   {x.verdict}")
    if lines:
        print("Garrisons as met in games, and the same types in other numbers, without a say:")
        for x in forecast_check.lines([j for j in lot if not forecast_check.casters(j.foe)], forecast_check.origin):
            print(x)
    if magic := [j for j in lot if forecast_check.casters(j.foe)]:
        print("Garrisons with a mage or priest, without a say:")
        for x in forecast_check.lines(magic, forecast_check.tenth):
            print(x)
    off = [x.group for x in lines if x.verdict == "OFF"]
    print("PASS" if right else f"FAIL: {', '.join(off)}" if off else "Too few fights to say.")
    return 0 if right else 1 if off else 2


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("what", choices=("fight", "judge"))
    p.add_argument("--fights", type=int, default=4000, help="about 400 for each tenth of stated chance")
    p.add_argument("--now", type=int, help="stop after so many new ones")
    p.add_argument("--casters", action="store_true", help="fight garrisons with a mage or priest instead of those without")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--book", type=Path, default=Path("out/forecast_check/fights.jsonl"))
    p.add_argument("--world", type=Path, default=Path("out/Forge_Test"))
    p.add_argument("--workers", type=int, default=2, help="games side by side")
    args = p.parse_args()
    if args.what == "fight":
        staged_battles.AT_ONCE = args.workers
        try:
            place = army_drills.Range(args.world, args.book, exact=True)
            pairs = forecast_check.draw(random.Random(args.seed), args.fights, args.casters)
            left = [(a, g) for a, g in pairs if (a.key, g.key) not in place.known]
            place.meet(left[:args.now])
        except (army_drills.DrillError, staged_battles.StageError, game_tables.DataError, OSError) as e:
            sys.exit(str(e))
        tell_refused(place)
        print(f"{place.failed} fights could not be staged and are left out. {max(0, len(left) - (args.now or len(left)))} are still to be fought.")
    sys.exit(show(args.book))


if __name__ == "__main__":
    main()
