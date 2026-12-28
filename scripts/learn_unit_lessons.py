"""Makes the table of what recorded fights have taught about types of soldiers, and says what it is worth. Plays nothing.

    python scripts/learn_unit_lessons.py ../*/out                  judges only
    python scripts/learn_unit_lessons.py ../*/out --write          and writes claudeminions/battles/learned/unit_lessons.json

That starts the table anew. Run scripts/learn_staged_fights.py after it, or what staged fights had taught is lost.
Folders as in scripts/score_parts.py. Every fight is judged by a table made without it, once without all games from the same start and once without
all games of the same nation. How the table is learned is in claudeminions/bot_lab/learn_unit_lessons.py.
"""
from __future__ import annotations

import argparse
import os
import sys
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")            # numpy sets aside a gigabyte for each process otherwise

import numpy as np  # noqa: E402

from claudeminions.battles.battle_forecast import taught  # noqa: E402
from claudeminions.battles.unit_lessons import TABLE  # noqa: E402
from claudeminions.bot_lab import learn_staged_fights, learn_unit_lessons  # noqa: E402
from claudeminions.bot_lab.part_scores import table  # noqa: E402

BANDS = (0, 0.1, 0.3, 0.4, 0.6, 0.72, 0.9, 1)


def judge(name: str, p: np.ndarray, y: np.ndarray, odds: np.ndarray) -> None:
    skill = 1 - ((p - y) ** 2).mean() / y.var()
    sure, toss = np.maximum(p, 1 - p) >= table.SURE, (p >= 0.3) & (p <= 0.7)
    wrong, own = ((p > 0.5) != y), np.minimum(p, 1 - p)
    print(f"  {name:7} skill {skill:.3f}   one-sided calls {sure.mean():.0%}, wrong {wrong[sure].mean():.1%} (own words {own[sure].mean():.1%})"
          f"   toss-ups {toss.mean():.0%}, winner right {1 - wrong[toss].mean():.0%}   odds below 1: said {p[odds < 1].mean():.0%}, won {y[odds < 1].mean():.0%}")
    lots = [(p >= a) & (p < b + (b == 1)) for a, b in zip(BANDS, BANDS[1:])]
    print("          said/won " + "  ".join(f"{p[i].mean():.0%}/{y[i].mean():.0%} ({i.sum()})" for i in lots if i.any()))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folders", nargs="+", type=Path)
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--workers", type=int, default=3)
    args = ap.parse_args()
    games = [g for f in args.folders for g in table.read(f).games]
    lot, rivals = learn_unit_lessons.cases(games), learn_unit_lessons.cases(games, nations=True)
    y = np.array([c.won for c in lot], float)
    with Pool(args.workers) as pool:
        x, others = learn_unit_lessons.sums(lot, pool), learn_unit_lessons.sums(rivals, pool) if rivals else None
        print(f"{len(lot)} attacks on independents, {y.mean():.0%} won, and {len(rivals)} on nations")
        for name, groups in (("start", [c.start for c in lot]), ("nation", [c.nation for c in lot])):
            print(f"without the same {name}, as scouted")
            for who, (odds, p) in learn_unit_lessons.held_out(lot, x, table.Cases(groups).folds(), pool).items():
                judge(who, p, y, odds)
    plain = learn_unit_lessons.plain(lot, x)
    lessons = learn_unit_lessons.learn(lot, x)
    if rivals:
        lessons.about["curve"]["nations"] = learn_unit_lessons.against_nations(taught(lessons), rivals, others)
        print("the rules alone, against nations:", learn_unit_lessons.against_nations(plain, rivals, others))
    print("the rules alone:", plain.blend, plain.curve)
    print("with lessons:   ", lessons.about, len(lessons.table), "types")
    if args.write:
        lessons.about["made from"] = f"{len(lot)} attacks on independents and {len(rivals)} on nations, by scripts/learn_unit_lessons.py"
        warning = learn_staged_fights.left_out(TABLE)
        lessons.write()
        print(warning)


if __name__ == "__main__":
    main()
