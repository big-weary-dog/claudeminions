"""Makes the two tables behind the odds calculator from recorded fights, and says what each half is worth. Plays nothing.

    python scripts/odds_learn.py ../*/out               judges only
    python scripts/odds_learn.py ../*/out --write       and writes pforge/players/scouting.json (who stands there) and known.json (who wins)

Folders as in scripts/scores.py. Every fight is judged by tables made without all games from the same start. pforge/lab/odds.py does the work.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")            # numpy sets aside a gigabyte for each process otherwise

import numpy as np                                                          # noqa: E402

from pforge.lab import odds, school, scores                                 # noqa: E402
from pforge.players.ask import scouting                                     # noqa: E402
from pforge.players.forecast import taught                                  # noqa: E402

LOOKS = (1, 1), (2, 2), (3, 3), (4, 6), (7, 99)
PARTIES = (1, 9), (10, 19), (20, 34), (35, 9999)
BANDS = (0, 0.3, 0.5, 0.7, 0.8, 0.9, 0.95, 1.01)


def scouted(told: list[odds.Told]) -> None:
    print("SCOUTING alone, against who really stood there, and how often they were above the middle. (Only lands the bot attacked.)")
    lot = np.array(odds.held(told), float)
    for a, b in LOOKS:
        x = lot[(lot[:, 0] >= a) & (lot[:, 0] <= b)]
        if len(x):
            miss, half, most, above = x[:, 1:].mean(axis=0)
            print(f"  looks {a}-{b}: {len(x):5}   off by {miss:.0%}   in the 50% range {half:.0%}, in the 90% range {most:.0%}, above {above:.0%}")


def fought(lot: list[odds.Judged]) -> None:
    y, men = np.array([j.won for j in lot], float), np.array([j.men for j in lot])
    lots = scores.Cases([j.fight.start for j in lot])
    base = scores.held_out([], y, lots.folds())
    print(f"BATTLE, and both together: {len(lot)} fights from {len(lots.names)} starts, {y.mean():.0%} won")
    said = {"taught, today": [j.taught for j in lot], "both": [j.both.win for j in lot], "battle, truth known": [j.battle for j in lot],
            "battle, one guess": [j.glimpse for j in lot]}
    like = {}
    for name, p in said.items():
        p = np.clip(p, 0.01, 0.99)
        like[name] = np.where(y > 0, np.log(p), np.log(1 - p))
        print(f"  {name:20} skill {1 - ((p - y) ** 2).sum() / ((base - y) ** 2).sum():.3f}   log-likelihood {like[name].mean():.4f}")
        by_band, by_men = ((p >= a) & (p < b) for a, b in zip(BANDS, BANDS[1:])), ((men >= a) & (men <= b) for a, b in PARTIES)
        print("      said/won by band  " + "  ".join(f"{p[i].mean():.2f}/{y[i].mean():.2f}" for i in by_band if i.any()))
        print("      by our soldiers   " + "  ".join(f"{men[i].min()}+: {p[i].mean():.2f}/{y[i].mean():.2f}" for i in by_men if i.any()))
    gain, starts = like["both"] - like["taught, today"], np.array([j.fight.start for j in lot])
    drawn = np.random.default_rng(1).choice(lots.names, (500, len(lots.names)))
    whole = {s: (gain[starts == s].sum(), (starts == s).sum()) for s in lots.names}
    means = [sum(whole[s][0] for s in d) / sum(whole[s][1] for s in d) for d in drawn]
    print(f"  both against taught, log-likelihood of a fight: {gain.mean():+.4f} ± {np.std(means):.4f} (one standard error, starts drawn again)")
    real = np.mean([(j.battle - j.both.win) ** 2 for j in lot])
    print(f"  knowing the truth moves the chance by {real:.4f} squared; scouting was said to leave a doubt of that size:")
    for name, part in (("who is there", [j.both.scouting for j in lot]), ("the dice", [j.both.battle for j in lot])):
        print(f"  doubt from {name}: {np.mean(part):.4f}")


def write(cases: list, x: school.Sums, told: list[odds.Told], rivals: list, others: school.Sums | None) -> None:
    lessons = odds.learn(cases, x.truth)
    if rivals:
        true = [c._replace(guess=c.truth) for c in rivals]
        lessons.about["curve"]["nations"] = school.against_nations(taught(lessons), true, school.Sums(others.truth, others.truth))
    lessons.about["made from"] = f"the true garrisons of {len(cases)} attacks on independents and {len(rivals)} on nations, by scripts/odds_learn.py"
    lessons.write(ROOT / "pforge/players/known.json")
    rows = odds.garrisons_met(t.fight for t in told)
    about = f"garrisons in {len(told)} recorded attacks, by the two names a scout gives, by scripts/odds_learn.py"
    lines = ",\n".join(json.dumps(r, ensure_ascii=False) for r in rows)
    scouting.TABLE.write_text(f'{{"about": {json.dumps(about)},\n"named": [\n{lines}\n]}}\n', "utf-8", newline="\n")
    print(lessons.about, len(lessons.table), "types;", len(rows), "pairs of names")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folders", nargs="+", type=Path)
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--fights", type=int, default=4000, help="so many are judged, evenly drawn")
    ap.add_argument("--workers", type=int, default=3)
    args = ap.parse_args()
    games = [{**g, "fights": [f for f in g["fights"] if f.get("ours") and f.get("theirs")]} for d in args.folders for g in scores.read(d).games]
    cases, rivals, told = school.cases(games), school.cases(games, nations=True), odds.recorded(games)
    print(f"{len(cases)} attacks on independents, for {len(told)} of which we know what the bot had been told; {len(rivals)} on nations")
    scouted(told)
    with Pool(args.workers) as pool:
        x, others = school.sums(cases, pool), school.sums(rivals, pool) if rivals else None
        if args.fights:
            fought(odds.judged(cases, x, told, pool, args.fights))
    if args.write:
        write(cases, x, told, rivals, others)


if __name__ == "__main__":
    main()
