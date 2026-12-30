"""A recorded game of one nation: every month as its player saw it, and as they left it with their orders given.

    game = Recording.open("71_nuke_b_202.z", "out/mapnuke")
    game.seen(4)            # the view at the start of the fifth recorded month
    game.ordered(4)         # the same with the month's orders in it, and what each of them cost

A recording is a zlib-packed pickle: "nation", "map", "seed", "home" and "months". Each month has the whole turn file ("turn"), the orders
given ("given", as in plain_orders.py), what was left of the gold ("left"), the battles that followed ("battles") and, where somebody noted
it, who really stood in the lands of independents ("truth"). A pickle can run code when it is read: open only your own recordings.
"""
from __future__ import annotations

import pickle
import tempfile
import zlib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from ..dominions import plain_orders
from ..dominions.hosted_game import Ground
from ..dominions.month_view import View


@dataclass(eq=False)
class Recording:
    game: dict
    world: Path                 # the folder of its map
    ground: Ground

    @classmethod
    def open(cls, file: str | Path, maps: str | Path) -> "Recording":
        game = pickle.loads(zlib.decompress(Path(file).read_bytes()))
        world = Path(maps) / game["map"]
        return cls(game, world, Ground.read(world))

    @property
    def nation(self) -> int:
        return self.game["nation"]

    @property
    def months(self) -> list[dict]:
        return self.game["months"]

    def _view(self, i: int) -> View:
        g, month = self.ground, self.months[i]
        with tempfile.TemporaryDirectory(prefix="turn_") as place:
            file = Path(place) / "turn.trn"
            file.write_bytes(month["turn"])
            view = View(file, g.links, g.blocked, g.names, g.borders, g.terrain)
        view.home, view.silent, view.far = self.game["home"], set(month.get("silent", ())), True
        return view

    @lru_cache(maxsize=4)
    def seen(self, i: int) -> View:
        return self._view(i)

    @lru_cache(maxsize=4)
    def ordered(self, i: int) -> tuple[View, list[dict]]:
        """The month as it was handed to the game, and what became of each order: see `plain_orders.apply`."""
        view = self._view(i)
        return view, plain_orders.apply(view, self.months[i].get("given", []))
