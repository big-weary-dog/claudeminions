"""Does it pay that an army which could win now goes home, meets others or waits? The same turn is played on twice.

    python scripts/go_or_wait.py play --maps out/mapnuke/nuke_? --seeds 1 2 3 4 5 6 7 8 9 10 11 12
    python scripts/go_or_wait.py show

A turn counts when, in months 2 to 9, the war plan has an army fetch recruits, meet others or wait, although the bot itself sees an attack that
this army wins alone with a chance of 80% or more and that is worth doing. One side goes on as the bot chose. On the other side this one army
attacks now, those who were to fight beside it plan again without it, and all other plans stay. Of several such armies of a nation the one
whose attack is worth most goes. Everybody else gives the same orders in that month, and from the next month on the usual bot plays both sides.

The rule, written before the first game:
  Lands 6 months later, going less waiting, over all pairs. The margin is two standard errors, with the pairs of one start counted as one group.
  Going is BETTER at +0.3 lands or more and beyond the margin, and WORSE at -0.3 or less and beyond the margin. Anything else is OPEN.
  All 72 starts are played (six maps, seeds 1 to 12); nobody stops early. That should give about 380 pairs (72 recorded games had 381 such turns) and a margin near 0.25.
  Told beside it, but not deciding: 3 months later; by fetch, levy, meet and wait; months 2 to 4 and 5 to 9; soldiers lost; whether the fight they
  waited for came; how often the attack was won against the chance the bot saw. Pairs that could not be played to the end are counted and left out.

Every such turn is kept, as the nations found it: "turns" holds the saved game and the bots' memories, for staging those fights elsewhere.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
import zipfile
from collections import Counter, defaultdict
from multiprocessing import Pool
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

from claudeminions.bot.bot_player import Bot  # noqa: E402
from claudeminions.bot.decisions import choose_attacks  # noqa: E402
from claudeminions.bot.decisions.temperament import STEWARD, tuned  # noqa: E402
from claudeminions.bot_lab import measured_game, replay_decision, soldier_trace  # noqa: E402

OUT = ROOT / "out" / "replayed" / "go_or_wait"
SURE, MONTHS, AFTER, ENOUGH = 0.8, range(2, 10), 6, 0.3


def held_back(m, options: list, plan: list) -> tuple | None:
    """(the attack an army could make alone now, the plan it is kept for), the most worthwhile of them, or None."""
    found = []
    for p in (p for p in plan if p.months):
        elsewhere = {q.land for q in plan if q is not p}
        found += [(q, p) for q in options if not q.months and len(q.party) == 1 and q.party <= p.party and q.win >= SURE and q.worth > 0
                  and q.land not in elsewhere and any(m.f.army(c) for i in q.party for c in m.parties[i].team)]
    return max(found, key=lambda x: (x[0].worth, x[0].land), default=None)


@choose_attacks.WAITING.version("noted")
def noted(m, options: list) -> list:
    """The usual plan, with a note of the army that could go."""
    plan = choose_attacks.best(options)
    m.could = held_back(m, options, plan)
    return plan


@choose_attacks.WAITING.version("one goes")
def one_goes(m, options: list) -> list:
    """The usual plan, but that army goes."""
    plan = choose_attacks.best(options)
    m.could = held_back(m, options, plan)
    if not m.could:
        return plan
    now, late = m.could
    kept = [p for p in plan if p is not late] + [now]
    rest, lands = late.party - now.party, {p.land for p in kept}
    return kept + choose_attacks.best([p for p in options if p.party <= rest and p.land not in lands])


class Course(replay_decision.Line):
    """A line of play that remembers its battles."""
    fights: list = []

    @classmethod
    def of(cls, line: replay_decision.Line) -> Course:
        return cls(line.match, line.bots, line.month)

    def host(self) -> None:
        done = self.match.host(replays=False)
        self.month, self.fights = done.turn, done.battles
        if done.ended or done.gaps:
            raise replay_decision.Unreadable(done.ended or "a rival's turn could not be read")
        for n, bot in self.bots.items():
            bot.learn(n, done.battles)


def told(course: Course, nation: int) -> dict:
    """What the last month brought this nation."""
    view = course.looks().get(nation)
    return {**(replay_decision.owned(view) if view else {"lands": 0}), "lost": measured_game.lost(course.fights, nation),
            "fights": [[b.province, b.attacker == nation, b.winner == nation, next(s for s in b.sides if s != nation), measured_game._kinds(b, b.attacker != nation)] for b in course.fights if nation in b.sides]}


def did(month) -> list:
    """What each of its armies did: [commander, where, soldiers, why, land]."""
    return [[p["who"], p["at"], p["men"], p["why"], p["goal"]] for p in soldier_trace.Watch().month(month, what_if=False)["parties"]]


def play_start(world: Path, seed: int) -> dict:
    """All pairs of one start."""
    who, pairs, course, seen = measured_game.nations(world, seed), [], defaultdict(dict), Counter()
    with tempfile.TemporaryDirectory(prefix="go_", ignore_cleanup_errors=True) as place:
        main = Course(measured_game.begin(world, seed, Path(place) / "game"), {n: Bot(tuned(STEWARD, {"waiting": "noted"}), seed + n, {}) for n in who})
        ended = ""
        while max(main.month, 1) < MONTHS[-1] + AFTER:
            month = max(main.month, 1)
            before = main.split(Path(place) / f"before_{month}") if month in MONTHS else None
            usual = main.orders()
            for n in usual:
                course[month][n] = {"did": did(main.bots[n].month)}
                seen["nation-months"] += month in MONTHS
            for n in [n for n in usual if before and main.bots[n].month.could]:
                keep(before, OUT / "turns" / f"{world.name}_{seed}_{month}.zip")
                pairs.append(fork(before, Path(place) / f"side_{month}_{n}", month, n, main, usual))
            if before:
                shutil.rmtree(before.match.folder, ignore_errors=True)
            try:
                main.host()
                for n in who:
                    course[month].setdefault(n, {}).update(told(main, n))
            except replay_decision.Unreadable as exc:
                ended = f"month {month}: {exc}"
                break
    for p in pairs:
        p["wait"] = [course[p["month"] + i].get(p["nation"], {}) for i in range(AFTER)]
    return {"map": world.name, "seed": seed, "ended": ended, "seen": dict(seen), "pairs": pairs}


def keep(line: replay_decision.Line, file: Path) -> None:
    """This turn before anybody gave orders, without the map."""
    if file.exists():
        return
    file.parent.mkdir(parents=True, exist_ok=True)
    folder = line.match.folder
    with zipfile.ZipFile(file, "w", zipfile.ZIP_DEFLATED) as pack:
        for f in [folder / "match.json", *(f for f in (folder / "savedgames").rglob("*") if f.is_file())]:
            pack.write(f, f.relative_to(folder))
        pack.writestr("bots.json", json.dumps({n: {"seed": b.seed, "memory": b.memory} for n, b in line.bots.items()}))


def fork(before: replay_decision.Line, folder: Path, month: int, nation: int, main: Course, usual: dict) -> dict:
    """The side on which the army of *nation* goes, played to its end."""
    now, late = main.bots[nation].month.could
    m = main.bots[nation].month
    whys = soldier_trace.reasons(m)
    leaders = [c for i in now.party for c in m.parties[i].team]
    out = {"month": month, "nation": nation, "why": whys[leaders[0].number][0], "leaders": [c.number for c in leaders], "men": sum(len(m.f.army(c)) for c in leaders),
           "land": now.land, "chance": round(now.win, 3), "worth": round(now.worth), "waits for": [late.land, late.months, round(late.win, 3), round(late.worth), len(late.party)]}
    side, rows, ended = Course.of(before.split(folder)), [], ""
    bot = side.bots[nation]
    try:
        for i in range(AFTER):
            if not i:
                side.bots[nation] = Bot(tuned(bot.temper, {"waiting": "one goes"}), bot.seed, bot.memory)
            given = side.orders()
            row = {"did": did(side.bots[nation].month)} if nation in given else {}
            if not i:
                out["others the same"] = all(given[n][0] == usual[n][0] for n in usual if n != nation)
                out["went"] = any(p.land == now.land and p.party == now.party and not p.months for p in side.bots[nation].month.chosen)
                side.bots[nation] = bot
            side.host()
            rows.append({**row, **told(side, nation)})
    except replay_decision.Unreadable as exc:
        ended = str(exc)
    shutil.rmtree(folder, ignore_errors=True)
    return {**out, "go": rows, "ended": ended}


def one(job: tuple) -> str:
    world, seed = job
    name = OUT / f"{Path(world).name}_{seed}.json"
    if name.exists():
        return f"{name.stem}: there already"
    try:
        got = play_start(Path(world), seed)
    except Exception as exc:                        # one broken game must not take the others down with it
        return f"{name.stem} FAILED: {type(exc).__name__}: {exc}"
    name.parent.mkdir(parents=True, exist_ok=True)
    name.with_suffix(".new").write_text(json.dumps(got), encoding="utf8")
    name.with_suffix(".new").replace(name)
    return f"{name.stem}: {len(got['pairs'])} pairs {got['ended']}"


def grouped(xs: list[tuple[str, float]]) -> tuple[float, float]:
    """The mean, and two standard errors when what comes from one start hangs together."""
    middle, sums = mean(x for _, x in xs), defaultdict(float)
    for start, x in xs:
        sums[start] += x - middle
    g = len(sums)
    return middle, 2 * (sum(s * s for s in sums.values()) * g / (g - 1)) ** .5 / len(xs) if g > 1 else float("nan")


def show() -> None:
    starts = [json.loads(f.read_text(encoding="utf8")) for f in sorted(OUT.glob("*.json"))]
    pairs = [{**p, "start": f"{s['map']} {s['seed']}"} for s in starts for p in s["pairs"]]
    whole = [p for p in pairs if len(p["go"]) == AFTER and all("lands" in w for w in p["wait"])]
    print(f"{len(starts)} starts, {sum(s['seen'].get('nation-months', 0) for s in starts)} nation-months, {len(pairs)} such turns, {len(whole)} played to the end; "
          f"others gave other orders in {sum(not p['others the same'] for p in whole)}, the army did not go in {sum(not p['went'] for p in whole)}")

    def gap(p: dict, month: int) -> float:
        return p["go"][month - 1]["lands"] - p["wait"][month - 1]["lands"]

    def lost(p: dict, side: str) -> float:
        return sum(x["lost"]["soldiers lost"] for x in p[side])

    def came(p: dict) -> str:
        land, months = p["waits for"][:2]
        when = [i for i, w in enumerate(p["wait"]) if any(f[0] == land and f[1] for f in w["fights"])]
        return "not in 6 months" if not when else "in time" if when[0] <= months else "later"

    def line(name: str, some: list[dict]) -> None:
        if len(some) < 5:
            return print(f"{name:16} {len(some):4}  too few")
        cells = [grouped([(p["start"], f(p)) for p in some]) for f in (lambda p: gap(p, 1), lambda p: gap(p, 3), lambda p: gap(p, 6), lambda p: lost(p, "go") - lost(p, "wait"))]
        won = [any(f[0] == p["land"] and f[1] and f[2] for f in p["go"][0]["fights"]) for p in some]
        fought = [any(f[0] == p["land"] and f[1] for f in p["go"][0]["fights"]) for p in some]
        print(f"{name:16} {len(some):4}  " + "  ".join(f"{a:+6.2f} ±{b:5.2f}" for a, b in cells)
              + f"   {mean(won):4.0%} of {mean(p['chance'] for p in some):4.0%} ({mean(fought):4.0%} fought)   " + ", ".join(f"{k} {v / len(some):.0%}" for k, v in Counter(map(came, some)).most_common()))

    print(f"{'going - waiting':16} pairs  lands after 1   after 3        after 6        soldiers lost  won, of stated            the fight they waited for came")
    line("all", whole)
    for why in ("fetch", "levy", "meet", "wait"):
        line(why, [p for p in whole if p["why"] == why])
    line("months 2 to 4", [p for p in whole if p["month"] <= 4])
    line("months 5 to 9", [p for p in whole if p["month"] > 4])
    gain, margin = grouped([(p["start"], gap(p, AFTER)) for p in whole]) if len(whole) > 1 else (0, 9)
    print("rule:", "going is BETTER" if gain >= ENOUGH and gain > margin else "going is WORSE" if gain <= -ENOUGH and -gain > margin else "OPEN")
    for side in ("go", "wait"):
        print(f"what that army did in the months after ({side}):")
        for i in range(1, 4):
            c = Counter(next((d[3] for d in p[side][i].get("did", []) if d[0] == p["leaders"][0]), "no soldiers, or dead") for p in whole)
            print(f"  month {i}: " + ", ".join(f"{k} {v / len(whole):.0%}" for k, v in c.most_common(7)))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="do", required=True)
    p = sub.add_parser("play")
    p.add_argument("--maps", nargs="+", required=True)
    p.add_argument("--seeds", nargs="+", type=int, required=True)
    p.add_argument("--workers", type=int, default=3)
    sub.add_parser("show")
    args = ap.parse_args()
    if args.do == "show":
        return show()
    with Pool(args.workers) as pool:
        for said in pool.imap_unordered(one, [(m, s) for s in args.seeds for m in args.maps]):
            print(said, flush=True)


if __name__ == "__main__":
    main()
