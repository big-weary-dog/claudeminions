"""Is the bot's chance right for its own armies, on attacks it made and on those it refused? bot_lab/real_armies.py has the rule.

    python scripts/check_real_armies.py draw out/expansion/nuke_27dec.json out/expansion/nuke_picked.json      # the list of fights, and 40 to repeat
    python scripts/check_real_armies.py fight --now 300                                                       # so many of them in the real game
    python scripts/check_real_armies.py judge                                                                 # plays nothing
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
from claudeminions.bot_lab import army_drills, real_armies  # noqa: E402
from claudeminions.dominions import game_tables  # noqa: E402

CHANCES = {"bot": "THE BOT'S CHANCE, from its scout report", "true": "THE TRUE-GARRISON CHANCE, which the bot never saw"}


def show(lot: list[real_armies.Fought]) -> None:
    for side in (real_armies.MADE, real_armies.REFUSED):
        some = [x for x in lot if x.attack.side == side]
        for chance, title in CHANCES.items():
            print(f"\nAttacks {side}: {len(some)} fights against {title}. Won minus said, in points, ± two standard errors")
            for group in real_armies.GROUPS:
                print(f" {group}")
                for x in real_armies.table(some, chance, group):
                    print(f"  {x}   {x.verdict}")
    both = [x for x in lot if x.attack.won_then is not None]
    if both:
        print(f"\nThe {len(both)} attacks made: won {sum(x.attack.won_then for x in both) / len(both):.0%} in the recorded game, {sum(x.won for x in both) / len(both):.0%} staged, "
              f"the same end in {sum(x.attack.won_then == x.won for x in both) / len(both):.0%}")


def fight(args: argparse.Namespace, lot: list[real_armies.Attack], book: Path) -> None:
    staged_battles.AT_ONCE = args.workers
    place = army_drills.Range(args.world, book, exact=True)
    left = [a for a in lot if (a.army, a.foe) not in place.known]
    place.meet((army_drills.Army.read("", a.army), army_drills.Garrison.read(a.foe)) for a in left[:args.now])
    print(f"{place.failed} fights could not be staged. Refused, by cause: {dict(Counter(r.spoiled for r in place.stage.refused))}")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("what", choices=("draw", "fight", "judge"))
    p.add_argument("games", nargs="*", type=Path, help="recorded games to draw from")
    p.add_argument("--maps", type=Path, default=Path("out/mapnuke"))
    p.add_argument("--fights", type=int, default=1000)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--now", type=int, help="stop after so many new ones")
    p.add_argument("--list", type=Path, default=Path("out/real_armies/list.jsonl"))
    p.add_argument("--world", type=Path, default=Path("out/Forge_Test"))
    p.add_argument("--workers", type=int, default=2, help="games side by side")
    args = p.parse_args()
    book, repeats = args.list.with_name("fights.jsonl"), args.list.with_name("repeat_40.json")
    if args.what == "draw":
        dice = random.Random(args.seed)
        lot, left_out = real_armies.pool(args.games, args.maps)
        some = real_armies.draw(dice, lot, args.fights)
        real_armies.save(some, args.list)
        few = real_armies.repeated(dice, some)
        repeats.write_text(json.dumps([{"army": a.army, "foe": a.foe} for a in few]), "utf-8")                  # as repeat_fights.py reads it
        print(f"{len(lot)} attacks to draw from. Left out: {dict(left_out)}")
        for name, part in (("to draw from", lot), ("drawn", some), ("to repeat", few)):
            for side in (real_armies.MADE, real_armies.REFUSED):
                of = [a for a in part if a.side == side]
                for chance in CHANCES:
                    n = Counter(real_armies.tenth(getattr(a, chance)) for a in of)
                    print(f"{name:13}{side:8} by tenths of {chance:5} {[n[i] for i in range(10)]} {len(of)}")
        print("Why refused, among those drawn:", dict(Counter(a.why for a in some if a.why).most_common()))
        return
    lot = real_armies.read(args.list)
    if args.what == "fight":
        fight(args, lot, book)
    show(real_armies.results(lot, book))


if __name__ == "__main__":
    main()
