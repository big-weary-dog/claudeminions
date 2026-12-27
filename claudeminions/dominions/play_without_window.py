"""Play whole games with no window: a scripted player against the game's own computer players.

Each turn is one call to the game's text mode. The player reads its turn file, writes its order
file, the game checks and hosts it. Everything happens in a throwaway profile. To play a game that is kept
between turns, use `Match` in hosted_game.py.
"""
from __future__ import annotations

import shutil
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from ..battles.battle_log import report
from ..bot.simple_player import Captain
from ..map_maker.world import land_value
from .hosted_game import Match, MatchError
from .order_file import OrderError


@dataclass
class Diary:
    nation: str
    turns: list[dict] = field(default_factory=list)
    ended: str = ""


def play(map_dir: str | Path, turns: int = 15, *, level: str = "normal", player=None, keep: str | Path | None = None,
         say: Callable[[str], None] = lambda text: None, timeout: float = 120, nation: int | None = None) -> Diary:
    """Host *turns* turns with *player* giving the orders. *keep* saves every turn's files and log.
    *nation* is Middle Age Ulm unless named; the example player only knows how to play that one."""
    player = player or Captain()
    nations = {n: row["name"] for n, row in land_value.nations().items()}
    with tempfile.TemporaryDirectory(prefix="claude-player-", ignore_cleanup_errors=True) as tmp:
        try:
            match = Match.create(tmp, map_dir, [nation] if nation else None, level, timeout=timeout)
        except MatchError as exc:
            raise RuntimeError(str(exc)) from None
        me = match.seats[0]
        diary = Diary(nations[me])

        def store(number: int, log: str) -> None:
            if keep:
                folder = Path(keep) / f"turn{number:03}"
                folder.mkdir(parents=True, exist_ok=True)
                (folder / "log.txt").write_text(log, "utf-8")
                for f in match.save_folder.iterdir():
                    if not f.name.startswith("__"):
                        shutil.copy2(f, folder / f.name)

        store(1, match.log)
        for _ in range(turns):
            began = time.time()
            try:
                view = match.view()
            except OrderError as exc:
                diary.ended = f"{diary.nation} has nobody left to give orders to, or the turn could not be read. {exc}"
                break
            notes = player.turn(view)
            thought = time.time() - began
            match.save(view)
            if keep:
                shutil.copy2(match.order_file(), Path(keep) / f"turn{view.orders.turn:03}" / "orders.2h")
            done = match.host(timeout)
            store(view.orders.turn + 1, done.log)
            if done.ended:
                diary.ended = done.ended
                break
            if hasattr(player, "learn"):
                player.learn(me, done.battles, done.refused[me])
            now = {"turn": view.orders.turn, "provinces": len(view.mine), "troops": len(view.orders.units),
                   "gold": view.orders.gold, "orders": notes, "seconds": round(thought + done.seconds, 1),
                   "battles": [{"place": b.place, "won": b.winner == me, "report": report(b, nations)} for b in done.battles],
                   "refused": done.refused[me], "cheat": done.cheat}
            diary.turns.append(now)
            fights = ", ".join(f"{'won' if b['won'] else 'lost'} {b['place']}" for b in now["battles"])
            say(f"Turn {now['turn']}: {now['provinces']} provinces, {now['troops']} units. {' '.join(notes)}"
                + (f" [{fights}]" if fights else ""))
    return diary
