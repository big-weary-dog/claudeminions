"""How well does our bot expand? It plays every nation in real games, and is held against what good players reach.

    python scripts/growth.py play --maps out/mapnuke/* --tag before
    python scripts/growth.py play --maps out/mapnuke/* --tag nerve --set nerve=1.0
    python scripts/growth.py play --maps out/mapnuke/* --tag alone --set plan=alone         another version of a part of the brain
    python scripts/growth.py show before nerve
    python scripts/growth.py ab --maps out/mapnuke/* --tag careful --b plan=careful early=4   two set-ups in the same games, see below
    python scripts/growth.py parts                             all parts and their versions
    python scripts/growth.py play --maps out/mapnuke/* --tag before --trace
    python scripts/growth.py idle before                       what the soldiers did all year, and why not something better
    python scripts/growth.py losses before nerve              how many soldiers attacks cost, against what the bot expects
    python scripts/growth.py idle before --nation 60           the same as a diary; add --who 154 to follow one commander

Gods have an ordinary build and stay at home. scripts/tune.py searches for better numbers by itself.
`ab` plays every start twice. Half the nations have set-up --a and half --b, and in the second game they swap, so each nation is compared with
itself in the same place. What is not named stays as it is today. The results are kept as TAG_a and TAG_b, for `show` and `idle`.
Always compare the same maps and seeds: one lucky nation moves an average more than most ideas do.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import defaultdict
from dataclasses import replace
from multiprocessing import Pool
from pathlib import Path
from statistics import mean, stdev

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")            # numpy sets aside a gigabyte for each process otherwise

import numpy as np                                                                   # noqa: E402

from pforge.lab import scores, trace, trial                                          # noqa: E402
from pforge.players import forecast, gamedata                                        # noqa: E402
from pforge.players.brain.parts import PARTS                                         # noqa: E402
from pforge.players.brain.temper import STEWARD, setting, tuned                      # noqa: E402

OUT = Path("out/growth")
# lands at the start of month 1, 2, ...: the least that guides ask for (12 in a year), and a strong opening (20 and more)
LEAST = [1, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]
STRONG = [1, 1, 2, 3, 4, 5, 7, 9, 12, 14, 16, 18, 20]


def play(job: tuple) -> dict:
    world, seed, months, a, b, swapped, traced = job
    return trial.play(Path(world), seed, months, trial.sides(trial.nations(Path(world), seed), a, b, swapped), traced=traced) | {"swapped": swapped}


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


def games(args, a: dict, b: dict, swaps: tuple[bool, ...] = (False,)):
    """Plays every start, once for each of *swaps*, and hands over the games as they end."""
    jobs = [(str(m), s, args.months, a, b, swapped, args.trace) for s in args.seeds for m in args.maps if Path(m).is_dir() for swapped in swaps]
    if not jobs:
        sys.exit("There are no such maps.")
    with Pool(min(args.workers, len(jobs))) as pool:
        for g in pool.imap_unordered(play, jobs):
            print(f"{g['map']} seed {g['seed']}, {g['seconds']} s: " + ", ".join(f"{gamedata.nation(int(n)).name} {c[-1]}" for n, c in g["curves"].items()), flush=True)
            yield g


def keep(tag: str, dials: dict, done: list[dict], **more) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{tag}.json").write_text(json.dumps({"dials": dials, **more, "games": done}), "utf-8")


def run(args) -> None:
    dials, done = dict(args.set), []
    for g in games(args, dials, dials):
        done.append(g)
        keep(args.tag, dials, done)
    show([args.tag])


def differ(a: dict, b: dict) -> set[str]:
    """What two set-ups do not have in common."""
    return {k for k in a | b if setting(tuned(STEWARD, a), k) != setting(tuned(STEWARD, b), k)}


def ab(args) -> None:
    a, b, one, two, waiting = dict(args.a), dict(args.b), [], [], {}
    if not differ(a, b):
        sys.exit("Both set-ups are the same.")
    tags = [f"{args.tag}_a", f"{args.tag}_b"]
    for g in games(args, a, b, (False, True)):
        start = g["map"], g["seed"]
        if start not in waiting:
            waiting[start] = g
            continue
        for lot, game in zip((one, two), trial.sorted_out(*sorted((waiting.pop(start), g), key=lambda x: x["swapped"]))):
            lot.append(game)
        keep(tags[0], a, one, mixed=True)
        keep(tags[1], b, two, mixed=True)
    versus(tags)


def versus(tags: list[str]) -> None:
    """How two runs compare: lands first, then what the scores say about the parts that differ."""
    show(tags)
    runs = [json.loads((OUT / f"{t}.json").read_text("utf-8")) for t in tags]
    a, b = (r["dials"] for r in runs)
    changed = differ(a, b)
    headings = {PARTS[k].scores for k in changed} if changed <= set(PARTS) else set()             # a number may change anything
    lines = scores.versus([{**g, "tag": t, "dials": r["dials"]} for t, r in zip(tags, runs) for g in r["games"]], *tags, headings)
    print(f"\n{tags[1]} against {tags[0]}, {', '.join(sorted(headings - {''})) or 'everything'} (docs/SCORES.md):")
    print("\n".join("  " + x for x in lines) or "  Whole games do not measure this, or nothing changed. scripts/scores.py has the staged fights.")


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
    runs = {t: {(g["map"], g["seed"]): g for g in json.loads((OUT / f"{t}.json").read_text("utf-8"))["games"]} for t in tags}
    for t, r in runs.items():
        full = max(len(c) for g in r.values() for c in g["curves"].values())
        for k in [k for k, g in r.items() if g.get("stopped") or max(map(len, g["curves"].values())) < full]:
            print(f"Left out: {t}, {k[0]} seed {k[1]} stopped early. {r.pop(k).get('stopped', '')}")
    same = set.intersection(*(set(r) for r in runs.values()))
    print(f"\n{len(same)} games that all have in common. Lands at the start of each month:")
    months = max(len(c) for r in runs.values() for k in same for c in r[k]["curves"].values())
    for c in (c for r in runs.values() for k in same for c in r[k]["curves"].values()):
        c += [0] * (months - len(c))                            # who was wiped out has nothing
    line = lambda name, xs: print(f"  {name:14}" + "".join(f"{x:6.1f}" for x in xs))                                # noqa: E731
    line("month", range(1, months + 1))
    line("least", LEAST[:months])
    line("strong", STRONG[:months])
    for t, r in runs.items():
        line(t, [mean(c[i] for k in same for c in r[k]["curves"].values()) for i in range(months)])
    ours = lambda r, k, who: [c[-1] for n, c in r[k]["curves"].items() if int(n) in who]                            # noqa: E731
    everyone = {n for group in trial.NATIONS for n in group}
    print("\nLands at the end, by how hard the nations are to play. The first group is our score:")
    for name, who in (("top half", set(trial.LEADERS)), ("middle", everyone - {*trial.LEADERS, *trial.HARD}), ("hard to play", set(trial.HARD))):
        print(f"  {name:14}" + "; ".join(f"{t} {mean(ends):.1f}" for t, r in runs.items() if (ends := [x for k in same for x in ours(r, k, who)])))
        for t in tags[1:]:                                      # nations in one game share their luck, so each game counts once
            gap = [mean(a) - mean(ours(runs[tags[0]], k, who)) for k in same if (a := ours(runs[t], k, who))]
            if len(gap) > 1:
                print(f"    {t} against {tags[0]}: {mean(gap):+.1f} lands, give or take {2 * stdev(gap) / len(gap) ** 0.5:.1f}, {len(gap)} games")
    first = runs[tags[0]]
    for t in tags[1:]:                                          # the same nation in the same place, so that luck with the map cancels out
        for name, count in (("at the end", lambda c: c[-1]), ("on average", mean)):
            gap = [count(c) - count(first[k]["curves"][n]) for k in same for n, c in runs[t][k]["curves"].items()]
            print(f"  {t} against {tags[0]}, {name}: {mean(gap):+.1f} lands, give or take {2 * stdev(gap) / len(gap) ** 0.5:.1f}")
    for t, r in runs.items():
        ends, rows = defaultdict(list), [x for k in same for x in r[k]["rows"]]
        for k in same:
            for n, c in r[k]["curves"].items():
                ends[gamedata.nation(int(n)).name].append(c[months - 1])
        fights = [f for k in same for f in r[k]["fights"] if f["foe"] <= 4]
        print(f"\n{t}\n  at the end: " + "; ".join(f"{n} {', '.join(map(str, sorted(e)))}" for n, e in sorted(ends.items())))
        if silent := silences(rows):
            print("  CHECK ask/hiring.py, forts that offered no soldiers or no commanders, counted each month: "
                  + ", ".join(f"{gamedata.nation(n).name} {c}" for n, c in silent.items()))
        print(f"  attacks on free people: won {sum(f['won'] for f in fights)} of {len(fights)}")
        for a, b in ((1, 3), (4, 6), (7, 9), (10, 12)):
            some = [x for x in rows if a <= x["month"] <= b]
            if some:
                avg = lambda key: mean(x[key] for x in some)                                                        # noqa: E731
                print(f"  months {a}-{b}: soldiers {avg('army'):.0f}, parties {avg('parties'):.1f}, attacks {avg('attacks'):.1f}, forts {avg('forts'):.1f}, "
                      f"gold unspent {avg('left'):.0f} of {avg('gold'):.0f}")
                if "soldiers" in some[0]:
                    print("      gold for " + ", ".join(f"{key} {avg(key):.0f}" for key in trial.spent([])))


def idle(args) -> None:
    games = [g for g in json.loads((OUT / f"{args.tag}.json").read_text("utf-8"))["games"]
             if (not args.map or g["map"] == args.map) and (not args.seed or g["seed"] == args.seed)]
    everyone = {n for group in trial.NATIONS for n in group}
    groups = {"top": set(trial.LEADERS), "middle": everyone - {*trial.LEADERS, *trial.HARD}, "hard": set(trial.HARD)}
    print(trace.diary(games, args.nation, args.who) if args.nation else trace.report(games, groups))


def losses(tags: list[str]) -> None:
    """The dead of every attack by its odds, and the numbers for `forecast.Curve` that suit them."""
    fights = [x for t in tags for g in json.loads((OUT / f"{t}.json").read_text(encoding="utf8"))["games"] for x in g["fights"]
              if x.get("fell") is not None and x["odds"] > 0 and sum(x["fell"].values()) <= sum(x["ours"].values())]
    share = lambda x: sum(x["fell"].values()) / max(1, sum(x["ours"].values()))                                     # noqa: E731
    won, lost = (sorted((x for x in fights if bool(x["won"]) is w), key=lambda x: x["odds"]) for w in (True, False))
    print(f"{len(won)} attacks won, {len(lost)} lost; a lost one costs {mean(map(share, lost)) if lost else 0:.0%} of the army")
    odds, dead = np.array([x["odds"] for x in won]), np.array([share(x) for x in won])
    fits = {(d, e): ((np.minimum(forecast.MOST, d / odds ** e) - dead) ** 2).sum() for d in np.arange(.08, .30, .01) for e in np.arange(0, 1.55, .05)}
    d, e = min(fits, key=fits.get)
    now, fit = forecast.TAUGHT.curve, replace(forecast.TAUGHT.curve, dead=float(d), ease=float(e))
    print(f"best numbers: dead={d:.2f} ease={e:.2f}\n  odds  fights  died  expected  best")
    for part in np.array_split(np.arange(len(won)), 8):
        if len(part):
            says = lambda c: mean(c.toll(o) for o in odds[part])                                                     # noqa: E731
            print(f"  {odds[part].mean():4.2f}  {len(part):6}  {dead[part].mean():4.0%}  {says(now):8.0%}  {says(fit):4.0%}")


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
        p.add_argument("--workers", type=int, default=6)
        p.add_argument("--trace", action="store_true", help="note what every party did and why, for `idle`")
        p.set_defaults(run=does)
        if does is run:
            p.add_argument("--set", **some, help="another version of a part, or a number from pforge/players/dials.py")
        else:
            p.add_argument("--a", **some, help="the first set-up, today's bot if left out")
            p.add_argument("--b", **some, help="the second one")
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
