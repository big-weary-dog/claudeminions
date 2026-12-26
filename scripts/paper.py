"""The campaign on paper: does it match recorded games, and which rules expand best? See docs/PAPER.md.

    python scripts/paper.py check --maps out/mapnuke/* --games out/growth/val_*.json      against real games
    python scripts/paper.py arms --maps out/mapnuke/* --runs 600 today captains=6 hurry=2,captains=6
    python scripts/paper.py arms --maps out/mapnuke/* --facts steps=2 today
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from functools import lru_cache
from multiprocessing import Pool
from pathlib import Path
from statistics import mean, quantiles, stdev

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

from dataclasses import replace                                              # noqa: E402

import numpy as np                                                           # noqa: E402

from pforge.lab import paper, paper_plans                                # noqa: E402
from pforge.lab.scores import fit                                        # noqa: E402
from pforge.players import matchup                                       # noqa: E402
from pforge.players.forecast import Curve                                # noqa: E402
from pforge.players.match import Ground                                  # noqa: E402


@lru_cache(None)
def ground(folder: str) -> tuple:
    return Ground.read(Path(folder)), paper.starts(Path(folder))


def value(text: str):
    if "/" in text:
        return tuple(float(x) for x in text.split("/"))
    return {"True": True, "False": False}[text] if text in ("True", "False") else float(text) if "." in text else int(text) if text.lstrip("-").isdigit() else text


def rules(name: str) -> paper_plans.Rules:
    """'today', or knobs to turn: 'captains=6,hurry=2'. Any dial of the bot is one, and any field of `Rules`."""
    knobs = split([x for x in name.split(",") if x and x != "today"])
    if "curve" in knobs:
        knobs["curve"] = Curve(*knobs["curve"])
    return paper_plans.Rules.turned(knobs)


def run(job: tuple) -> dict:
    folder, seed, name, facts = job
    if ":" in name:                                                         # facts of this arm alone: 'steps=2:captains=4'
        own, name = name.split(":")
        facts = {**facts, **split(own.split(","))}
    year = paper.play(paper.World.draw(*ground(folder), seed, replace(paper.FACTS, **facts)), rules(name))
    return {"lands": year.lands, "rows": year.rows, "fights": year.fights}


def many(pool, maps: list[str], runs: int, names: list[str], facts: dict, first: int = 0) -> dict[str, list[dict]]:
    out = {}
    for name in names:
        out[name] = pool.map(run, [(maps[(first + i) % len(maps)], (first + i), name, facts) for i in range(runs)], 8)
    return out


def split(facts: list[str]) -> dict:
    return {k: value(v) for k, v in (x.split("=") for x in facts)}


def error(xs: list[float]) -> float:
    return stdev(xs) / len(xs) ** 0.5 if len(xs) > 1 else 0.0


def arms(args) -> None:
    names = args.names
    with Pool(args.workers) as pool:
        base = None
        print(f"{'lands':>12} {'against first':>15}  won  attacks  army wait lead   rules")
        for name in names:
            t = time.time()
            got = many(pool, args.maps, args.runs, [name], split(args.facts), args.first)[name]
            for _ in range(3 * args.fit):                                   # until the bot expects to win as often as it does
                got = many(pool, args.maps, args.runs, [name := fitted(name, got)], split(args.facts), args.first)[name]
            lands, f = [g["lands"][-1] for g in got], [x for g in got for x in g["fights"]]
            base = base or lands
            d = [a - b for a, b in zip(lands, base)]
            last = [g["rows"][-1] for g in got]
            print(f"{mean(lands):6.2f} ±{error(lands):4.2f} {mean(d):+8.2f} ±{error(d):4.2f} {mean(x[-1] for x in f):5.2f} {len(f) / len(got):7.1f} {mean(r['army'] for r in last):6.0f}"
                  f" {mean(r['waiting'] for r in last):4.0f} {mean(r['leaders'] for r in last):4.1f}   {name}  ({time.time() - t:.0f} s)", flush=True)


def fitted(name: str, got: list[dict]) -> str:
    """The same rules with the win curve that their own fights call for."""
    f = [x for g in got for x in g["fights"] if x[1] > 0 and x[3] > 0]
    a, b, c = fit(np.array([(1, math.log(x[3]), math.log(x[1] / 30)) for x in f]), np.array([x[4] for x in f], float))
    b = max(b, 0.3)
    parts = [x for x in name.split(":")[-1].split(",") if not x.startswith("curve=")]
    own = name.split(":")[0] + ":" if ":" in name else ""
    return f"{own}{','.join(parts)},curve={math.exp(-a / b):.3f}/{b:.2f}/{max(0.0, c / b):.2f}"


def recorded(files: list[str]) -> dict[str, list[float]]:
    rows, curves, fights = {}, [], []
    for file in files:
        for g in json.loads(Path(file).read_text("utf-8"))["games"]:
            if g.get("stopped") or max(map(len, g["curves"].values())) < 13:
                continue
            curves += [c for c in g["curves"].values()]
            fights += [x for x in g["fights"] if x["foe"] <= 4]
            for r in g["rows"]:
                rows.setdefault(r["month"], []).append(r)
    out = {"lands": [mean(c[i] for c in curves) for i in range(13)], "spread": stdev(c[-1] for c in curves)}
    for key in ("army", "waiting", "parties", "attacks"):
        out[key] = [mean(r[key] for r in rows[m]) for m in range(1, 13)]
    won = {m: [bool(x["won"]) for x in fights if x["month"] == m] for m in range(1, 13)}
    out["won"] = [mean(won[m]) if won[m] else 0 for m in range(1, 13)]
    out["all won"], out["games"] = mean(bool(x["won"]) for x in fights), len(curves)
    out["fights"] = [(sum(x["ours"].values()), matchup.margin(*({int(k): n for k, n in x[side].items()} for side in ("ours", "theirs"))), x["odds"] or 0)
                     for x in fights if x["ours"] and x["theirs"]]
    return out


def on_paper(got: list[dict]) -> dict[str, list[float]]:
    out = {"lands": [mean(g["lands"][i] for g in got) for i in range(13)], "spread": stdev(g["lands"][-1] for g in got)}
    for key in ("army", "waiting", "parties", "attacks"):
        out[key] = [mean(g["rows"][m][key] for g in got) for m in range(12)]
    f = [x for g in got for x in g["fights"]]
    won = [[x[-1] for x in f if x[0] == m] for m in range(1, 13)]
    out["won"], out["all won"], out["games"] = [mean(w) if w else 0 for w in won], mean(x[-1] for x in f), len(got)
    out["fights"] = [x[1:4] for x in f]
    return out


def check(args) -> None:
    """Month by month: real games above, paper below."""
    real = recorded(args.games)
    with Pool(args.workers) as pool:
        mine = on_paper(many(pool, args.maps, args.runs, [args.rules], split(args.facts))[args.rules])
    print(f"{real['games']} recorded years against {mine['games']} on paper. Lands at the end {real['lands'][-1]:.1f} (spread {real['spread']:.1f}) and "
          f"{mine['lands'][-1]:.1f} ({mine['spread']:.1f}). Attacks won {real['all won']:.2f} and {mine['all won']:.2f}.")
    for key in ("lands", "army", "waiting", "parties", "attacks", "won"):
        for who, x in (("game", real[key]), ("paper", mine[key])):
            print(f"{key if who == 'game' else '':>8} {who:>5} " + " ".join(f"{v:6.2f}" if key in ("attacks", "won") else f"{v:6.1f}" for v in x))
        off = mean(abs(a - b) for a, b in zip(real[key], mine[key])) / mean(real[key])
        print(f"{'':>8} {'off':>5} {off:.0%} a month on average")
    for i, what in enumerate(("Men sent", "Odds as they were", "Odds as we thought")):
        print(f"{what}, quarter/half/three quarters: game {quarters([x[i] for x in real['fights']])}, paper {quarters([x[i] for x in mine['fights']])}")


def quarters(x: list[float]) -> str:
    return "/".join(f"{q:.1f}" for q in quantiles(x, n=4))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(required=True)
    for name, do in (("check", check), ("arms", arms)):
        q = sub.add_parser(name)
        q.set_defaults(do=do)
        q.add_argument("--maps", nargs="+", required=True)
        q.add_argument("--runs", type=int, default=432)
        q.add_argument("--workers", type=int, default=4)
        q.add_argument("--facts", nargs="*", default=[])
        q.add_argument("--first", type=int, default=0)
        if name == "check":
            q.add_argument("--games", nargs="+", required=True)
            q.add_argument("--rules", default="today")
        else:
            q.add_argument("--fit", action="store_true", help="give each arm the win curve that suits it")
            q.add_argument("names", nargs="+")
    args = p.parse_args()
    args.do(args)


if __name__ == "__main__":
    main()
