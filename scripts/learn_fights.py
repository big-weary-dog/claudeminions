"""Teaches battles/learned_fight.py from books of staged fights, and says how far off it is. Plays nothing.

    python scripts/learn_fights.py out/a.jsonl out/b.jsonl              judges only: five folds, a match-up is never split
    python scripts/learn_fights.py out/a.jsonl out/b.jsonl --write      and writes claudeminions/battles/learned/fights.npz
    python scripts/learn_fights.py out/a.jsonl out/b.jsonl --final      judges the written file on every fifth match-up, which nothing else ever reads

Books come from `random_battles.spar` with the fights of bot_lab/fight_collection.py. A book called gods*.jsonl holds gods who went alone or stayed
behind their men, a line for each fight: {"kind", "items", "spells", "blessings", "paths", "health", "men": {type: how many}, "captains": {type: how
many}, "troops": {type: how many}, "chiefs": {type: how many}, "there": whether he was, or only the men, "won"}. Needs torch, which the bot does not: `pip install torch`.
"""
from __future__ import annotations

import argparse
import json
import math
import multiprocessing
import os
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("OMP_NUM_THREADS", "1")

import numpy as np  # noqa: E402

from claudeminions.battles import fight_traits, quick_battle  # noqa: E402
from claudeminions.battles.battle_forecast import KNOWN  # noqa: E402
from claudeminions.battles.learned_fight import FAR, FILE, LEARNED, LearnedFight  # noqa: E402
from claudeminions.bot_lab.random_battles import CAPTAIN, Bout, read  # noqa: E402
from claudeminions.dominions.as_he_stands import as_he_stands  # noqa: E402

FOLDS, NETS, ROUNDS, BATCH = 5, 5, 60, 128
WIDE, NARROW = 64, 32
DOUBT = 2                       # a match-up fought n times counts for n / (n + DOUBT)
COST = 5                        # a wrong guess at the dead counts so much next to a wrong guess at the winner
GOD_ALONE, GOD_BEHIND = "any god alone", "any god behind men"
SHOWN = ("plain garrisons", "garrisons with casters", "any orders", "one type", "god with men", "god alone", "shared ability", "one nation",
         "built by the bot", "rare mages")


def held_back(number: int) -> bool:
    """The last of every five of a group."""
    return number // 5 % 5 == 4


def forces(b: Bout) -> tuple[list[quick_battle.Group], list[quick_battle.Group]]:
    """A fight as the bot would ask about it. A commander who fights in front is one of the soldiers."""
    captains = b.captains or (CAPTAIN,) * b.leaders
    back = captains[:len(captains) - b.front]
    ours = [quick_battle.Group(s.kind, s.count, s.x, s.order, s.target) for s in b.ours]
    ours += [quick_battle.troops(k, n, 5) for k, n in Counter(captains[len(back):]).items()] + [quick_battle.chief(k, n) for k, n in Counter(back).items()]
    return ours, b.sides()[1]


def _gods(book: Path, last: bool) -> list[tuple]:
    """The same for gods, alone or behind their men. All fights of one form are held back or none."""
    rows, forms = [], {}
    for line in book.read_text("utf-8").splitlines():
        r = json.loads(line)
        if held_back(forms.setdefault(r["kind"], len(forms)) * 5) != last:
            continue
        men, god = {int(k): n for k, n in r["men"].items()}, {}
        if r["there"]:
            god = {as_he_stands(r["kind"], r["items"], r["spells"], r["blessings"], r["paths"], health=r["health"]): 1}
        ours = quick_battle.drawn(men, {**{int(k): n for k, n in r["captains"].items()}, **god}) if men else quick_battle.drawn(god, {})
        theirs = [quick_battle.wild(int(k), n) for k, n in r["troops"].items()] + [quick_battle.chief(int(k), n) for k, n in r["chiefs"].items()]
        group = GOD_BEHIND if men and god else "men without their god" if men else GOD_ALONE
        rows.append((fight_traits.numbers(ours, theirs, quick_battle.GROUND), float(r["won"]), 1, group, KNOWN(ours, theirs, quick_battle.GROUND).win, math.nan))
    return rows


