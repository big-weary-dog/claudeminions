"""How far do armies get in the real game? Orders many marches on a made-up map, and compares where the armies stand with questions/travel.py.

    python scripts/measure_marching.py play --map out/mapnuke/big_c --seeds 1 2 --months 12     # one game for each seed; keeps the marches in out/marching
    python scripts/measure_marching.py check                                                    # the forecast against all marches kept so far

The map keeps its shape, but terrain, rivers, passes, roads and owners are drawn by lot. Each month every army is sent somewhere that the forecast
finds just within or just beyond its reach. With --crossing the owners are mixed land by land, the armies are quick ones on foot or
mounted, and each is sent where it cannot get without passing through land of others.
"""
from __future__ import annotations

import argparse
import json
import random
import re
import shutil
import sys
import tempfile
from collections import Counter
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from claudeminions.battles.staged_battles import DROP  # noqa: E402
from claudeminions.bot.questions import travel  # noqa: E402
from claudeminions.dominions import game_tables, order_codes  # noqa: E402
from claudeminions.dominions.hosted_game import Ground, Match  # noqa: E402

KEPT = ROOT / "out" / "marching"
SIDES = 57, 71                          # Man and Caelum: one from a mild land, one from a cold one, so that both climates occur
OTHERS = 50, 51                         # they get the other starting places
GROUNDS = {0: 30, 256: 6, 128: 14, 64: 10, 16: 10, 32: 10, 1 << 23: 4, 1 << 23 | 128: 3, 4096: 6, 4096 | 128: 3, 4096 | 32: 2,
           4096 | 64: 2, 4096 | 16: 3}
BORDERS = {0: 58, 1: 12, 2: 12, 8: 12, 10: 3, 9: 2, 4: 1}
# commanders and troops of every sort of skill: plain, fast, slow, riders, fliers, forest, swamp, waste, mountain, snow, water, stealth
CHIEFS = (13, 6, 499, 19, 136, 791, 127, 204, 353, 230, 232, 162, 274, 275, 250, 1158, 81, 350, 3063, 156, 124, 126, 109, 1047,
          541, 27, 2504, 106, 264, 1623)
TROOPS = (18, 38, 14, 20, 137, 130, 127, 160, 278, 282, 1153, 83, 351, 124, 126, 27, 107, 3608, 1155, 228, 1626, 263, 128)
QUICK = 18                              # points of the armies that are to cross land of others: enough for one such land on the way
FAR = 7                                 # points beyond its reach that an army is sent at most: one more plain land and a little


def world(source: Path, folder: Path, seed: int, crossing: bool = False) -> Path:
    """A copy of the map with everything but its shape drawn by lot, and with an army in every land that has an owner."""
    rng = random.Random(seed)
    old, new = source.name, folder / "Travel"
    shutil.copytree(source, new)
    for file in list(new.iterdir()):
        file = file.rename(file.with_name(file.name.replace(old, "Travel")))
        if file.suffix == ".map":                           # the caves are a file of their own: without its picture the game loses most lands
            file.write_text(file.read_text("latin-1").replace(old, "Travel"), "latin-1")
    text = (new / "Travel.map").read_text("latin-1")
    text = "\n".join(line for line in text.split("\n") if not (line.startswith("#") and line[1:].split(" ")[0] in DROP - {"gate"}))
    starts = [int(p) for p in re.findall(r"^#start (\d+)", text, re.M)][:4]
    text = re.sub(r"^#start .*", "", text, flags=re.M) + "".join(f"\n#start {p}" for p in starts)       # two for us, two who sit still
    links, wet = Ground.read(source).links, set()

    def ground(m: re.Match) -> str:
        p, bits = int(m[1]), int(m[2])
        if bits & 4:
            wet.add(p)
            return f"#terrain {p} 4"
        return f"#terrain {p} {0 if p in starts else rng.choices(list(GROUNDS), GROUNDS.values())[0]}"
    text = re.sub(r"^#terrain (\d+) (\d+)", ground, text, flags=re.M)
    size = len(re.findall(r"^#terrain ", text, re.M))
    land = [p for p in range(1, size + 1) if p not in wet]
    lines = [f"#neighbourspec {a} {b} {kind}" for a in land for b in links.get(a, ()) if a < b <= size and b not in wet
             if (kind := rng.choices(list(BORDERS), BORDERS.values())[0])]
    lines += [f"#specstart {n} {p}" for n, p in zip((*SIDES, *OTHERS), starts)]
    owner = {p: rng.choice((0, *SIDES)) for p in land} if crossing else owners(land, links, starts, rng)
    chiefs, troops = (([k for k in kinds if fast(k, lead)] if crossing else kinds) for kinds, lead in ((CHIEFS, True), (TROOPS, False)))
    for p in land:
        if p in starts[:4]:
            continue
        lines += [f"#land {p}", *([f"#owner {owner[p]}", "#defence 0"] if owner[p] else [])]
        if owner[p]:
            lines += [f"#commander {rng.choice(chiefs)}", *(f"#units 2 {k}" for k in rng.sample(troops, 2))]
    (new / "Travel.map").write_text("\n".join([text, "", *lines, ""]), "latin-1")
    return new


