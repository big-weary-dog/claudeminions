"""What one decision really brought: the same game is played on twice from the same month, once with it and once without.

Whole games say whether a version of the bot is better, but not why: a year holds hundreds of decisions, and luck drowns each of them. Here two
copies of a game differ by the orders of a single month. From then on everybody plays as usual in both, so what they own a few months later
tells what that month's change was worth. Nations whose orders did not change show how much luck alone moves the result.

A part that chooses by a number can say what it expects to gain (`Month.promised`), and that is noted beside what came of it.
"""
from __future__ import annotations

import shutil
import tempfile
from copy import deepcopy
from pathlib import Path

from ..bot.bot_player import Bot
from ..bot.decisions.temperament import STEWARD, tuned
from ..dominions import game_tables
from ..dominions.hosted_game import Match
from . import measured_game


class Unreadable(RuntimeError):
    """A turn could not be read, or the game ended. What was played until then still counts."""


def owned(view) -> dict[str, float]:
    """What a nation has: lands, gold in the treasury, and what its soldiers and commanders cost."""
    f = view.orders
    heads, chiefs = [c.unit.kind for c in f.commanders], {c.unit.number for c in f.commanders}
    soldiers = [u for u in f.units.values() if u.owner == f.nation and u.number not in chiefs]
    led = {u.number for c in f.commanders for u in f.army(c)}
    return {"lands": len(view.mine), "gold": f.gold, "led": len(led),
            "soldiers": sum(game_tables.gold(u.kind) for u in soldiers), "heads": sum(game_tables.gold(k, True) for k in heads),
            "mages": sum(game_tables.kind(k).mage for k in heads)}


class Line:
    """One course of the game."""

    def __init__(self, match: Match, bots: dict[int, Bot], month: int = 0):
        self.match, self.bots, self.month = match, bots, month

    def split(self, folder: Path) -> Line:
        """A copy that goes its own way from here."""
        shutil.copytree(self.match.folder, folder)
        return Line(Match.open(folder), {n: Bot(b.temper, b.seed, deepcopy(b.memory)) for n, b in self.bots.items()}, self.month)

    def looks(self) -> dict:
        views = {n: self.match.look(n, self.month) for n in self.bots}
        if why := next((w for _, w in views.values() if w), ""):
            raise Unreadable(why)
        return {n: v for n, (v, _) in views.items() if v is not None}

    def orders(self, change: dict | None = None) -> dict[int, tuple[list[dict], float]]:
        """Everybody gives orders, with the settings of *change* if there are any: (the orders, what the change was said to bring)."""
        out = {}
        for n, view in self.looks().items():
            bot = self.bots[n]
            mind = Bot(tuned(bot.temper, change), bot.seed, bot.memory) if change else bot
            mind.turn(view)
            self.match.save(view)
            out[n] = mind.month.given, sum(mind.month.promised.values())
        return out

    def host(self) -> None:
        done = self.match.host(replays=False)
        self.month = done.turn
        if done.ended or done.gaps:
            raise Unreadable(done.ended or "a rival's turn could not be read")
        for n, bot in self.bots.items():
            bot.learn(n, done.battles)

    def owned(self) -> dict[int, dict[str, float]]:
        return {n: owned(v) for n, v in self.looks().items()}


def play(world: Path, seed: int, at: list[int], after: int, change: dict, usual: dict | None = None) -> list[dict]:
    """In each month of *at* the game is also played on in a copy where every nation gives its orders with *change* for that one month: all may
    differ there at once. A row for each nation, with what it owned in the *after* months that followed, "with" the change and "without". A month
    in which nobody would do anything else is not played twice."""
    rows, sides, course = [], [], {}
    who = measured_game.nations(world, seed)
    with tempfile.TemporaryDirectory(prefix="fork_", ignore_cleanup_errors=True) as place:
        main = Line(measured_game.begin(world, seed, Path(place) / "game"), {n: Bot(tuned(STEWARD, measured_game.STANDARD | (usual or {})), seed + n, {}) for n in who})
        try:
            while main.month < max(at) + after:
                month = max(main.month, 1)
                side = main.split(Path(place) / f"side_{month}") if month in at else None
                as_usual = main.orders()
                if side:
                    changed = side.orders(change)
                    new = [n for n in changed if changed[n][0] != as_usual[n][0]]
                    if new:
                        sides.append((month, side, changed, new))
                    else:
                        shutil.rmtree(side.match.folder, ignore_errors=True)
                main.host()
                course[main.month] = main.owned()
        except Unreadable:
            pass
        for month, side, changed, new in sides:
            ends = []
            try:
                for i in range(after):
                    if i:
                        side.orders()
                    side.host()
                    ends.append(side.owned())
            except Unreadable:
                continue                            # half a comparison is none
            if month + after not in course:
                continue
            rows += [{"map": world.name, "seed": seed, "month": month, "nation": n, "changed": n in new, "promised": changed[n][1],
                      "with": [e[n] for e in ends], "without": [course[month + 1 + i][n] for i in range(after)]}
                     for n in changed if all(n in e for e in ends) and all(n in course[month + 1 + i] for i in range(after))]
    return rows
