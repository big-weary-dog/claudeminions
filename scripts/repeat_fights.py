"""How much of a fight is luck? Fights the same few staged fights many times each in the real game.

    python scripts/repeat_fights.py fights.json                     # each of them 50 times; again: goes on where it stopped

The list is a file with [{"army": ..., "foe": ...}, ...], written as in the book of check_forecast.py. Every single result is one line in --out:
which fight of the list, won or not, the share of gold in soldiers that each side lost, the land and the game's own seed for the battle.
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from claudeminions.battles import staged_battles  # noqa: E402
from claudeminions.bot_lab import army_drills  # noqa: E402
from claudeminions.dominions import game_tables  # noqa: E402

SEED = re.compile(r"createvcr .*seed(-?\d+)")


def lost(men: Counter, fell: Counter, side: str) -> float:
    """The share of the gold in these soldiers that died."""
    dead = sum(min(n, fell[game_tables.kind(k).name, side]) * game_tables.gold(k) for k, n in men.items())
    return round(dead / max(1, sum(n * game_tables.gold(k) for k, n in men.items())), 3)


def fight(chosen: list[dict], times: int, stage: staged_battles.Stage, book: Path, dice: random.Random) -> int:
    """Adds what is missing to the book. The order is shuffled, so that the same fight goes to other lands. Gives how many were never staged."""
    rows = [json.loads(line) for line in book.read_text("utf-8").splitlines()] if book.exists() else []
    staged_battles.same_stage(rows)
    done = Counter(d["fight"] for d in rows)
    lot = [i for i in range(len(chosen)) for _ in range(times - done[i])]
    dice.shuffle(lot)
    armies = [(army_drills.Army.read("", d["army"]), army_drills.Garrison.read(d["foe"])) for d in chosen]
    failed = 0
    with book.open("a", encoding="utf-8") as out:
        for month in stage.months([armies[i][0].against(armies[i][1]) for i in lot]):
            for j, r in month:
                if r is None:
                    failed += 1
                    continue
                (army, foe), b, ours = armies[lot[j]], r.battle, Counter()
                for s in army.squads:
                    ours[s.kind] += s.count
                fell, seed = b.fallen(), next((int(m[1]) for line in b.lines if (m := SEED.search(line))), None)
                out.write(json.dumps({"fight": lot[j], "won": b.winner == staged_battles.LEFT, **staged_battles.mark(), "lost": lost(ours, fell, "attacker"),
                                      "their_lost": lost(Counter(dict(foe.troops)), fell, "defender"), "place": b.province, "seed": seed}) + "\n")
            out.flush()
    return failed


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("list", type=Path)
    p.add_argument("--out", type=Path, default=Path("out/repeated_fights/results.jsonl"))
    p.add_argument("--times", type=int, default=50)
    p.add_argument("--seed", type=int, default=1, help="of the order in which they are fought")
    p.add_argument("--world", type=Path, default=Path("out/Forge_Test"))
    p.add_argument("--workers", type=int, default=2, help="games side by side")
    args = p.parse_args()
    staged_battles.AT_ONCE = args.workers
    args.out.parent.mkdir(parents=True, exist_ok=True)
    stage = staged_battles.Stage(args.world, exact=True)
    failed = fight(json.loads(args.list.read_text("utf-8")), args.times, stage, args.out, random.Random(args.seed))
    rows = [json.loads(line) for line in args.out.read_text("utf-8").splitlines()]
    print(f"{len(rows)} results, {len(stage.refused)} tries refused, {failed} fights never staged.")
    for why, n in Counter(f"{r.spoiled}, land {r.battle.province}" for r in stage.refused).most_common():
        print(f"  {why}: {n}")
    if not rows:
        return
    each = defaultdict(list)
    for d in rows:
        each[d["fight"]].append(d)
    print(f"Seeds: {len({d['seed'] for d in rows})} different ones. Of one fight at least {min(len({d['seed'] for d in x}) for x in each.values())} seeds, "
          f"{min(len({d['place'] for d in x}) for x in each.values())} lands and "
          f"{min(len({(d['lost'], d['their_lost']) for d in x}) for x in each.values())} different outcomes.")


if __name__ == "__main__":
    main()
