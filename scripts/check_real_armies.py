"""Is the bot's chance right for its own armies, on attacks it made and on those it refused? bot_lab/real_armies.py has the rule.

    python scripts/check_real_armies.py draw out/expansion/nuke_27dec.json out/expansion/nuke_picked.json      # the list of fights, and 40 to repeat
    python scripts/check_real_armies.py fight --now 300                                                       # so many of them in the real game
    python scripts/check_real_armies.py judge                                                                 # plays nothing
    python scripts/check_real_armies.py again (the same games)      # the attacks made, those refused and those under the bar, with our dominion and without
    python scripts/check_real_armies.py lands --turns out/real_armies/turns    # which lands had our dominion, from saved turns. Plays nothing
    python scripts/check_real_armies.py weigh (the same games)      # each counted by how often such lands had our dominion. Plays nothing
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from claudeminions.battles import staged_battles  # noqa: E402
from claudeminions.bot_lab import army_drills, dominion_of_lands, real_armies  # noqa: E402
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


def again(args: argparse.Namespace, lot: list[real_armies.Attack], which: str) -> list[real_armies.Attack]:
    """As the bot draws them up: the attacks made, those refused, or all in the records that the bar of the first months stopped."""
    some = [a for a in lot if a.side == which] if which != "bar" else [a for a in real_armies.pool(args.games, args.maps)[0] if a.why == real_armies.BAR]
    return [real_armies.by_the_bot(a, kinds) for a, kinds in zip(some, real_armies.scouted(args.games, some))]


def weigh(args: argparse.Namespace, lot: list[real_armies.Attack]) -> None:
    lands = json.loads(args.lands.read_text("utf-8"))
    for which in (real_armies.MADE, real_armies.REFUSED, "bar"):
        won, some = [defaultdict(list), defaultdict(list)], again(args, lot, which)
        for i, (name, dominion) in enumerate((("with", True), ("without", False))):
            for book in args.list.parent.glob(f"{which}_{name}_*.jsonl"):
                for x in real_armies.results(some, book, dominion):
                    won[i][x.attack].append(x.won)
        rows = [(a, far, *(sum(w[a]) / len(w[a]) for w in won)) for a, far in zip(some, real_armies.distances(args.games, args.maps, some)) if all(w[a] for w in won)]
        print(f"\n{which.upper()}: {len(some)} attacks, {len(rows)} fought both ways. Won minus the bot's chance, in points, ± two standard errors")
        names = {n: game_tables.nation(n).name for n in {a.nation for a, *_ in rows}}
        groups = {"all": lambda a: True, "months 1-4": lambda a: a.month <= 4, "months 5-12": lambda a: a.month > 4,
                  **{f"{10 * t}-{10 * t + 10}%": lambda a, t=t: real_armies.tenth(a.bot) == t for t in range(10)},
                  **{f"months 1-4, {10 * t}-{10 * t + 10}%": lambda a, t=t: a.month <= 4 and real_armies.tenth(a.bot) == t for t in range(10)},
                  **{f"{n}{x}": lambda a, n=n, m=m: names[a.nation] == n and a.month <= m for n in ("Jotunheim", "Caelum") for x, m in (("", 12), (", months 1-4", 4))}}
        for name, of in groups.items():
            if any(of(a) for a, *_ in rows):
                print(f"  {name:24}{real_armies.weighed(rows, lands, of)}")


def fight(args: argparse.Namespace, lot: list[real_armies.Attack], book: Path, dominion: bool = True) -> None:
    staged_battles.AT_ONCE = args.workers
    place = army_drills.Range(args.world, book, exact=True, dominion=dominion)
    left = [a for a in lot if (a.army, a.foe) not in place.known]
    place.meet((army_drills.Army.read("", a.army), army_drills.Garrison.read(a.foe)) for a in left[:args.now])
    print(f"{place.failed} fights could not be staged. Refused, by cause: {dict(Counter(r.spoiled for r in place.stage.refused))}")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("what", choices=("draw", "fight", "judge", "again", "lands", "weigh"))
    p.add_argument("games", nargs="*", type=Path, help="recorded games to draw from")
    p.add_argument("--maps", type=Path, default=Path("out/mapnuke"))
    p.add_argument("--fights", type=int, default=1000)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--now", type=int, help="stop after so many new ones")
    p.add_argument("--lands", type=Path, default=Path("out/real_armies/lands.json"), help="which lands had our dominion: written by lands, read by weigh")
    p.add_argument("--turns", type=Path, default=Path("out/real_armies/turns"), help="lands: a folder of saved turns, see bot_lab/dominion_of_lands.py")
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
    if args.what == "lands":
        rows = dominion_of_lands.read(args.turns, args.maps)
        args.lands.write_text(json.dumps(rows), "utf-8")
        for side in (real_armies.MADE, real_armies.REFUSED):
            some = [r["own"] for r in rows if r["side"] == side]
            print(f"{side}: {sum(some)} of {len(some)} lands had our dominion")
        return
    lot = real_armies.read(args.list)
    if args.what == "again":
        for which, times in ((real_armies.MADE, 1), (real_armies.REFUSED, 1), ("bar", 3)):
            for time in range(times):
                for dominion in (True, False):
                    fight(args, again(args, lot, which), book.with_name(f"{which}_{'with' if dominion else 'without'}_{time}.jsonl"), dominion)
        return
    if args.what == "weigh":
        weigh(args, lot)
        return
    if args.what == "fight":
        fight(args, lot, book)
    show(real_armies.results(lot, book))


if __name__ == "__main__":
    main()
