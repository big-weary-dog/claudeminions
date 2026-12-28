"""How well does our bot expand? It plays every nation in real games, and is held against what good players reach.

    python scripts/measure_expansion.py play --maps out/mapnuke/* --tag before
    python scripts/measure_expansion.py play --maps out/mapnuke/* --tag nerve --set nerve=1.0
    python scripts/measure_expansion.py play --maps out/mapnuke/* --tag alone --set plan=alone         another version of a part of the bot
    python scripts/measure_expansion.py show before nerve
    python scripts/measure_expansion.py ab --maps out/mapnuke/* --tag careful --b plan=careful early=4   two set-ups in the same games, see below
    python scripts/measure_expansion.py ab --maps out/mapnuke/* --seeds 1 2 --tag careful --b plan=careful --win top=1.0 --keep mages=0.5 armies=0.2
    python scripts/measure_expansion.py versus careful_a careful_b        the table and the verdict again
    python scripts/measure_expansion.py parts                             all parts and their versions
    python scripts/measure_expansion.py play --maps out/mapnuke/* --tag before --trace
    python scripts/measure_expansion.py idle before                       what the soldiers did all year, and why not something better
    python scripts/measure_expansion.py losses before nerve              how many soldiers attacks cost, against what the bot expects
    python scripts/measure_expansion.py idle before --nation 60           the same as a diary; add --who 154 to follow one commander

All nations have an imprisoned god, see docs/bot/trying-changes.md. scripts/tune_bot.py searches for better numbers by itself.
`ab` plays every start twice. Half the nations have set-up --a and half --b, and in the second game they swap, so each nation is compared with
itself in the same place. What is not named stays as it is today. The results are kept as TAG_a and TAG_b, for `show` and `idle`.
Always compare the same maps and seeds: one lucky nation moves an average more than most ideas do.

The win rule is given before playing and is kept with the run. `--win top=1.0`: the second set-up wins if the top half ends with at least
one land more, and the gain is larger than its margin. `--keep mages=0.5`: it may at most be half a mage worse, margin included. For what is
counted lost (commanders, soldiers, armies, gold), a gain is a drop. The names: lands, top, forts, building, begun, mages, research,
commanders, soldiers, armies, gold. Every margin is two standard errors of the difference, paired game by game; a game is one start (map
and seed), which `ab` plays twice. With --win, `ab` stops early when the gain is out of reach, and the rule is then NOT MET; --play-all plays on.
A start where a turn could not be read, that ended early or that failed is left out of both sides.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import defaultdict
from dataclasses import replace
from itertools import takewhile
from multiprocessing import Event, Pool
from pathlib import Path
from statistics import mean

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")            # numpy sets aside a gigabyte for each process otherwise

import numpy as np  # noqa: E402

from claudeminions.battles import battle_forecast, quick_battle  # noqa: E402
from claudeminions.bot.decisions.swappable_parts import PARTS  # noqa: E402
from claudeminions.bot.decisions.temperament import STEWARD, setting, tuned  # noqa: E402
from claudeminions.bot_lab import measured_game, soldier_trace  # noqa: E402
from claudeminions.bot_lab.part_scores import fights as part_fights, table  # noqa: E402
from claudeminions.dominions import game_limit, game_tables, pretender  # noqa: E402
from claudeminions.dominions.hosted_game import write_whole  # noqa: E402

OUT = Path("out/expansion")
# lands at the start of month 1, 2, ...: the least that guides ask for (12 in a year), and a strong opening (20 and more)
LEAST = [1, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]
STRONG = [1, 1, 2, 3, 4, 5, 7, 9, 12, 14, 16, 18, 20]
ENOUGH = None           # set in the workers by `listen`


def listen(event) -> None:
    """Every worker knows the event that says to begin no more games."""
    global ENOUGH
    ENOUGH = event


def play(job: tuple) -> dict | None:
    """One game, or None if it was not begun because enough were played."""
    if ENOUGH and ENOUGH.is_set():
        return None
    world, seed, months, a, b, swapped, traced, god = job
    try:
        sides = measured_game.sides(measured_game.nations(Path(world), seed), a, b, swapped)
        return measured_game.play(Path(world), seed, months, sides, traced=traced, god=god) | {"swapped": swapped}
    except Exception as exc:            # one broken game must not take the others down with it: it is noted as lost
        return {"map": Path(world).name, "seed": seed, "swapped": swapped, "failed": f"{type(exc).__name__}: {exc}"}


def value(text: str):
    """A number, True or False, or the name of a version."""
    try:
        return {"True": True, "False": False}[text] if text in ("True", "False") else float(text) if "." in text else int(text)
    except ValueError:
        return text


def setup(text: str) -> tuple:
    """One NAME=VALUE of a set-up. Whoever mistypes a name is told what there is."""
    name, _, given = text.partition("=")
    try:
        tuned(STEWARD, {name: value(given)})
    except ValueError as wrong:
        raise argparse.ArgumentTypeError(str(wrong)) from None
    if isinstance(value(given), str) != isinstance(setting(STEWARD, name), str):
        raise argparse.ArgumentTypeError(f"{name} is like {setting(STEWARD, name)}, not {given or 'nothing'}.")
    return name, value(given)


def starts(args) -> list[tuple[str, int]]:
    """The map and seed of every start, in the order they are played."""
    return [(str(m), s) for s in args.seeds for m in args.maps if Path(m).is_dir()]


def games(args, a: dict, b: dict, swaps: tuple[bool, ...] = (False,), enough=None):
    """Plays every start, once for each of *swaps*, and hands over the games as they end. Once *enough* is set, only the running games are played on."""
    jobs = [(m, s, args.months, a, b, swapped, args.trace, args.god) for m, s in starts(args) for swapped in swaps]
    if not jobs:
        sys.exit("There are no such maps.")
    with Pool(min(args.workers, len(jobs)), listen, (enough,)) as pool:
        for g in filter(None, pool.imap_unordered(play, jobs)):
            told = g.get("failed") or ", ".join(f"{game_tables.nation(int(n)).name} {c[-1] if c else 0}" for n, c in g["curves"].items())
            took = "" if "failed" in g else f", {g['seconds']} s"
            print(f"{g['map']} seed {g['seed']}{took}: {told}", flush=True)
            yield g


def keep(tag: str, dials: dict, done: list[dict], lost: list[dict], **more) -> None:
    """*lost* are the starts that gave no game. More is kept as it is: "rule", "mixed", "stopped"."""
    OUT.mkdir(parents=True, exist_ok=True)
    write_whole(OUT / f"{tag}.json", json.dumps({"dials": dials, **more, "games": done, "lost": lost}))


def run(args) -> None:
    dials, done, lost = dict(args.set), [], []
    keep(args.tag, dials, done, lost)
    for g in games(args, dials, dials):
        (lost if "failed" in g else done).append(lost_start(g) if "failed" in g else g)
        keep(args.tag, dials, done, lost)
    show([args.tag])


def lost_start(*two: dict) -> dict:
    """What is noted of a start that gave no game."""
    return {"map": two[0]["map"], "seed": two[0]["seed"], "why": "; ".join(g["failed"] for g in two if "failed" in g)}


def rule_of(args) -> dict:
    """The win rule as it was asked for, or nothing."""
    if args.keep and not args.win:
        sys.exit("--keep needs a --win beside it.")
    return {"win": dict([args.win]), "keep": dict(args.keep)} if args.win else {}


def differ(a: dict, b: dict) -> set[str]:
    """What two set-ups do not have in common."""
    return {k for k in a | b if setting(tuned(STEWARD, a), k) != setting(tuned(STEWARD, b), k)}


def ab(args) -> None:
    a, b, one, two, waiting, lost, rule = dict(args.a), dict(args.b), [], [], {}, [], rule_of(args)
    plan, settled, enough, stopped = [(Path(m).name, s) for m, s in starts(args)], {}, Event(), None
    if not differ(a, b):
        sys.exit("Both set-ups are the same.")
    tags = [f"{args.tag}_a", f"{args.tag}_b"]

    def kept() -> None:
        for tag, dials, lot in zip(tags, (a, b), (one, two)):
            keep(tag, dials, lot, lost, mixed=True, rule=rule, stopped=stopped)
    kept()                                              # the rule is on disk before the first game ends
    for g in games(args, a, b, (False, True), enough):
        start = g["map"], g["seed"]
        if start not in waiting:
            waiting[start] = g
            continue
        pair = sorted((waiting.pop(start), g), key=lambda x: x["swapped"])
        settled[start] = None
        if any("failed" in x for x in pair):
            lost.append(lost_start(*pair))
        else:
            both = measured_game.sorted_out(*pair)
            for lot, game in zip((one, two), both):
                lot.append(game)
            if not any(spoiled(x, args.months + 1) for x in both):
                settled[start] = [to_the_end(x, args.months + 1) for x in both]
        if rule and not args.play_all and not stopped:
            first = [settled[s] for s in takewhile(settled.__contains__, plan)]             # in the order planned: quick games must not decide
            if after := table.stop_after(rule, first, len(plan)):
                stopped = {"after": after, "of": len(plan)}
                enough.set()
                print(f"Stopped after {after} of {len(plan)} starts: the gain wanted is out of reach. The running games are played to their end.", flush=True)
        kept()
    lost += [{"map": g["map"], "seed": g["seed"], "why": g.get("failed") or "stopped before its second game"} for g in waiting.values()]
    kept()
    versus(tags)


def spoiled(g: dict, months: int) -> tuple[str, str] | None:
    """(kind, why) a game must not be counted. *months* is the length of a full curve."""
    if gaps := g.get("gaps"):
        return "unreadable turns", "; ".join(f"{game_tables.nation(x['nation']).name} month {x['month']}, {x['why']}" for x in gaps)
    if g.get("stopped") or max(map(len, g["curves"].values())) < months:
        return "ended early", g.get("stopped") or "no reason noted"
    return None


def to_the_end(g: dict, months: int) -> dict:
    """The game with every curve *months* long: who was wiped out has nothing from then on."""
    return g | {"curves": {n: c + [0] * (months - len(c)) for n, c in g["curves"].items()}}


def counted(tags: list[str]) -> tuple[list[dict], list[list[dict]], list[str]]:
    """The runs, their games from the starts that all of them played properly (in the same order), and what was left out and why."""
    runs = [json.loads((OUT / f"{t}.json").read_text("utf-8")) for t in tags]
    played = [{(g["map"], g["seed"]): g for g in r["games"]} for r in runs]
    failed = [{(x["map"], x["seed"]): ("failed to start", x["why"]) for x in r.get("lost", [])} for r in runs]
    months = max((len(c) for p in played for g in p.values() for c in g["curves"].values()), default=0)
    bad = [f | {k: why for k, g in p.items() if (why := spoiled(g, months))} for p, f in zip(played, failed)]
    starts = set().union(*played, *failed)
    begun = {k: {p[k].get("start") for p in played if k in p} - {None} for k in starts}          # the first turn that was played from
    for lot in bad:
        lot |= {k: ("other homes", "the runs did not begin from the same first turn") for k, turns in begun.items() if len(turns) > 1 and k not in lot}
    same = sorted(set.intersection(*(set(p) for p in played)) - set().union(*bad), key=str)
    out = len(starts) - len(same)
    notes = [f"LEFT OUT, each with its pair: {out} of {len(starts)} games." if out else f"Games counted: all {len(starts)}."]
    for t, p, lot in zip(tags, played, bad):
        if lot or len(p) < len(starts):
            kinds = [f"{kind} {sum(x == kind for x, _ in lot.values())}" for kind in ("unreadable turns", "ended early", "failed to start", "other homes")]
            missing = len(starts - set(p) - set(lot))
            notes.append(f"  {t}: " + ", ".join(kinds) + (f", not played {missing}" if missing else ""))
            notes += [f"    {k[0]} seed {k[1]}: {why}" for k, (_, why) in sorted(lot.items(), key=str)]
    if unsure := sum(any(not p[k].get("start") for p in played) for k in same):
        notes.append(f"NOT CHECKED whether both began from the same first turn: {unsure} games. Older records do not say.")
    return runs, [[to_the_end(p[k], months) for k in same] for p in played], notes


def versus(tags: list[str]) -> None:
    """How two runs compare: every measure side by side, what the scores say about the parts that differ, and the win rule."""
    runs, lots, notes = counted(tags)
    print("\n" + "\n".join(notes))
    if not lots[0]:
        print("No game is left to compare.")
        return
    a, b = (r["dials"] for r in runs)
    pairs = table.paired(*lots)
    months = len(next(iter(lots[0][0]["curves"].values()))) - 1
    print(f"\n{tags[1]} against {tags[0]} after {months} months. ± is two standard errors of the difference, paired game by game.")
    print("\n".join(table.side_by_side(pairs, *tags)))
    for t, lot in zip(tags, lots):
        if silent := silences([x for g in lot for x in g["rows"]]):
            print(f"CHECK questions/recruitable_units.py, {t}: forts that offered nobody, " + ", ".join(f"{game_tables.nation(n).name} {c}" for n, c in silent.items()))
    changed = differ(a, b)
    headings = {PARTS[k].scores for k in changed} if changed <= set(PARTS) else set()             # a number may change anything
    lines = table.versus([{**g, "tag": t, "dials": r["dials"]} for t, r, lot in zip(tags, runs, lots) for g in lot], *tags, headings)
    if lines:
        print(f"\n{', '.join(sorted(headings - {''})) or 'Everything'} (docs/bot/measures.md; ± is two standard errors):")
        print("\n".join("  " + x for x in lines))
    if rule := runs[1].get("rule"):
        print("\n" + "\n".join(table.verdict(rule, pairs, runs[1].get("stopped"))))
    else:
        print("\nNo win rule was written down before this run.")
    print(f"\nLands month by month and by nation: python scripts/measure_expansion.py show {' '.join(tags)}")


def parts(args) -> None:
    for name, part in sorted(PARTS.items()):
        print(f"{name:12}{', '.join(part.versions):40}{part.about}")


def silences(rows: list[dict]) -> dict[int, int]:
    """Nation -> how often one of its forts had nobody to offer. Results from before this was counted have none."""
    out = defaultdict(int)
    for r in rows:
        out[r["nation"]] += r.get("silent forts", 0)
    return {n: c for n, c in sorted(out.items()) if c}


def show(tags: list[str]) -> None:
    _, lots, notes = counted(tags)
    print("\n" + "\n".join(notes))
    if not lots[0]:
        return
    runs = {t: {(g["map"], g["seed"]): g for g in lot} for t, lot in zip(tags, lots)}
    same = list(runs[tags[0]])
    print(f"\n{len(same)} games. Lands at the start of each month:")
    months = max(len(c) for r in runs.values() for k in same for c in r[k]["curves"].values())
    line = lambda name, xs: print(f"  {name:14}" + "".join(f"{x:6.1f}" for x in xs))                                # noqa: E731
    line("month", range(1, months + 1))
    line("least", LEAST[:months])
    line("strong", STRONG[:months])
    for t, r in runs.items():
        line(t, [mean(c[i] for k in same for c in r[k]["curves"].values()) for i in range(months)])
    ours = lambda r, k, who: [c[-1] for n, c in r[k]["curves"].items() if int(n) in who]                            # noqa: E731
    everyone = {n for group in measured_game.NATIONS for n in group}
    print("\nLands at the end, by how hard the nations are to play. The first group is our score:")
    middle = everyone - {*measured_game.LEADERS, *measured_game.HARD}
    groups = (("top half", set(measured_game.LEADERS)), ("middle", middle), ("hard to play", set(measured_game.HARD)), ("all", everyone))
    for name, who in groups:
        print(f"  {name:14}" + "; ".join(f"{t} {mean(ends):.1f}" for t, r in runs.items() if (ends := [x for k in same for x in ours(r, k, who)])))
        for t in tags[1:]:                                      # nations in one game share their luck, so each game counts once
            gap = [mean(a) - mean(ours(runs[tags[0]], k, who)) for k in same if (a := ours(runs[t], k, who))]
            if len(gap) > 1:
                pair = table.Pair(0, 0, gap)
                told = f"{pair.gap:+.1f} lands, ± {pair.margin:.1f}"
                print(f"    {t} against {tags[0]}: {told} (two standard errors, paired by game), {len(gap)} games")
    for t, r in runs.items():
        ends, rows = defaultdict(list), [x for k in same for x in r[k]["rows"]]
        for k in same:
            for n, c in r[k]["curves"].items():
                ends[game_tables.nation(int(n)).name].append(c[months - 1])
        fights = [f for k in same for f in r[k]["fights"] if f["foe"] <= 4]
        print(f"\n{t}\n  at the end: " + "; ".join(f"{n} {', '.join(map(str, sorted(e)))}" for n, e in sorted(ends.items())))
        if silent := silences(rows):
            print("  CHECK questions/recruitable_units.py, forts that offered no soldiers or no commanders, counted each month: "
                  + ", ".join(f"{game_tables.nation(n).name} {c}" for n, c in silent.items()))
        print(f"  attacks on free people: won {sum(f['won'] for f in fights)} of {len(fights)}")
        for a, b in ((1, 3), (4, 6), (7, 9), (10, 12)):
            some = [x for x in rows if a <= x["month"] <= b]
            if some:
                avg = lambda key: mean(x[key] for x in some)                                                        # noqa: E731
                print(f"  months {a}-{b}: soldiers {avg('army'):.0f}, parties {avg('parties'):.1f}, attacks {avg('attacks'):.1f}, forts {avg('forts'):.1f}, "
                      f"gold unspent {avg('left'):.0f} of {avg('gold'):.0f}")
                if "soldiers" in some[0]:
                    print("      gold for " + ", ".join(f"{key} {avg(key):.0f}" for key in measured_game.spent([])))


def idle(args) -> None:
    games = [g for g in json.loads((OUT / f"{args.tag}.json").read_text("utf-8"))["games"]
             if (not args.map or g["map"] == args.map) and (not args.seed or g["seed"] == args.seed)]
    everyone = {n for group in measured_game.NATIONS for n in group}
    groups = {"top": set(measured_game.LEADERS), "middle": everyone - {*measured_game.LEADERS, *measured_game.HARD}, "hard": set(measured_game.HARD)}
    print(soldier_trace.diary(games, args.nation, args.who) if args.nation else soldier_trace.report(games, groups))


def losses(tags: list[str]) -> None:
    """The dead of every attack by its odds, and the numbers for `battle_forecast.Curve` that suit them."""
    fights = [x for t in tags for g in json.loads((OUT / f"{t}.json").read_text(encoding="utf8"))["games"] for x in g["fights"]
              if x.get("fell") is not None and x["odds"] > 0 and sum(x["fell"].values()) <= sum(x["ours"].values())]
    share = lambda x: sum(x["fell"].values()) / max(1, sum(x["ours"].values()))                                     # noqa: E731
    won, lost = (sorted((x for x in fights if bool(x["won"]) is w), key=lambda x: x["odds"]) for w in (True, False))
    print(f"{len(won)} attacks won, {len(lost)} lost; a lost one costs {mean(map(share, lost)) if lost else 0:.0%} of the army")
    if not won:
        return
    odds, dead, men = (np.array(x) for x in zip(*((x["odds"], share(x), quick_battle.men(part_fights.met(x).ours)) for x in won)))
    now, size = battle_forecast.TAUGHT.curve, men / battle_forecast.MEN
    fits = {(d, e, s): ((np.minimum(now.most, d / odds ** e * size ** s) - dead) ** 2).sum()
            for d in np.arange(.08, .41, .02) for e in np.arange(0, 1.65, .1) for s in np.arange(0, .41, .05)}
    d, e, s = map(float, min(fits, key=fits.get))
    fit = replace(now, dead=d, ease=e, size=s)
    print(f"best numbers: dead={d:.2f} ease={e:.2f} size={s:.2f}")
    for name, by in (("odds", odds), ("men", men)):
        print(f"  {name:>5}  fights  died  expected  best")
        for part in np.array_split(np.argsort(by, kind="stable"), 8):
            if len(part):
                says = lambda c: mean(c.toll(*x) for x in zip(odds[part], men[part]))                                # noqa: E731
                print(f"  {by[part].mean():5.2f}  {len(part):6}  {dead[part].mean():4.0%}  {says(now):8.0%}  {says(fit):4.0%}")


def amount(text: str) -> tuple[str, float]:
    """One NAME=NUMBER of a win rule."""
    name, _, given = text.partition("=")
    try:
        number = float(given)
    except ValueError:
        number = -1
    if name not in table.MEASURES or number < 0:
        raise argparse.ArgumentTypeError(f"{text} is not NAME=NUMBER with a number of 0 or more. The names are {', '.join(table.MEASURES)}.")
    return name, number


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(required=True)
    some = dict(nargs="*", type=setup, default=[], metavar="NAME=VALUE")
    for name, does in (("play", run), ("ab", ab)):
        p = sub.add_parser(name)
        p.add_argument("--maps", nargs="+", required=True)
        p.add_argument("--seeds", nargs="+", type=int, default=[1])
        p.add_argument("--months", type=int, default=12)
        p.add_argument("--tag", required=True, help="the name to keep the result under")
        p.add_argument("--workers", type=int, default=max(6, game_limit.SLOTS), help="games side by side; hosting also waits for one of the slots of game_limit.py")
        p.add_argument("--god", default=measured_game.GOD, choices=pretender.GODS, help="whom all nations get; awake ones only to play from old starts")
        p.add_argument("--trace", action="store_true", help="note what every party did and why, for `idle`")
        p.set_defaults(run=does)
        if does is run:
            p.add_argument("--set", **some, help="another version of a part, or a number from claudeminions/bot/bot_settings.py")
        else:
            p.add_argument("--a", **some, help="the first set-up, today's bot if left out")
            p.add_argument("--b", **some, help="the second one")
            p.add_argument("--win", type=amount, metavar="NAME=GAIN", help="the measure that decides, and the gain that counts, like top=1.0")
            p.add_argument("--keep", nargs="*", type=amount, default=[], metavar="NAME=MOST", help="what must not get worse, and by how much at most")
            p.add_argument("--play-all", action="store_true", help="play every start, also when the --win gain is out of reach")
    p = sub.add_parser("versus", help="compare two runs that exist, as `ab` does")
    p.add_argument("tags", nargs=2)
    p.set_defaults(run=lambda a: versus(a.tags))
    p = sub.add_parser("parts")
    p.set_defaults(run=parts)
    p = sub.add_parser("idle")
    p.add_argument("tag")
    p.add_argument("--nation", type=int, default=0)
    p.add_argument("--who", type=int, default=0, help="the number of a commander, as the diary shows it")
    p.add_argument("--map", default="", help="only games on this map")
    p.add_argument("--seed", type=int, default=0)
    p.set_defaults(run=idle)
    p = sub.add_parser("losses")
    p.add_argument("tags", nargs="+")
    p.set_defaults(run=lambda a: losses(a.tags))
    p = sub.add_parser("show")
    p.add_argument("tags", nargs="+")
    p.set_defaults(run=lambda a: show(a.tags))
    args = ap.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
