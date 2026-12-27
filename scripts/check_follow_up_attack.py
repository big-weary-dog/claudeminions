"""Does the bot take the lands where a lost battle killed every leader? Plays three months of the real game and ends with a plain verdict.

    python scripts/check_follow_up_attack.py --world out/The_Dundan_Succession

Twenty-three flying warriors strike at the commanders of a garrison, and their leader flees after three rounds, so that the leaders are dead
but the battle is lost. In every sixth land he flees after one: most leaders live there, and nobody should go. Then the bot, with
follow=scout, learns from these battles and plays the next month as it would in any game. There are scouts in three kinds of places: with
the army that strikes ("home"), in hiding in the land itself ("inside") and in hiding in another land beside it ("beside").

The orders and the log of each month stay in --keep, and whoever had an order refused by the game is described.
"""
from __future__ import annotations

import argparse
import re
import sys
import tempfile
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from claudeminions.battles.battle_log import read_battles  # noqa: E402
from claudeminions.battles.staged_battles import LEFT, Fight, Squad, Stage, Upset  # noqa: E402
from claudeminions.bot.bot_player import Bot  # noqa: E402
from claudeminions.bot.decisions.temperament import STEWARD, tuned  # noqa: E402
from claudeminions.bot.questions import garrisons  # noqa: E402
from claudeminions.dominions import game_tables, order_codes  # noqa: E402

SCOUT = 426
WARRIOR, MANY = 131, 23                 # Spire Horn Warriors
ROUNDS, CONTROL = 3, 1                  # how long their leader stays, and how long where the garrison should keep its own
# Those who most often lost all leaders and still held out against this attack in the staged fights of round 19: 26 of 29 times. They were
# picked for it from 53, so fewer will do so here; over all garrisons it was 79 of 241.
FOES = [([35] * 3, [(18, 26), (29, 18), (33, 13)]), ([46] * 3, [(26, 10), (29, 21), (1187, 4)]), ([35] * 3, [(18, 23), (33, 19), (39, 13)]),
        ([34] * 3, [(38, 40), (50, 36), (150, 6)]), ([36] * 3, [(29, 18), (31, 28), (40, 10)])]
PLACES = "home", "inside", "beside"
REFUSED = re.compile(r"\*\*\* (\S+) the .+ has an invalid host_order \d+ \(lnr (\d+)")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--world", type=Path, default=Path("out/The_Dundan_Succession"))
    p.add_argument("--lands", type=int, default=24)
    p.add_argument("--follow", default="scout", help="the version of the part to try")
    p.add_argument("--keep", type=Path, default=Path("out/follow_up"), help="where the turn, orders and log of each month go")
    args = p.parse_args()
    with tempfile.TemporaryDirectory(prefix="follow_", ignore_cleanup_errors=True) as folder:
        print(verdict(play(Stage(args.world, Path(folder), exact=False), args.lands, args.follow, args.keep)))


def beside(stage: Stage, here: int, there: int, taken: set[int]) -> int:
    """Another land next to the one that is struck, where nobody else has business. 0 if there is none that *here* touches as well."""
    return next((n for n in stage.ground.links.get(there, []) if n in stage.ground.links.get(here, []) and n in stage.land and n not in taken), 0)


def staged(i: int) -> tuple[Fight, int]:
    """The fight in the land with this number, and after how many rounds our leader flees."""
    chiefs, troops = FOES[i % len(FOES)]
    return (Fight([Squad(WARRIOR, MANY, "box", 5, 0, "fly and attack", "commanders")], [Squad(k, n) for k, n in troops], wild=True, chiefs=chiefs),
            CONTROL if i % 6 == 5 else ROUNDS)


def verdict(rows: list[dict]) -> str:
    """What the lands say. Each row has *after*: won, leaderless, led or unseen, *went*: nobody, a scout alone or others, and *taken*."""
    count = Counter(r["after"] for r in rows)
    free = [r for r in rows if r["after"] == "leaderless"]
    sent = [r for r in free if r["went"] != "nobody"]
    scouts = [r for r in sent if r["went"] == "a scout alone"]
    fooled = [r for r in rows if r["after"] == "led" and r["went"] == "a scout alone"]
    out = [f"{len(rows)} lands: {count['won']} taken at once, {count['leaderless']} held without a leader, {count['led']} held with one, "
           f"{count['unseen']} where no battle was seen.",
           f"Leaderless {len(free)}, the bot sent somebody to {len(sent)}, took {sum(r['taken'] for r in sent)}. "
           f"A scout alone: sent to {len(scouts)}, took {sum(r['taken'] for r in scouts)}.",
           f"Lands with a leader to which a scout went alone, where none should: {len(fooled)}."]
    if not free:
        out.append("NO ANSWER: no garrison was left without a leader, so this says nothing about the bot.")
    elif not sent:
        out.append("The bot sent nobody to any of them. Whether such a land can be taken stays open.")
    else:
        out.append(f"ANSWER from {len(sent)} lands" + (", too few to rely on." if len(sent) < 5 else "."))
    return "\n".join(["", *out])


