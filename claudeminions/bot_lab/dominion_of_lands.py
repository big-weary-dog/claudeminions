"""Which lands had our dominion, among those that the bot attacks and those that it could attack and does not? From saved turns. No game is started.

    rows = read(Path("out/real_armies/turns"), Path("out/mapnuke"))

A saved turn is a zip of a game's folder, called MAP_SEED_MONTH.zip: match.json, savedgames, and bots.json with the *seed* and *memory* of each
nation's bot as it stood before that turn. The bot gives its orders for the month once more, and they say what it attacks. A player's own turn file
shows his dominion wherever he has any, so a land that shows none has none.

What is attacked depends on the bot. To weigh recorded games take the version that played them: `weigh` stops if a kind of land is missing.
"""
from __future__ import annotations

import json
import re
import shutil
import tempfile
import zipfile
from collections.abc import Iterator
from pathlib import Path

from ..bot.bot_player import Bot
from ..bot.decisions.temperament import STEWARD, tuned
from ..dominions import order_codes, order_file, run_game
from ..dominions.hosted_game import Match
from .real_armies import MADE, REFUSED, roads, steps

ARMY = 5                        # men under a commander, to count as an attack


def read(turns: Path, maps: Path) -> list[dict]:
    """A row for every scouted land of independents that an army attacks or stands next to: *turn*, *nation*, *month*, *land*, *hops* from home,
    *side* (`MADE` or `REFUSED`) and whether it had our *own* dominion."""
    return [row for pack in sorted(turns.glob("*.zip")) for row in _of(pack, maps)]


def _of(pack: Path, maps: Path) -> Iterator[dict]:
    name = re.sub(r"_\d+_\d+$", "", pack.stem)
    ways = roads(maps / name / f"{name}.map")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as place:
        folder = Path(place) / "game"
        run_game.make_profile(folder)
        shutil.copytree(maps / name, folder / "maps" / name)
        with zipfile.ZipFile(pack) as whole:
            whole.extractall(folder)
        match = Match.open(folder)
        for nation, kept in json.loads((folder / "bots.json").read_text("utf-8")).items():
            nation, view = int(nation), match.view(int(nation))
            body = order_file._opened(match.turn_file(nation).read_bytes())
            truth = {n: order_file.facts(record) for n, record in order_file._provinces(body).items()}
            Bot(tuned(STEWARD, {}), kept["seed"], kept["memory"]).turn(view)
            armies = [c for c in view.orders.commanders if len(view.orders.army(c)) >= ARMY]
            aims = {c.target for c in armies if c.order == order_codes.MOVE}
            near = {n for c in armies for n in ways[c.unit.province]}
            far = steps(match.ground.links, view.home)
            for land, report in view.reports.items():
                if land not in view.mine and report.scouted and truth[land]["holder"] == 0 and land in aims | near:
                    yield {"turn": pack.stem, "nation": nation, "month": int.from_bytes(body[14:18], "little"), "land": land, "hops": far[land],
                           "side": MADE if land in aims else REFUSED, "own": truth[land]["faith"] == nation and truth[land]["strength"] > 0}
