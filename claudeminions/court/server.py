"""Seats at the table, for browsers on this PC. Every player has a key; whoever sends it is that person."""
from __future__ import annotations

import random
import re
import threading
import webbrowser
from http.server import ThreadingHTTPServer
from pathlib import Path

from ..bot.bot_player import cast
from ..dominions.hosted_game import Ground, Match
from ..map_maker.app.server import Handler, HttpError
from ..text_adventure import painted_map
from ..text_adventure.server import own_world
from .realm import Realm
from .table import Refused, Table

ROUTES = [("POST", re.compile(r"/api/join"), "join"), ("POST", re.compile(r"/api/look"), "look"), ("POST", re.compile(r"/api/do"), "do"),
          ("GET", re.compile(r"/map/([\w-]{1,80})/(\d)/(land|lands)"), "map"), ("GET", re.compile(r"/map\.js"), "chart")]


class Usher(Handler):
    server_version = "DominionsCourt"
    static, routes = Path(__file__).parent / "static", ROUTES

    @property
    def table(self) -> Table:
        return self.server.table

    def _who(self) -> str:
        try:
            return self.table.seat(self.headers.get("X-Seat", ""))
        except Refused as exc:
            raise HttpError(403, str(exc)) from None

    def on_join(self, data: dict) -> None:
        try:
            self._json({"key": self.table.join(data.get("name"), data.get("house"), data.get("motto"), data.get("style"))})
        except Refused as exc:
            raise HttpError(409, str(exc)) from None

    def on_look(self, data: dict) -> None:
        who = self._who()
        if data.get("since") == self.table.version:
            return self._json({"same": True})
        self._json(self.table.look(who) | {"map": self._map(who)})

    def on_do(self, data: dict) -> None:
        who, op = self._who(), data.get("op")
        try:
            self.table.do(who, op if isinstance(op, str) else "", data)
        except Refused as exc:
            raise HttpError(409, str(exc)) from None
        self._json({"ok": True})

    def _map(self, who: str) -> dict:
        """The adventure's map, with our own lands in the colours of those who hold them."""
        table, folder = self.table, self._folder()
        with table.lock:
            out, court = painted_map.known(table.realm.view, folder), table.court
            for n, p in court.lands.items():
                if n in out["lands"]:
                    out["lands"][n]["who"] = court.people[p].number
            out["names"][out["me"]] = "The crown"
            out["me"] = court.people[who].number
            out["names"] |= {p.number: p.title for p in court.people.values() if p.noble}
        return out

    def _folder(self) -> Path:
        match = self.table.realm.match
        return match.folder / "maps" / match.about["map"]

    def on_map(self, key: str, number: str, what: str) -> None:
        if self._folder().name != key or int(number) >= len(planes := painted_map.planes(str(self._folder()))):
            raise HttpError(404, "There is no such map here.")
        plane = planes[int(number)]
        self._send(plane.land, "image/jpeg") if what == "land" else self._send(plane.lands, "image/png")

    def on_chart(self) -> None:
        self._send((Path(painted_map.__file__).parent / "static" / "map.js").read_bytes(), "text/javascript; charset=utf-8")


class CourtServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def __init__(self, port: int, table: Table):
        super().__init__(("127.0.0.1", port), Usher)
        self.table, self.busy = table, threading.Lock()


def open_table(folder: Path, map_dir: Path | None, nation: int, level: str, alone: int) -> Table:
    """The court in this folder, or a new one, which the steward rules *alone* for some months so that there are commanders to go round."""
    game = Path(folder) / "game"
    if (game / "match.json").exists():
        match = Match.open(game)
        alone = 0
    else:
        map_dir = map_dir or own_world(folder)
        seed = random.randrange(1, 10 ** 6)
        match = Match.create(game, map_dir, [nation], level, bots=cast(Ground.read(map_dir).starts - 1, seed), seed=seed)
        match.about["seed"] = seed
    table = Table(Realm(match), Path(folder) / "court.json")
    for n in range(alone):
        print(f"The steward rules alone: month {n + 1} of {alone}.", flush=True)
        table.month()
    table.court.save(table.file)
    return table


def serve(port: int, map_dir: Path | None, folder: Path, nation: int, level: str, alone: int = 3, browser: bool = True) -> None:
    server = CourtServer(port, open_table(folder, map_dir, nation, level, alone))
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    print(f"The court is open: {url}\nEvery tab of the browser can be another player. Close this window or press Ctrl+C to stop.", flush=True)
    if browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