def month(match, view, keep: Path, name: str, given: list[dict] = (), **how):
    """Save and host a month, keep its files, and describe whoever had an order refused."""
    match.save(view)
    f, there = view.orders, keep / name
    there.mkdir(parents=True, exist_ok=True)
    for file in (match.turn_file(LEFT), match.order_file(LEFT)):
        (there / file.name).write_bytes(file.read_bytes())
    done = match.host(**how)
    (there / "log.txt").write_text(done.log, "utf-8")
    after = {c.number: c for c in match.view(LEFT).orders.commanders} if not done.ended else {}
    for line in done.refused.get(LEFT, []):
        who = REFUSED.match(line)
        print(f"refused in {name}: {line}")
        for c in f.commanders if who else ():
            if (c.name, str(c.unit.province)) == who.groups():
                men = Counter(game_tables.kind(u.kind).name for u in f.army(c))
                now, to = after.get(c.number), c.target
                print(f"    number {c.number}, {game_tables.kind(c.unit.kind).name}, order {c.order} to {to} (ours: {to in view.mine}, neighbour: "
                      f"{to in view.near(c.unit.province)}, closed: {to in view.blocked}), soldiers {dict(men)}, by the bot "
                      f"{[a for a in given if a.get('who') == c.number]}, a month later " + (f"in {now.unit.province} with order {now.order}" if now else "gone"))
    return done


def play(stage: Stage, many: int, follow: str, keep: Path) -> list[dict]:
    pairs = stage.pairs[:many]
    taken, lines, plan = {n for pair in stage.pairs for n in pair}, [], []
    for i, (a, b) in enumerate(pairs):
        where = PLACES[i % 3]
        spot = {"home": a, "inside": b, "beside": beside(stage, a, b, taken)}[where]
        if not spot:
            where, spot = "home", a
        fight, rounds = staged(i)
        lines += stage._army(a, LEFT, fight.left, None) + [f"#commander {SCOUT}", f"#land {b}"]
        lines += [f"#commander {k}" for k in fight.chiefs] + [f"#units {s.count} {s.kind}" for s in fight.right]
        plan.append((a, b, where, spot, fight, rounds))
    # the bot has to choose its way here, so the lands stay joined as on the map
    match = stage._game(lines, joined=[(a, b) for a in stage.land for b in stage.ground.links.get(a, []) if a < b and b in stage.land])

    view = match.view(LEFT)                                                 # the first month: scouts go into hiding
    spies = {}
    for a, b, where, spot, *_ in plan:
        spy = next((c for c in view.orders.commanders if c.unit.province == a and c.unit.kind == SCOUT), None)
        if spy:
            spies[b] = spy.unit.number
            if spot != a:
                view.orders.order(spy, order_codes.HIDE, spot)
    month(match, view, keep, "month 1", replays=False)

    view = match.view(LEFT)                                                 # the second: the armies strike
    scouts = [c for c in view.orders.commanders if c.unit.kind == SCOUT]
    for c in scouts:                                                        # out of the way: the loop below has every commander in a land flee
        c.unit.province *= -1
    for a, b, _, _, fight, rounds in plan:
        try:
            stage._line_up(view.orders, fight, "left", a, b)
        except Upset as e:
            print(e)
            continue
        for c in view.orders.commanders:
            if c.unit.province == a:
                view.orders.stand(c, "retreat", "none", -order_codes.SQUAD_X, 0)
                view.orders.script(c, ["hold"] * rounds)
    for c in scouts:
        c.unit.province *= -1
    done = month(match, view, keep, "month 2")

    bot = Bot(tuned(STEWARD, {"follow": follow}), 1, {})
    bot.learn(LEFT, done.battles)
    view = match.view(LEFT)                                                 # the third: the bot goes on
    seen, fought = bot.memory.get("seen", {}), {b.province for b in done.battles}
    ours = set(view.mine)
    stood = {c.unit.number: c.unit.province for c in view.orders.commanders}
    bot.turn(view)
    went = {b: [(c, a["do"]) for a in bot.month.given if a["do"] in ("move", "attack here") and "who" in a for c in view.orders.commanders
                if c.number == a["who"] and a.get("to", c.unit.province) == b] for _, b, *_ in plan}
    before = {b: garrisons.leaderless(seen.get(str(b))) for _, b, *_ in plan}
    third = month(match, view, keep, "month 3", bot.month.given)
    battles = {b.province: b for b in read_battles(third.log, {}, match.turn_file(LEFT).read_bytes(), {})}
    after, rows = match.view(LEFT), []
    for a, b, where, spot, fight, rounds in plan:
        goers = went[b]
        row = {"land": b, "scout": where, "taken": b in after.mine,
               "after": "won" if b in ours else "unseen" if b not in fought else "leaderless" if before[b] else "led",
               "went": "nobody" if not goers else "a scout alone" if len(goers) == 1 and goers[0][0].unit.kind == SCOUT else "others"}
        rows.append(row)
        led = "" if b not in battles else f", {sum(c.unit.owner != LEFT for c in battles[b].leaders)} leaders there"
        print(f"land {b}: our leader fled after {rounds}, {row['after']}, scout {where} (now in {stood.get(spies.get(b), 'the grave')}), "
              + ("" if b in ours else f"{row['went']} went, {'taken' if row['taken'] else 'not taken'}{led}, orders {[do for _, do in goers]}"))
    for (where, state, who, got), n in sorted(Counter((r["scout"], r["after"], r["went"], r["taken"]) for r in rows).items()):
        print(f"{n:3}  scout {where:7} {state:10} {who} went, {'ours' if got else 'not ours'}")
    return rows


if __name__ == "__main__":
    main()
