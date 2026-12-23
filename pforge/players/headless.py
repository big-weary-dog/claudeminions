"""Play whole games with no window: a scripted player against the game's own computer players.

Each turn is one call to the game's text mode. The player reads its turn file, writes its order
file, the game checks and hosts it. Everything happens in a throwaway profile.
"""
from __future__ import annotations

import re
import shutil
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from ..arena.play import AI_LEVELS, _seat, last_words, plane_files, read_links
from ..core import economy
from ..dominions import game
from ..dominions.constants import CAVE_WALL, SEA
from .battle import read_battles, report
from .captain import Captain, View
from .orders import OrderError

SAVE = "pforgeplayer"
CHEAT = re.compile(r"^(.+ had an unexplainable increase of wealth.*)$", re.M)


@dataclass
class Diary:
    nation: str
    turns: list[dict] = field(default_factory=list)
    ended: str = ""


def play(map_dir: str | Path, turns: int = 15, *, level: str = "normal", player=None, keep: str | Path | None = None,
         say: Callable[[str], None] = lambda text: None, timeout: float = 120) -> Diary:
    """Host *turns* turns with *player* giving the orders. *keep* saves every turn's files and log."""
    seat = _seat()
    if seat is None:
        raise RuntimeError("Make and save one Middle Age Ulm pretender in the game's own menu first.")
    file, era, seat_file, me = seat
    source, player = Path(map_dir), player or Captain()
    texts = [f.read_text("latin-1") for f in plane_files(source)]
    total, names, links = read_links(texts)
    blocked, borders, base = set(), {}, 0
    for text in texts:
        lands = [(int(a), int(b)) for a, b in re.findall(r"^#terrain (\d+) (\d+)", text, re.M)]
        blocked |= {base + n for n, mask in lands if mask & (SEA | CAVE_WALL)}
        borders |= {frozenset((base + int(a), base + int(b))): int(kind)
                    for a, b, kind in re.findall(r"^#neighbourspec (\d+) (\d+) (\d+)", text, re.M)}
        base += max(n for n, _ in lands)
    starts = len(re.findall(r"^#start ", texts[0], re.M))
    table = economy.nations()
    nations = {n: row["name"] for n, row in table.items()}
    diary = Diary(nations[me])
    with tempfile.TemporaryDirectory(prefix="pforge-player-", ignore_cleanup_errors=True) as tmp:
        profile = Path(tmp)
        game.make_profile(profile)
        shutil.copytree(source, profile / "maps" / source.name)
        save = profile / "savedgames" / SAVE
        save.mkdir()
        shutil.copy2(file, save / seat_file)
        foes = game.rivals(era, seat_file, starts - 1, game.list_nations())
        new = game.run_game(["-d", "-d", "--nomods", "--era", str(era), "--mapfile", f"{source.name}.map",
                             *[a for n in foes for a in (f"--{AI_LEVELS[level]}", str(n))],
                             "--conqall", "--nonewai", "--newgame", SAVE], profile, timeout)
        stage, reason = game.diagnose(new.text, (save / "ftherlnd").exists())
        if stage != "created":
            raise RuntimeError(f"The game could not start on this map: {reason}")
        turn_file = save / Path(seat_file).with_suffix(".trn")

        def store(number: int, log: str) -> None:
            if keep:
                folder = Path(keep) / f"turn{number:03}"
                folder.mkdir(parents=True, exist_ok=True)
                (folder / "log.txt").write_text(log, "utf-8")
                for f in save.iterdir():
                    if not f.name.startswith("__"):
                        shutil.copy2(f, folder / f.name)

        kinds: dict[int, str] = {}
        store(1, new.log)
        for _ in range(turns):
            before = turn_file.read_bytes()
            began = time.time()
            try:
                view = View(turn_file, links, blocked, names, borders)
            except OrderError as exc:
                diary.ended = f"{diary.nation} has nobody left to give orders to, or the turn could not be read. {exc}"
                break
            notes = player.turn(view)
            thought = time.time() - began
            view.orders.write(save / seat_file)
            if keep:
                shutil.copy2(save / seat_file, Path(keep) / f"turn{view.orders.turn:03}" / "orders.2h")
            run = game.run_game(["-d", "--nomods", "--nonewai", "--host", SAVE], profile, timeout)
            if run.code != 0 or turn_file.read_bytes() == before or "Game Over!" in run.log:
                diary.ended = "Game over." if "Game Over!" in run.log else f"The game stopped: {last_words(run)}"
                store(view.orders.turn + 1, run.log + "\n--- output\n" + run.output)
                break
            battles = [b for b in read_battles(run.log, names, turn_file.read_bytes(), kinds) if me in b.sides]
            ours = {(c.name, str(c.unit.province)) for c in view.orders.commanders}
            refused = re.findall(r"illegal (?:unit|com): .+", run.log) + [
                m[0] for m in re.finditer(r"\*\*\* (\S+) the .+ has an invalid host_order \d+ \(lnr (\d+).+", run.log)
                if (m[1], m[2]) in ours]
            if hasattr(player, "learn"):
                player.learn(me, battles, refused)
            now = {"turn": view.orders.turn, "provinces": len(view.mine), "troops": len(view.orders.units),
                   "gold": view.orders.gold, "orders": notes, "seconds": round(thought + run.seconds, 1),
                   "battles": [{"place": b.place, "won": b.winner == me, "report": report(b, nations)} for b in battles],
                   "refused": refused, "cheat": CHEAT.findall(run.log)}
            diary.turns.append(now)
            store(view.orders.turn + 1, run.log)
            fights = ", ".join(f"{'won' if b['won'] else 'lost'} {b['place']}" for b in now["battles"])
            say(f"Turn {now['turn']}: {now['provinces']} provinces, {now['troops']} units. {' '.join(notes)}"
                + (f" [{fights}]" if fights else ""))
    return diary