def _fights(book: Path, last: bool) -> list[tuple]:
    """The numbers of each match-up, the share won, how often it was fought, its group, what the taught rules say, and the share of gold that died in wins."""
    if book.name.startswith("gods"):
        return _gods(book, last)
    rows, met = [], {}
    for s in read(book):
        if held_back(s.number) == last:
            met.setdefault(s.number, []).append(s)
    for lot in met.values():
        ours, theirs = forces(lot[0].bout)
        ground = quick_battle.Ground(dominion=int(lot[0].dominion))
        x = fight_traits.numbers(ours, theirs, ground)
        if x:
            won = [s for s in lot if s.won]
            rows.append((x, len(won) / len(lot), len(lot), lot[0].bout.group.split(":")[0], KNOWN(ours, theirs, ground).win,
                         sum(1 - s.kept for s in won) / len(won) if won and lot[0].bout.ours else math.nan))
    return rows


def fights(books: list[Path], last: bool, workers: int) -> tuple[np.ndarray, ...]:
    with multiprocessing.get_context("spawn").Pool(workers) as pool:
        rows = [row for lot in pool.starmap(_fights, [(b, last) for b in books], chunksize=1) for row in lot]
    x, won, times, group, rules, dead = zip(*rows)
    return np.array(x, np.float32), np.array(won, np.float32), np.array(times), np.array(group), np.array(rules), np.array(dead)


def teach(x: np.ndarray, won: np.ndarray, times: np.ndarray, dead: np.ndarray, seed: int) -> list[tuple[np.ndarray, np.ndarray]]:
    """One net: its layers, as weights and what is added."""
    import torch
    from torch import nn

    torch.set_num_threads(1)
    torch.manual_seed(seed)
    x, won, sure = torch.tensor(x), torch.tensor(won), torch.tensor(times / (times + DOUBT)).float()
    dead, wins = torch.tensor(np.nan_to_num(dead)).float(), torch.tensor(np.isfinite(dead)).float()
    net = nn.Sequential(nn.Linear(x.shape[1], WIDE), nn.SiLU(), nn.Dropout(0.2), nn.Linear(WIDE, NARROW), nn.SiLU(), nn.Dropout(0.1), nn.Linear(NARROW, 2))
    steps = ROUNDS * math.ceil(len(x) / BATCH)
    best = torch.optim.AdamW(net.parameters(), 3e-3, weight_decay=0.1)
    pace = torch.optim.lr_scheduler.OneCycleLR(best, 4e-3, steps)
    for _ in range(ROUNDS):
        for lot in torch.randperm(len(x)).split(BATCH):
            best.zero_grad()
            said = net(x[lot])
            off = nn.functional.binary_cross_entropy_with_logits(said[:, 0], won[lot], reduction="none")
            cost = wins[lot] * (torch.sigmoid(said[:, 1]) - dead[lot]) ** 2
            ((off + COST * cost) * sure[lot]).mean().backward()
            best.step()
            pace.step()
    return [(m.weight.detach().numpy().T, m.bias.detach().numpy()) for m in net if isinstance(m, nn.Linear)]


def _job(job: tuple) -> list:
    return teach(*job)