def fast(kind: int, leads: bool) -> bool:
    return game_tables.kind(kind).march(leads) >= QUICK and not travel.flies(kind)


def owners(land: list[int], links: dict, starts: list[int], rng: random.Random) -> dict[int, int]:
    """Two countries that grow from their capitals, with some free lands in between."""
    owner, edge = dict(zip(starts, SIDES)), {n: [p] for n, p in zip(SIDES, starts)}
    while any(edge.values()):
        for n in SIDES:
            new = {q for p in edge[n] for q in links.get(p, ()) if q in land and q not in owner and q not in starts}
            owner |= dict.fromkeys(new, n)
            edge[n] = list(new)
    return {p: 0 if rng.random() < 0.08 else owner.get(p, 0) for p in land}


def play(args) -> None:
    KEPT.mkdir(parents=True, exist_ok=True)
    for seed in args.seeds:
        rng, cases = random.Random(seed), []
        with tempfile.TemporaryDirectory(prefix="travel_", ignore_cleanup_errors=True) as place:
            drawn = world(Path(args.map), Path(place), seed, args.crossing)
            match = Match.create(Path(place) / "game", drawn, [*SIDES, *OTHERS], "easy", seed=seed, god="imprisoned")
            for month in range(args.months):
                views, sent = {n: match.view(n) for n in SIDES}, []
                for n, view in views.items():
                    for other in {*SIDES, *OTHERS} - {n}:
                        view.orders.declare_war(other)
                    if month:                                               # war counts from the month after it is declared
                        sent += march(view, rng, args.crossing)
                    match.save(view)
                done = match.host(replays=False)
                after = {n: {c.number: c.unit.province for c in match.view(n).orders.commanders} for n in SIDES}
                fought = {b.province: b.sides for b in read(done, match)}
                for c in sent:
                    c |= {"month": done.turn - 1, "stands": after[c["nation"]].get(c["who"]),
                          "fights": [p for p, s in fought.items() if c["nation"] in s]}
                cases.append({"seed": seed, "turn": done.turn - 1, "marches": sent, "refused": done.refused,
                              "mine": {n: sorted(v.mine) for n, v in views.items()},
                              "cold": {n: r.cold for v in views.values() for n, r in v.reports.items() if r.cold is not None},
                              # as the game has it, which for a capital is not what the map file says
                              "ground": {n: v.terrain[n] for v in views.values() for n, r in v.reports.items() if r.ground is not None}})
                print(f"seed {seed} month {done.turn - 1}: {len(sent)} marches, {sum(c['stands'] == c['to'] for c in sent)} arrived, "
                      f"{sum(map(len, done.refused.values()))} refused {done.ended}", flush=True)
                if done.ended:
                    break
            g = match.ground
            (KEPT / f"seed_{seed}.json").write_text(json.dumps({
                "links": g.links, "blocked": sorted(g.blocked), "terrain": g.terrain, "months": cases,
                "borders": [[*sorted(k), v] for k, v in g.borders.items()]}))
            if args.log:
                (KEPT / f"seed_{seed}.log").write_text(match.log, "utf-8")


def read(done, match) -> list:
    from claudeminions.battles.battle_log import read_battles
    return [b for n in SIDES for b in read_battles(done.log, {}, match.turn_file(n).read_bytes(), {})]


