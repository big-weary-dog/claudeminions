"""How well does our bot expand? It plays every nation in real games, and is held against what good players reach.

    python scripts/growth.py play --maps out/mapnuke/* --tag before
    python scripts/growth.py play --maps out/mapnuke/* --tag nerve --set nerve=1.0
    python scripts/growth.py show before nerve
    python scripts/growth.py play --maps out/mapnuke/* --tag before --trace
    python scripts/growth.py idle before                       what the soldiers did all year, and why not something better
    python scripts/growth.py idle before --nation 60           the same as a diary; add --who 154 to follow one commander

Gods have an ordinary build and stay at home. scripts/tune.py searches for better numbers by itself.
Always compare the same maps and seeds: one lucky nation moves an average more than most ideas do.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import defaultdict
from multiprocessing import Pool
from pathlib import Path
from statistics import mean, stdev

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")            # numpy sets aside a gigabyte for each process otherwise

from pforge.players import gamedata, trace, trial                                    # noqa: E402

OUT = Path("out/growth")
# lands at the start of month 1, 2, ...: the least that guides ask for (12 in a year), and a strong opening (20 and more)
LEAST = [1, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]
STRONG = [1, 1, 2, 3, 4, 5, 7, 9, 12, 14, 16, 18, 20]


def play(job: tuple) -> dict:
    world, seed, months, dials, traced = job
    return trial.play(Path(world), seed, months, dict.fromkeys(trial.nations(Path(world), seed), dials), traced=traced)


def number(text: str):
    return {"True": True, "False": False}[text] if text in ("True", "False") else float(text) if "." in text else int(text)


def run(args) -> None:
    dials = {k: number(v) for k, v in (x.split("=") for x in args.set)}
    jobs = [(str(m), s, args.months, dials, args.trace) for s in args.seeds for m in args.maps if Path(m).is_dir()]
    games, file = [], OUT / f"{args.tag}.json"
    OUT.mkdir(parents=True, exist_ok=True)
    with Pool(min(args.workers, len(jobs))) as pool:
        for g in pool.imap_unordered(play, jobs):
            games.append(g)
            file.write_text(json.dumps({"dials": dials, "games": games}), "utf-8")
            print(f"{g['map']} seed {g['seed']}, {g['seconds']} s: " + ", ".join(f"{gamedata.nation(int(n)).name} {c[-1]}" for n, c in g["curves"].items()), flush=True)
    show([args.tag])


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
            print("  CHECK brief.hiring, forts that offered no soldiers or no commanders, counted each month: "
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


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(required=True)
    p = sub.add_parser("play")
    p.add_argument("--maps", nargs="+", required=True)
    p.add_argument("--seeds", nargs="+", type=int, default=[1])
    p.add_argument("--months", type=int, default=12)
    p.add_argument("--tag", required=True, help="the name to keep the result under")
    p.add_argument("--set", nargs="*", default=[], metavar="DIAL=NUMBER", help="change a knob from pforge/players/dials.py")
    p.add_argument("--workers", type=int, default=6)
    p.add_argument("--trace", action="store_true", help="note what every party did and why, for `idle`")
    p.set_defaults(run=run)
    p = sub.add_parser("idle")
    p.add_argument("tag")
    p.add_argument("--nation", type=int, default=0)
    p.add_argument("--who", type=int, default=0, help="the number of a commander, as the diary shows it")
    p.add_argument("--map", default="", help="only games on this map")
    p.add_argument("--seed", type=int, default=0)
    p.set_defaults(run=idle)
    p = sub.add_parser("show")
    p.add_argument("tags", nargs="+")
    p.set_defaults(run=lambda a: show(a.tags))
    args = ap.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
