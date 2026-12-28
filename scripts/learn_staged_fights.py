"""Learns the forecast anew from staged fights, and says what that is worth on fights left out. Plays nothing.

    python scripts/learn_staged_fights.py fights.json                  judges only
    python scripts/learn_staged_fights.py fights.json --write          and writes both tables in claudeminions/battles/learned

How it learns is in claudeminions/bot_lab/learn_staged_fights.py.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

from claudeminions.battles import battle_forecast, unit_lessons  # noqa: E402
from claudeminions.bot_lab import learn_staged_fights  # noqa: E402

LEARNED = ROOT / "claudeminions" / "battles" / "learned"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("fights", type=Path)
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    for name, old, told, path in (("KNOWN", battle_forecast.KNOWN, False, LEARNED / "unit_lessons_for_odds.json"),
                                  ("TAUGHT", battle_forecast.TAUGHT, True, unit_lessons.TABLE)):
        lot = learn_staged_fights.read(args.fights, told)
        won, lost = np.array([f.won for f in lot], float), np.array([f.lost for f in lot])
        print(f"{name}: {len(lot)} fights, {won.mean():.1%} won, {lost.mean():.1%} of the soldiers' gold lost")
        for who, said in (("before", [old(f.ours, f.theirs)[:2] for f in lot]), ("now, fights left out", learn_staged_fights.held_out(lot, old))):
            p, cost = np.array(said).T
            q = p.clip(1e-3, 1 - 1e-3)
            print(f"  {who:20}  log loss {-(won * np.log(q) + (1 - won) * np.log(1 - q)).mean():.4f}  says {p.mean():.1%} won, {cost.mean():.1%} lost  "
                  f"miss in gold lost {((cost - lost) ** 2).mean() ** 0.5:.3f}")
        new = learn_staged_fights.learn(lot, old)
        new.about["made from"] = f"{old.lessons.about['made from']}; then {len(lot)} staged fights, by scripts/learn_staged_fights.py"
        print("  ", new.about["blend"], new.about["curve"])
        if args.write:
            new.write(path)


if __name__ == "__main__":
    main()