def march(view, rng: random.Random, crossing: bool = False) -> list[dict]:
    """Give every commander some troops and send them off. What was ordered, for later."""
    orders, sent, goals = view.orders, [], set()
    lands = travel.around(view)
    heads = {c.number for c in orders.commanders}
    for c in orders.commanders:
        here = c.unit.province
        if here not in view.mine or game_tables.kind(c.unit.kind).leads < 10 or game_tables.kind(c.unit.kind).map_move < 5:
            continue
        idle = [u for u in orders.units.values() if u.province == here and u.squad == -1 and u.number not in heads and u.owner == orders.nation]
        if idle and rng.random() < 0.6:
            sort = rng.choice(idle).kind
            orders.assign(c, [u for u in idle if u.kind == sort][:2])
        kinds = [c.unit.kind, *{u.kind for u in orders.army(c) if u.number != c.number}]
        who = travel.pace_of(orders, [c])
        free = replace(lands, mine=set(view.links)) if rng.random() < 0.15 else lands       # also try to walk through lands of others
        ways = travel.reach(free, here, replace(who, points=who.points + FAR))
        if crossing:
            ways = {p: way for p, way in ways.items() if passes(ways, here, p) - lands.mine}
        close = [p for p, (cost, _) in ways.items() if p not in goals and abs(cost - who.points) < FAR]
        goal = rng.choice(close if close and rng.random() < 0.85 else sorted(ways) or [here])
        if goal == here:
            continue
        goals.add(goal)
        orders.order(c, order_codes.MOVE, goal)
        sent.append({"nation": orders.nation, "who": c.number, "kinds": kinds, "most": orders.march(c), "from": here, "to": goal})
    return sent


def passes(ways: dict, start: int, goal: int) -> set[int]:
    """The lands between *start* and *goal*."""
    between = set()
    while (goal := ways[goal][1]) != start:
        between.add(goal)
    return between


def games() -> list[tuple[travel.Lands, dict]]:
    out = []
    for file in sorted(KEPT.glob("seed_*.json")):
        g = json.loads(file.read_text())
        whole = travel.Lands({int(k): v for k, v in g["links"].items()}, {int(k): v for k, v in g["terrain"].items()},
                             {frozenset((a, b)): v for a, b, v in g["borders"]}, set(), 0, set(g["blocked"]))
        out += [(replace(whole, mine=set(m["mine"][str(c["nation"])]), turn=c["month"],
                         terrain=whole.terrain | {int(n): bits for n, bits in m.get("ground", {}).items()},
                         cold={int(n): much for n, much in m.get("cold", {}).items()}), c)
                for m in g["months"] for c in m["marches"]]
    return out


def came(c: dict) -> bool | None:
    """Whether an army got where it was sent. None if a fight on the way or a death leaves that open."""
    if c["stands"] == c["to"] or c["to"] in c["fights"] and c["stands"] != c["from"]:
        return True
    return False if c["stands"] == c["from"] else None


def pace(c: dict) -> travel.Pace:
    """Of the army in a record. The records of seeds 1 to 5 count the commander among the soldiers as well, so their type is left out there.
    What age and wounds leave of the commander's pace is only in records made since that is known."""
    return travel.pace(c["kinds"][:1], [k for k in c["kinds"][1:] if k != c["kinds"][0]], c.get("most", 1000))


def check(args) -> None:
    table, wrong = Counter(), []
    for lands, c in games():
        ways, there = travel.reach(lands, c["from"], pace(c)), came(c)
        if there is None:
            table["open"] += 1
            continue
        table["forecast yes" if c["to"] in ways else "forecast no", "came" if there else "stayed"] += 1
        if there != (c["to"] in ways):
            wrong.append((lands, c, there))
    total = sum(n for k, n in table.items() if k != "open")
    print(f"{total - len(wrong)} of {total} marches went as forecast.", dict(table))
    for lands, c, there in wrong[:args.show]:
        who = pace(c)
        ways = travel.reach(lands, c["from"], replace(who, points=99))
        path, at = [], c["to"]
        while at != c["from"] and at in ways:
            path.append((at, ways[at][0], lands.terrain.get(at), at in lands.mine, lands.borders.get(frozenset((at, ways[at][1])), 0)))
            at = ways[at][1]
        print("came" if there else "stayed", [game_tables.kind(k).name for k in c["kinds"]], who.points, sorted(who.skills), "from", c["from"],
              lands.terrain.get(c["from"]), "month", c["month"], path[::-1])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(required=True)
    p = sub.add_parser("play")
    p.add_argument("--map", required=True)
    p.add_argument("--seeds", type=int, nargs="+", default=[1])
    p.add_argument("--months", type=int, default=12)
    p.add_argument("--log", action="store_true", help="keep what the game wrote in the last month")
    p.add_argument("--crossing", action="store_true", help="only marches through land of others")
    p.set_defaults(run=play)
    p = sub.add_parser("check")
    p.add_argument("--show", type=int, default=20, help="how many wrong forecasts to print")
    p.set_defaults(run=check)
    args = ap.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
