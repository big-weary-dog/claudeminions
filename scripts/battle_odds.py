"""How likely does an army win, under any conditions you like? Plays nothing: a whole table takes seconds.

    python scripts/battle_odds.py "25 39, 1 34" "40 30, 10 17"                  # both sides known to a man
    python scripts/battle_odds.py "25 39" "about 50: Militia, Archer" "about 50, 70, 60: Militia, Archer" "nobody looked"
    python scripts/battle_odds.py "25 39" "about 50 +-10: Militia, Archer" --sizes 10 20 30 40 50 60 --leaders 1 3
    python scripts/battle_odds.py "25 39" "about 50: Militia" --orders all --against "30 28"

The first is ours, all others are enemies. "about" takes one scout's report for each month, then the types the scout named. Reports from next door
are up to 50% off, from a scout inside 30%, from a spy 10%. An army can say how far ahead a squad stands and its order: "20 30 line 5 0
hold and attack/closest". Troops are written as the number of their type, or as a name if only one type has it; the types used are printed first. The shape of a formation and the terrain are not known to the forecast and change nothing.

The table: the chance to win, the share of our gold that dies, and why we are not sure. "who is there" is doubt that scouts can take away, "the dice"
is doubt that stays if we knew everybody. Both are the spread of the outcome in points: 50 is a toss-up. They add up as squares.
"one more look" says how much of the first would be left after another month's report, and how far the chance would move on average.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from claudeminions.bot_lab import army_drills, odds_calculator  # noqa: E402


def points(doubt: float) -> str:
    return f"{100 * max(0.0, doubt) ** 0.5:.0f}"


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("army")
    p.add_argument("enemies", nargs="+")
    p.add_argument("--against", nargs="*", default=[], metavar="ARMY", help="other armies of ours to compare with")
    p.add_argument("--nation", type=int, default=0, help="ours: its troops come first where several types share a name")
    p.add_argument("--sizes", type=int, nargs="*", default=[], help="how many soldiers we bring, in the same mixture")
    p.add_argument("--leaders", type=int, nargs="*", default=[])
    p.add_argument("--orders", nargs="*", default=[], help='for our first squad, such as "hold and attack/closest", or all')
    args = p.parse_args()
    try:
        armies = [odds_calculator.army(t, args.nation) for t in (args.army, *args.against)]
        foes = [odds_calculator.enemy(t) for t in args.enemies]
        lines = odds_calculator.grid(armies, foes, args.sizes, args.leaders, odds_calculator.ORDERS if args.orders == ["all"] else args.orders)
    except (army_drills.DrillError, ValueError) as e:
        p.error(str(e))
    print("Types:", *(army_drills.described(k) for k in dict.fromkeys(k for side in (*armies, *foes) for k in side.types)), sep="\n  ")
    if any(f.known for f in foes):
        print("  A scout names types without a number: every garrison that fits the names is reckoned with.")
    print(f"{'men':>4} {'led by':>6}  {'win':>4} {'lost':>5}  {'who is there':>12} {'the dice':>8}  one more look")
    last = None
    for x in lines:
        if (x.ours.name, x.foe.name) != last:
            last = x.ours.name, x.foe.name
            print(f"{x.ours.name}  AGAINST  {x.foe.name}")
        then = odds_calculator.look(x.ours, x.foe)
        after = f"who is there {points(then.scouting)}, chance moves by {then.swing:.0%}" if then else ""
        led = sum(g.count for g in x.ours.line if g.chief)
        who, dice = points(x.chance.scouting), points(x.chance.battle)
        print(f"{x.ours.men:4.0f} {led:6.0f}  {x.chance.win:4.0%} {x.chance.lost:5.0%}  {who:>12} {dice:>8}  {after}")


if __name__ == "__main__":
    main()