def learn(sets: list[tuple[np.ndarray, ...]], nets: int, workers: int) -> list[dict]:
    """For each set of fights what the file holds."""
    out, jobs = [], []
    for x, won, times, dead in sets:
        middle, spread = x.mean(0), x.std(0) + 0.05
        out.append({"names": np.array(fight_traits.NAMES), "middle": middle.astype(np.float32), "spread": spread.astype(np.float32)})
        jobs += [(np.clip((x - middle) / spread, -FAR, FAR), won, times, dead, seed) for seed in range(nets)]
    with multiprocessing.get_context("spawn").Pool(workers) as pool:
        done = pool.map(_job, jobs, chunksize=1)
    for i, d in enumerate(out):
        mine = done[i * nets:(i + 1) * nets]
        d["layers"] = np.array(len(mine[0]))
        for j in range(len(mine[0])):
            d[f"weights{j}"], d[f"bias{j}"] = np.stack([n[j][0] for n in mine]).astype(np.float16), np.stack([n[j][1] for n in mine]).astype(np.float16)
    return out


def judge(name: str, said: np.ndarray, won: np.ndarray, times: np.ndarray, group: np.ndarray) -> None:
    """The typical miss leaves out what the dice of so few fights do, and so counts only match-ups fought more than once."""
    def miss(which: np.ndarray) -> str:
        some = which & (times > 1)
        if some.sum() < 10:
            return "   -"
        dice = (won * (1 - won) / np.maximum(1, times - 1))[some].mean()
        return f"{100 * math.sqrt(max(0, ((said - won) ** 2)[some].mean() - dice)):4.1f}"
    p = np.clip(said, 0.01, 0.99)
    loss = -(times * (won * np.log(p) + (1 - won) * np.log(1 - p))).sum() / times.sum()
    print(f"{name:16} log loss {loss:.3f}   typical miss {miss(times > 0)}   " + "   ".join(f"{g} {miss(group == g)}" for g in SHOWN))
    tenth = np.minimum(9, (said * 10).astype(int))
    print("    said -> won  " + "  ".join(f"{10 * t}+: {100 * np.average(won[tenth == t], weights=times[tenth == t]):.0f} ({(tenth == t).sum()})"
                                             for t in range(10) if (tenth == t).any()))


def judged(name: str, said: np.ndarray, won: np.ndarray, times: np.ndarray, group: np.ndarray) -> None:
    """All together, and gods by themselves."""
    judge(name, said, won, times, group)
    for g in (GOD_ALONE, GOD_BEHIND):
        if (gods := group == g).any():
            judge(f"  {g}", said[gods], won[gods], times[gods], group[gods])


def main() -> None:
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("books", type=Path, nargs="+")
    ask.add_argument("--write", action="store_true")
    ask.add_argument("--final", action="store_true")
    ask.add_argument("--workers", type=int, default=6)
    a = ask.parse_args()
    x, won, times, group, rules, dead = fights(a.books, a.final, a.workers)
    print(f"{len(won)} match-ups, {times.sum()} fights")
    judged("rules, taught", rules, won, times, group)
    if a.final:
        judged("learned", LEARNED.read(x)[:, 0], won, times, group)
        return
    fold, said = np.random.default_rng(1).permutation(len(won)) % FOLDS, np.zeros((len(won), 2))
    for f, d in enumerate(learn([(x[fold != f], won[fold != f], times[fold != f], dead[fold != f]) for f in range(FOLDS)], NETS, a.workers)):
        trial = Path(a.books[0]).with_name(f"fold{f}.npz")
        np.savez(trial, **d)
        said[fold == f] = LearnedFight(trial).read(x[fold == f])
        trial.unlink()
    judged("learned, folds", said[:, 0], won, times, group)
    some = np.isfinite(dead)
    tenth = np.minimum(9, (said[:, 1] * 10).astype(int))
    print("    gold that dies in a won fight, said -> real  " + "  ".join(f"{10 * t}+: {100 * dead[some & (tenth == t)].mean():.0f} ({(some & (tenth == t)).sum()})"
                                                                         for t in range(10) if (some & (tenth == t)).any()))
    if a.write:
        np.savez_compressed(FILE, **learn([(x, won, times, dead)], 2 * NETS, a.workers)[0])
        print(f"wrote {FILE.relative_to(ROOT)}, {FILE.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
