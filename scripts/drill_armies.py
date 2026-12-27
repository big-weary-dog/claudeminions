"""Try armies out in many small staged battles in the real game, before playing with them. No window opens.

    python scripts/drill_armies.py rank 71                                   # what is Caelum's best buy? every troop alone and in twos
    python scripts/drill_armies.py rank 71 --alone --months 1
    python scripts/drill_armies.py tactics 71 "25 Spire Horn Warrior, 20 Spire Horn Archer line -5 0 fire/closest"
    python scripts/drill_armies.py versus 71 "25 Spire Horn Warrior line 5 0 hold and attack/closest" "25 Spire Horn Warrior box 5 9 fly and attack/commanders"
    python scripts/drill_armies.py garrisons out/expansion/some.json           # take the foes from other recorded games

The number is the nation's. An army is squads with commas between them: how many, which troops (a number, or a name that
only one of the nation's types has, or else only one of all), and then, if you like,
the formation, how far ahead, how far sideways, and order/target. At the end it may say who leads: "25 39 line led by 35+35". *tactics* tries every way to use the first squad.
All armies meet the same garrisons of independents. The first figure of each line is the share of their own gold that armies brought
through on average, counting a lost battle as nothing. Fights are kept in out/drills, so that asking again, or for more, is cheap.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from claudeminions.battles import staged_battles  # noqa: E402
from claudeminions.bot_lab import army_drills  # noqa: E402
from claudeminions.dominions import game_tables  # noqa: E402


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--world", type=Path, default=Path("out/Forge_Test"), help="a map to fight on; bigger ones hold more fights at once")
    p.add_argument("--book", type=Path, default=Path("out/drills/fights.jsonl"), help="where fights are kept")
    p.add_argument("--fights", type=int, default=48, help="foes for each army, or for those that get to the end of a ranking")
    p.add_argument("--workers", type=int, default=2, help="games side by side, each about 1.4 GB of memory")
    sub = p.add_subparsers(dest="what", required=True)
    rank = sub.add_parser("rank")
    rank.add_argument("nation", type=int)
    rank.add_argument("--months", type=int, default=2, help="how many months of everything the capital brings in to spend")
    rank.add_argument("--alone", action="store_true", help="no mixed armies")
    rank.add_argument("--first", type=int, default=8, help="foes in the first round")
    how = sub.add_parser("tactics")
    how.add_argument("nation", type=int)
    how.add_argument("army")
    two = sub.add_parser("versus")
    two.add_argument("nation", type=int)
    two.add_argument("one")
    two.add_argument("other")
    foes = sub.add_parser("garrisons")
    foes.add_argument("games", type=Path, nargs="+")
    foes.add_argument("--most", type=int, default=192)
    args = p.parse_args()
    staged_battles.AT_ONCE = args.workers
    try:
        if args.what == "garrisons":
            lot = army_drills.collect(args.games, most=args.most)
            army_drills.keep(lot)
            print(f"{len(lot)} garrisons kept.")
            return
        place = army_drills.Range(args.world, args.book)
        if args.what == "versus":
            print(army_drills.versus(place, *(army_drills.Army.read(t, t, args.nation) for t in (args.one, args.other)), args.fights))
        elif args.what == "tactics":
            ways = army_drills.tactics(army_drills.Army.read("", args.army, args.nation))
            place.fight(ways, range(args.fights))
            for s in sorted((army_drills.score(place, a) for a in ways if place.bouts(a)), key=lambda s: -s.merit):
                print(s if s.army is ways[0] else f"{s}   ({(v := army_drills.paired(place, s.army, ways[0])).gain:+.2f} ± {v.unsure:.2f} against holding)")
        else:
            purse = army_drills.budget(args.nation, args.world)
            print(f"{game_tables.nation(args.nation).name}: {purse.gold} gold, {purse.means.arms:.0f} resources, {purse.means.points:.0f} recruitment points a month")
            for s in army_drills.race(place, army_drills.purchases(purse, args.months, not args.alone), args.first, args.fights):
                print(s)
        if place.short:
            print(f"In {place.short} fights fewer of ours fought than were ordered: a commander leads only so many.")
        if place.failed:
            print(f"{place.failed} fights could not be staged and are left out.")
    except (army_drills.DrillError, staged_battles.StageError, game_tables.DataError, OSError) as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
