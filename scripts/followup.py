"""Does the bot take the lands where a lost battle killed every leader? Plays three months of the real game and tells what became of each land.

    python scripts/followup.py --world out/Forge_Test --lands 24

Small armies of flying warriors, too few to win, strike at the commanders of garrisons with one leader, or with four. Then the bot, with
follow=scout, learns from these battles and plays the next month as it would in any game. There are scouts in three kinds of places: with
the army that strikes ("home"), in hiding in the land itself ("inside") and in hiding in another land beside it ("beside").
"""
from __future__ import annotations

import argparse
import sys
import tempfile
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pforge.players import codes                                            # noqa: E402
from pforge.players.ask import garrisons                                    # noqa: E402
from pforge.players.battle import read_battles                              # noqa: E402
from pforge.players.bots import Bot                                         # noqa: E402
from pforge.players.brain.temper import STEWARD, tuned                      # noqa: E402
from pforge.players.staged import LEFT, Fight, Squad, Stage, Upset          # noqa: E402

SCOUT = 426
WARRIOR, MANY = 131, 12                 # Spire Horn Warriors
MILITIA, GUARDS = 30, 60
PLACES = "home", "inside", "beside"


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--world", type=Path, default=Path("out/Forge_Test"))
    p.add_argument("--lands", type=int, default=24)
    p.add_argument("--follow", default="scout", help="the version of the part to try")
    args = p.parse_args()
    with tempfile.TemporaryDirectory(prefix="follow_", ignore_cleanup_errors=True) as folder:
        play(Stage(args.world, Path(folder), exact=False), args.lands, args.follow)


def beside(stage: Stage, here: int, there: int, taken: set[int]) -> int:
    """Another land next to the one that is struck, where nobody else has business. 0 if there is none that *here* touches as well."""
    return next((n for n in stage.ground.links.get(there, []) if n in stage.ground.links.get(here, []) and n in stage.land and n not in taken), 0)


def play(stage: Stage, many: int, follow: str) -> None:
    pairs = stage.pairs[:many]
    taken, lines, plan = {n for pair in stage.pairs for n in pair}, [], []
    for i, (a, b) in enumerate(pairs):
        where = PLACES[i % 3]
        spot = {"home": a, "inside": b, "beside": beside(stage, a, b, taken)}[where]
        if not spot:
            where, spot = "home", a
        fight = Fight([Squad(WARRIOR, MANY, "box", 5, 0, "fly and attack", "commanders")], [Squad(MILITIA, GUARDS)], wild=True, chiefs=[34] * (4 if i % 4 == 3 else 1))
        lines += stage._army(a, LEFT, fight.left, None) + [f"#commander {SCOUT}"] + stage._army(b, None, fight.right, None, chiefs=fight.chiefs)
        plan.append((a, b, where, spot, fight))
    match = stage._game(lines)

    view = match.view(LEFT)                                                 # the first month: scouts go into hiding
    spies = {}
    for a, b, where, spot, _ in plan:
        spy = next((c for c in view.orders.commanders if c.unit.province == a and c.unit.kind == SCOUT), None)
        if spy:
            spies[b] = spy.unit.number
            if spot != a:
                view.orders.order(spy, codes.HIDE, spot)
    match.save(view)
    match.host(replays=False)

    view = match.view(LEFT)                                                 # the second: the armies strike
    scouts = [c for c in view.orders.commanders if c.unit.kind == SCOUT]
    for c in scouts:                                                        # `_line_up` gives orders to every commander in a land
        c.unit.province *= -1
    for a, b, *_, fight in plan:
        try:
            stage._line_up(view.orders, fight, "left", a, b)
        except Upset as e:
            print(e)
    for c in scouts:
        c.unit.province *= -1
    match.save(view)
    done = match.host()

    bot = Bot(tuned(STEWARD, {"follow": follow}), 1, {})
    bot.learn(LEFT, done.battles)
    view = match.view(LEFT)                                                 # the third: the bot goes on
    said = {b: garrisons.leaderless(bot.memory.get("seen", {}).get(str(b))) for _, b, *_ in plan}
    ours = set(view.mine)
    stood = {c.unit.number: c.unit.province for c in view.orders.commanders}
    bot.turn(view)
    went = {b: [(c, a["do"]) for a in bot.month.given if a["do"] in ("move", "attack here") and "who" in a for c in view.orders.commanders
                if c.number == a["who"] and a.get("to", c.unit.province) == b] for _, b, *_ in plan}
    match.save(view)
    third = match.host()
    fought = {b.province: b for b in read_battles(third.log, {}, match.turn_file(LEFT).read_bytes(), {})}
    after, count = match.view(LEFT), Counter()
    for a, b, where, spot, fight in plan:
        if b in ours:
            result = "won at once"
        else:
            goers = went[b]
            who = "nobody" if not goers else "a scout alone" if len(goers) == 1 and goers[0][0].unit.kind == SCOUT else "others"
            led = "" if b not in fought else f", {sum(c.unit.owner != LEFT for c in fought[b].leaders)} leaders there"
            result = f"{'leaderless' if said[b] else 'led'}: {who} went, {'taken' if b in after.mine else 'not taken'}"
            print(f"land {b}: scout {where} (now in {stood.get(spies.get(b), 'the grave')}), {result}{led}, orders {[do for _, do in goers]}")
        count[where, result] += 1
    for (where, result), n in sorted(count.items()):
        print(f"{n:3}  {where:7} {result}")
    if third.refused.get(LEFT):
        print("refused:", third.refused[LEFT])


if __name__ == "__main__":
    main()
