"""Search for better numbers for our bot, for hours and without anybody watching. No tokens, only processor time.

    python scripts/tune.py run --name first --hours 8       search, then check the winner in fresh games, then write the report
    python scripts/tune.py report --name first              the report so far, also while it runs
    python scripts/tune.py stop --name first                finish the games that are running and write the report
    python scripts/tune.py run --name first --hours 4       go on where it stopped

Everything is kept in out/tune/<name>: games.jsonl (one line for each game), report.md and best.json. The nations of a game
each play their own settings, so one game tries several. What can be tuned, and how far, is listed in pforge/players/dials.py.
"""
from __future__ import annotations

import argparse
import ctypes
import json
import os
import random
import shutil
import sys
import tempfile
import time
import traceback
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from concurrent.futures.process import BrokenProcessPool
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")            # numpy sets aside a gigabyte for each process otherwise

from pforge.lab import trial, tuning                                          # noqa: E402
from pforge.players import gamedata                                           # noqa: E402
from pforge.players.brain.temper import STEWARD                                # noqa: E402

OUT = ROOT / "out" / "tune"
CHECKING = 0.3                  # share of the time for checking the winner in fresh games
FRESH = 100_000                 # seeds from here on are kept for the check
NEEDS = 3.5                     # free gigabytes before another game may start: about 1.4 each, and the rest for whoever uses the computer
STAGGER = 15                    # seconds between two starts, so that each one sees the memory that the last one took
FIRST = 60                      # trials before the search trusts what it has learnt
NAP = 60                        # seconds without a sign of life that mean the computer was asleep
PATIENCE = 6                    # games in a row that may fail


def free() -> float:
    """Gigabytes that a new program could still get, the smaller of real and promised memory."""
    if sys.platform != "win32":
        return 99.0
    class Status(ctypes.Structure):
        _fields_ = [("size", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(n, ctypes.c_ulonglong) for n in ("all", "real", "limit", "promised", "a", "b", "c")]
    s = Status(size=ctypes.sizeof(Status))
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s))
    return min(s.real, s.promised) / 2 ** 30


def one(job: dict) -> dict:
    try:
        game = trial.play(Path(job["world"]), job["seed"], job["months"], {int(n): s for n, s in job["settings"].items()}, Path(job["work"]))
    except Exception:                                           # noqa: BLE001  one bad game must not end the night
        game = {"map": Path(job["world"]).name, "seed": job["seed"], "failed": traceback.format_exc()[-1500:]}
    return game | {"part": job["part"], "months": job["months"]}


