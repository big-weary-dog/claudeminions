"""Serves the adventure to a browser on this PC. It refuses everyone else, like the map forge's own server."""
from __future__ import annotations

import random
import re
import threading
import webbrowser
from http.server import ThreadingHTTPServer
from pathlib import Path

from ..dominions import unit_pictures
from ..dominions.hosted_game import MatchError
from ..dominions.order_file import OrderError
from ..dominions.plain_orders import BadAction
from ..map_maker.app.server import Handler, HttpError
from . import kept_battles, painted_map
from .storyteller import Tale

ROUTES = [("POST", re.compile(r"/api/begin"), "begin"), ("POST", re.compile(r"/api/say"), "say"),
          ("POST", re.compile(r"/api/desk"), "desk"), ("POST", re.compile(r"/api/options"), "options"), ("POST", re.compile(r"/api/battles"), "battles"),
          ("GET", re.compile(r"/api/film/(\d{1,4})/(\d{1,2})"), "film"), ("GET", re.compile(r"/unit/(\d{1,5})/([01])\.png"), "unit"),
          ("GET", re.compile(r"/map/([\w-]{1,80})/(\d)/(land|lands)"), "map")]


class Teller(Handler):
    server_version = "DominionsAdventure"
    static, routes = Path(__file__).parent / "static", ROUTES

    def _turn(self, act) -> None:
        if not self.server.busy.acquire(timeout=2):
            raise HttpError(409, "The month is still passing. Wait for it.")
        try:
            self._json(act(self.server.tale))
        except (MatchError, BadAction, OrderError) as exc:
            raise HttpError(409, str(exc)) from None
        finally:
            self.server.busy.release()

    def on_begin(self, data: dict) -> None:
        self._turn(lambda tale: tale.begin())

    def on_map(self, key: str, number: str, what: str) -> None:
        match = self.server.tale.match
        if not match or match.about["map"] != key or int(number) >= len(planes := painted_map.planes(str(match.folder / "maps" / key))):
            raise HttpError(404, "There is no such map in this tale.")
        plane = planes[int(number)]
        self._send(plane.land, "image/jpeg") if what == "land" else self._send(plane.lands, "image/png")

    def on_say(self, data: dict) -> None:
        words = data.get("words")
        if not isinstance(words, str):
            raise HttpError(400, "Say something.")
        self._turn(lambda tale: tale.say(words) if tale.scene else tale.begin())

    def on_desk(self, data: dict) -> None:
        op = data.get("op", "")
        if not isinstance(op, str):
            raise HttpError(400, "Say what to change.")
        self._turn(lambda tale: tale.desk(op, data))

    def on_options(self, data: dict) -> None:
        if type(data.get("who")) is not int:
            raise HttpError(400, "Say which commander.")
        self._turn(lambda tale: tale.options(data["who"]))

    def on_battles(self, data: dict) -> None:
        month = data.get("month")
        if month is not None and type(month) is not int:
            raise HttpError(400, "A month is a number.")
        self._turn(lambda tale: tale.fights(month))


    def on_film(self, month: str, i: str) -> None:
        match = self.server.tale.match
        if not match:
            raise HttpError(404, "There is no tale open.")
        self._send(kept_battles.film(match.folder, int(month), int(i)), "application/json")

    def on_unit(self, kind: str, strikes: str) -> None:
        """A unit's picture, out of the game that is installed here."""
        try:
            picture = unit_pictures.unit(int(kind), strikes == "1")
        except (LookupError, OSError, ValueError, unit_pictures.struct.error):
            picture = b""
        if not picture:
            raise HttpError(404, "The game has no such picture.")
        self._send(picture, "image/png", Cache_Control="private, max-age=86400")


class AdventureServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def __init__(self, port: int, tale: Tale):
        super().__init__(("127.0.0.1", port), Teller)
        self.tale, self.busy = tale, threading.Lock()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server_address[1]}/"


def open_server(port: int, tale: Tale, tries: int = 20) -> AdventureServer:
    for p in range(port, port + tries) if port else (0,):
        try:
            return AdventureServer(p, tale)
        except OSError:
            continue
    raise OSError(f"No free port between {port} and {port + tries - 1}.")


def own_world(folder: Path) -> Path:
    """The world for tales when no map was named: made once, then kept with them."""
    from ..map_maker.world.config import MapConfig
    from ..dominions import export
    from ..map_maker.make_map import forge_one

    home = Path(folder) / "world"
    if made := sorted(home.glob("*/*.map")):
        return made[0].parent
    print("Making a world. This takes a moment.", flush=True)
    return Path(export(forge_one(MapConfig(seed=random.randrange(1, 10 ** 6), players=4, candidates=4)), home).folder)


def serve(port: int, map_dir: Path | None, folder: Path, browser: bool = True) -> None:
    map_dir = map_dir or own_world(folder)
    if not list(Path(map_dir).glob("*.map")):
        raise MatchError(f"There is no map in {map_dir}. Make one with: map-maker.bat forge")
    server = open_server(port, Tale(folder, map_dir))
    print(f"Dominions, Text Adventure Edition: {server.url}\nClose this window or press Ctrl+C to stop. Your tales are kept in {folder}.", flush=True)
    if browser:
        webbrowser.open(server.url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
