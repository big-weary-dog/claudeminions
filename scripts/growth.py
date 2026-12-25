"""How well does our bot expand? It plays every nation in real games, and is held against what good players reach.

    python scripts/growth.py play --maps out/mapnuke/* --tag before
    python scripts/growth.py play --maps out/mapnuke/* --tag nerve --set nerve=1.0
    python scripts/growth.py show before nerve

Always compare the same maps and seeds: one lucky nation moves an average more than most ideas do.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
from collections import defaultdict
from dataclasses import replace
from multiprocessing import Pool
from pathlib import Path
from statistics import mean, stdev

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")            # numpy sets aside a gigabyte for each process otherwise

from pforge.players import gamedata, steward                                  # noqa: E402
from pforge.players.bots import STEWARD, Bot                                  # noqa: E402
from pforge.players.orders import BUILDING_GOLD, FORT_GOLD                    # noqa: E402
from pforge.players.match import Ground, Match                                # noqa: E402

OUT = Path("out/growth")
# Middle Age nations on land that recruit their armies, a third of them in each game
NATIONS = [[60, 80, 57, 50, 52, 61], [56, 62, 63, 64, 69, 73], [68, 70, 71, 75, 76, 81]]
# lands at the start of month 1, 2, ...: the least that guides ask for (12 in a year), and a strong opening (20 and more)
LEAST = [1, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]
STRONG = [1, 1, 2, 3, 4, 5, 7, 9, 12, 14, 16, 18, 20]


def spent(given: list[dict]) -> dict[str, int]:
    """Where a month's gold went. What was called off again counts as well, so it can be a little too much."""
    out = dict.fromkeys(("soldiers", "captains", "mages", "mercenaries", "buildings"), 0)
    for a in given:
        if a["do"] == "hire":
            out["soldiers"] += sum(gamedata.gold(int(k)) * n for k, n in a.get("troops", {}).items())
            for k, n in a.get("commanders", {}).items():
                out["mages" if gamedata.kind(int(k)).mage else "captains"] += gamedata.gold(int(k), True) * n
        elif a["do"] == "bid":
            out["mercenaries"] += a["gold"]
        elif a["do"].startswith("build"):
            out["buildings"] += FORT_GOLD if a["do"] == "build fort" else BUILDING_GOLD
    return out


def play(job: tuple) -> dict:
    where, seed, months, dials = job
    world = Path(where)
    nations = NATIONS[(sum(world.name.encode()) + seed) % len(NATIONS)][:Ground.read(world).starts]      # each map sees all of them in turn
    temper = replace(STEWARD, **dials)
    rows, fights, stopped, began = [], [], "", time.time()
    with tempfile.TemporaryDirectory(prefix="growth_", ignore_cleanup_errors=True) as folder:
        match = Match.create(Path(folder) / "game", world, nations, seed=seed, own_god=False)
        bots = {n: Bot(temper, seed + n, {}) for n in nations}
        for _ in range(months):
            going = {}
            for n in nations:
                view = match.view(n)
                if not view.mine:
                    continue
                bot, gold = bots[n], view.orders.gold
                bot.turn(view)
                f = view.orders
                sent = defaultdict(set)
                for a in bot.given:
                    if a["do"] == "move" and a["to"] not in view.mine:
                        sent[a["to"]].add(a["who"])
                for land, who in sent.items():
                    team = [c for c in f.commanders if c.number in who]
                    t = next((t for t in steward.targets(view, team, bot.memory.get("guard", {})) if t.land == land), None) if team else None
                    going[n, land] = round(t.odds, 2) if t else 0
                armies = [len(f.army(c)) for c in f.commanders if f.army(c)]
                rows.append({"nation": n, "month": f.turn, "lands": len(view.mine), "army": sum(armies), "parties": sum(a >= 12 for a in armies),
                             "attacks": len(sent), **spent(bot.given), "gold": gold, "left": f.gold, "forts": sum(bool(view.reports[x].fort) for x in view.mine)})
                match.save(view)
            done = match.host(replays=False)
            if done.ended:
                stopped = f"month {done.turn - 1}: {done.ended}"
                break
            for n in nations:
                bots[n].learn(n, done.battles)
            for b in done.battles:
                if (b.attacker, b.province) in going:
                    fights.append({"nation": b.attacker, "foe": b.defender, "odds": going[b.attacker, b.province], "won": b.winner == b.attacker,
                                   "sent": b.full_health["attacker"], "month": done.turn - 1})
        last = {n: len(match.view(n).mine) for n in nations}
    curves = {str(n): [r["lands"] for r in rows if r["nation"] == n] + [last[n]][:last[n]] for n in nations}
    return {"map": world.name, "seed": seed, "curves": curves, "rows": rows, "fights": fights, "stopped": stopped, "seconds": round(time.time() - began)}


def number(text: str):
    return {"True": True, "False": False}[text] if text in ("True", "False") else float(text) if "." in text else int(text)


def run(args) -> None:
    dials = {k: number(v) for k, v in (x.split("=") for x in args.set)}
    jobs = [(str(m), s, args.months, dials) for s in args.seeds for m in args.maps if Path(m).is_dir()]
    games, file = [], OUT / f"{args.tag}.json"
    OUT.mkdir(parents=True, exist_ok=True)
    with Pool(min(args.workers, len(jobs))) as pool:
        for g in pool.imap_unordered(play, jobs):
            games.append(g)
            file.write_text(json.dumps({"dials": dials, "games": games}), "utf-8")
            print(f"{g['map']} seed {g['seed']}, {g['seconds']} s: " + ", ".join(f"{gamedata.nation(int(n)).name} {c[-1]}" for n, c in g["curves"].items()), flush=True)
    show([args.tag])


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
        print(f"  attacks on free people: won {sum(f['won'] for f in fights)} of {len(fights)}")
        for a, b in ((1, 3), (4, 6), (7, 9), (10, 12)):
            some = [x for x in rows if a <= x["month"] <= b]
            if some:
                avg = lambda key: mean(x[key] for x in some)                                                        # noqa: E731
                print(f"  months {a}-{b}: soldiers {avg('army'):.0f}, parties {avg('parties'):.1f}, attacks {avg('attacks'):.1f}, forts {avg('forts'):.1f}, "
                      f"gold unspent {avg('left'):.0f} of {avg('gold'):.0f}")
                if "soldiers" in some[0]:
                    print("      gold for " + ", ".join(f"{key} {avg(key):.0f}" for key in spent([])))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(required=True)
    p = sub.add_parser("play")
    p.add_argument("--maps", nargs="+", required=True)
    p.add_argument("--seeds", nargs="+", type=int, default=[1])
    p.add_argument("--months", type=int, default=12)
    p.add_argument("--tag", required=True, help="the name to keep the result under")
    p.add_argument("--set", nargs="*", default=[], metavar="DIAL=NUMBER", help="change a number of the bot's temperament")
    p.add_argument("--workers", type=int, default=6)
    p.set_defaults(run=run)
    p = sub.add_parser("show")
    p.add_argument("tags", nargs="+")
    p.set_defaults(run=lambda a: show(a.tags))
    args = ap.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