class Search:
    def __init__(self, name: str):
        self.home = OUT / name
        self.home.mkdir(parents=True, exist_ok=True)
        self.file, self.halt = self.home / "games.jsonl", self.home / "stop"
        lines = self.file.read_text("utf-8").splitlines() if self.file.exists() else []
        self.awake = 0.0                                        # seconds spent, without those when the computer slept
        self.games = [json.loads(line) for line in lines if line.endswith("}")]       # the last line may be cut off

    def good(self, *parts: str) -> list[dict]:
        return [g for g in self.games if g["part"] in parts and not g.get("failed") and not g["stopped"]]

    def found(self, *parts: str) -> list[tuning.Trial]:
        return [t for g in self.good(*parts) for t in tuning.trials(g)]

    def add(self, game: dict) -> None:
        self.games.append(game)
        with self.file.open("a", encoding="utf-8") as f:
            f.write(json.dumps(game, ensure_ascii=False) + "\n")
        told = "failed" if game.get("failed") else game["stopped"] or f"{game['seconds']} s, lands " + " ".join(str(c[-1]) for c in game["curves"].values())
        print(f"{time.strftime('%H:%M')} {game['part']} {game['map']} seed {game['seed']}: {told}", flush=True)

    def play(self, jobs, workers: int, until: float) -> None:
        """Play what *jobs* hands out until it has no more or we were awake for *until* seconds. Games that have begun are finished."""
        work = Path(tempfile.gettempdir()) / f"tune_{self.home.name}"          # out/ can lie too deep for the long names in a game folder
        shutil.rmtree(work, ignore_errors=True)                 # left over from a run that was cut off
        work.mkdir()
        running, bad, last, more, seen = set(), 0, 0.0, True, time.time()
        pool = ProcessPoolExecutor(workers, max_tasks_per_child=8)
        try:
            while more or running:
                gap, seen = time.time() - seen, time.time()
                self.awake += gap if gap < NAP else 0
                more = more and self.awake < until and not self.halt.exists() and bad < PATIENCE
                if more and len(running) < workers and time.time() - last >= STAGGER and (free() >= NEEDS or not running and free() >= NEEDS / 2):
                    job = next(jobs, None)
                    if job is None:
                        more = False
                        continue
                    running.add(pool.submit(one, job | {"work": str(work)}))
                    last = time.time()
                done, running = wait(running, timeout=2, return_when=FIRST_COMPLETED) if running else (time.sleep(2), running)
                for d in done or ():
                    game = d.result()
                    self.add(game)
                    bad = bad + 1 if game.get("failed") or game["stopped"] else 0
        finally:
            pool.shutdown(wait=True, cancel_futures=True)
            shutil.rmtree(work, ignore_errors=True)
        if bad >= PATIENCE:
            print(f"{bad} games in a row went wrong, so I stop here. The last one: {self.games[-1].get('failed') or self.games[-1]['stopped']}")
            self.halt.touch()

    def searching(self, worlds: list[Path], months: int):
        model, known = None, 0
        for number in range(sum(g["part"] == "search" for g in self.games), FRESH):
            found = self.found("search")
            if len(found) >= FIRST and len(found) != known:
                model, known = tuning.Model(found, STEWARD), len(found)
            world, seed = worlds[number % len(worlds)], 1 + number // len(worlds)
            yield {"part": "search", "world": str(world), "seed": seed, "months": months,
                   "settings": tuning.plan(trial.nations(world, seed), model, random.Random(f"{self.home.name} {number}"))}

    def checking(self, worlds: list[Path], months: int, best: dict):
        """Every nation plays the winner, and then the same game again as we play now."""
        done = {(g["part"], g["map"], g["seed"]) for g in self.good("old", "new") if g["part"] == "old" or all(s == best for s in g["settings"].values())}
        for number in range(10_000):
            world, seed = worlds[number % len(worlds)], FRESH + 1 + number // len(worlds)
            for part, settings in (("new", best), ("old", {})):
                if (part, world.name, seed) not in done:
                    yield {"part": part, "world": str(world), "seed": seed, "months": months,
                           "settings": dict.fromkeys(trial.nations(world, seed), settings)}

    def report(self) -> str:
        found, out = self.found("search"), [f"# Search \"{self.home.name}\"", ""]
        if len(found) < FIRST:
            return "\n".join(out + [f"Only {len(found)} trials so far: too few to say anything.", *self.trouble()]) + "\n"
        kept = self.home / "best.json"
        best = json.loads(kept.read_text("utf-8")) if kept.exists() else tuning.Model(found, STEWARD).best()
        g, e = tuning.Model(found, STEWARD).gain(best)
        out += ["## The winner", "", ", ".join(f"{k} {tuning.show(v)}" for k, v in best.items()) or "Nothing beats what we have.", "",
                f"The search expects {g:+.1f} ± {2 * e:.1f} in score. That is flattering: it picked the best of many, and neighbours played worse settings."]
        new = [t for t in self.found("new") if t.settings == best]
        for name, key in (("lands", "lands"), ("forts", "forts"), ("mages", "scholars"), ("score", "score")):
            gain, err, count = tuning.compare(self.found("old"), new, key)
            if count > 1:
                out.append(f"- Checked in {count} fresh games: {name} {gain:+.2f} ± {err:.2f}")
        if not new:
            out.append("- Not checked in fresh games yet.")
        out += ["", "## Knobs", "", *tuning.knobs_page(found, STEWARD), "", "## Weak spots", "",
                *tuning.weak_page(self.good("new", "old") if len(self.good("new")) >= 6 else self.good("search"), lambda n: gamedata.nation(n).name)]
        return "\n".join(out + self.trouble()) + "\n"

    def trouble(self) -> list[str]:
        bad = [g.get("failed") or g["stopped"] for g in self.games if g.get("failed") or g["stopped"]]
        return ["", f"{len(bad)} of {len(self.games)} games went wrong. The last: {bad[-1].strip().splitlines()[-1][:300]}"] if bad else []

    def write(self) -> None:
        (self.home / "report.md").write_text(self.report(), "utf-8")


def run(args) -> None:
    search, worlds = Search(args.name), [Path(m) for m in args.maps if Path(m).is_dir()]
    if not worlds:
        sys.exit("No maps found. --maps takes folders of maps, such as out/mapnuke/nuke_a")
    lock = open(search.home / "lock", "w")                      # released by itself, however this ends
    if sys.platform == "win32":
        import msvcrt
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            sys.exit(f"\"{args.name}\" is running already.")
    search.halt.unlink(missing_ok=True)
    began, end, turn = time.time(), args.hours * 3600, args.hours * 3600 * (1 - CHECKING)
    print(f"Searching until {time.strftime('%H:%M', time.localtime(began + turn))}, checking until {time.strftime('%H:%M', time.localtime(began + end))}. {len(search.games)} games so far. Later if the computer sleeps.", flush=True)
    try:
        search.play(search.searching(worlds, args.months), args.workers, turn)
        if len(search.found("search")) >= FIRST:
            best = tuning.Model(search.found("search"), STEWARD).best()
            (search.home / "best.json").write_text(json.dumps(best, indent=1), "utf-8")
            jobs = search.checking(worlds, args.months, best) if best else search.searching(worlds, args.months)      # nothing to check: go on looking
            if not search.halt.exists():
                search.play(jobs, args.workers, end)
    except BrokenProcessPool:
        print("A worker was ended from outside. Everything until then is kept: run it again to go on.")
    search.write()
    print(f"Done: {search.home / 'report.md'}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(required=True)
    p = sub.add_parser("run")
    p.add_argument("--name", default="first")
    p.add_argument("--hours", type=float, default=8)
    p.add_argument("--workers", type=int, default=5, help="games at once, fewer while memory is short")
    p.add_argument("--months", type=int, default=12)
    p.add_argument("--maps", nargs="+", default=[str(p) for p in sorted((ROOT / "out" / "mapnuke").glob("nuke_*"))])
    p.set_defaults(do=run)
    p = sub.add_parser("report")
    p.add_argument("--name", default="first")
    p.set_defaults(do=lambda a: print(Search(a.name).report()))
    p = sub.add_parser("stop")
    p.add_argument("--name", default="first")
    p.set_defaults(do=lambda a: (Search(a.name).halt.touch(), print("It stops once the games that are running have ended.")))
    args = ap.parse_args()
    args.do(args)


if __name__ == "__main__":
    main()
