"""The local web server behind the app. Standard library only, this PC only.

It listens on 127.0.0.1 and additionally refuses any request whose Host or
Origin is not its own address, so no website you visit can drive it.
"""
from __future__ import annotations

import json
import re
import threading
from collections import OrderedDict, defaultdict
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from ..world import land_value
from ..world.config import ConfigError, MapConfig, schema
from ..world.model import World
from ..world.registry import UnknownEntry
from . import engine, sharing
from .jobs import Busy, Job, Runner

STATIC = Path(__file__).parent / "static"
TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".svg": "image/svg+xml"}
MAX_BODY = 1 << 20
KEEP_WORLDS = 24
THUMB_WIDTH = 320
CSP = "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"


class HttpError(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code


@dataclass
class Entry:
    id: str
    world: World
    details: dict
    report: dict | None
    report_error: str = ""
    locks: dict[tuple, threading.Lock] = field(default_factory=lambda: defaultdict(threading.Lock))
    images: dict[tuple, bytes] = field(default_factory=dict)
    wars: dict[str, dict] = field(default_factory=dict)

    def summary(self) -> dict:
        cfg, rep = self.details["config"], self.report or {}
        return {"id": self.id, "name": self.details["name"], "seed": cfg["seed"], "players": cfg["players"],
                "landform": cfg["landform"], "theme": cfg["theme"],
                "balance": rep.get("balance"), "interest": rep.get("interest"),
                "failures": len(rep.get("hard_failures", []))}


class App:
    """State shared by all requests."""

    def __init__(self):
        self.runner = Runner()
        self.worlds: OrderedDict[str, Entry] = OrderedDict()
        self._n = 0
        self.lock = threading.Lock()

    def entry(self, id: str) -> Entry:
        e = self.worlds.get(id)
        if e is None:
            raise HttpError(404, "That world is no longer in memory. Forge it again from its settings.")
        return e

    def add(self, world: World) -> Entry:
        rep, err = None, ""
        try:
            rep = engine.report(world)
        except engine.PartMissing as exc:
            err = str(exc)
        with self.lock:
            self._n += 1
            e = Entry(f"w{self._n}", world, engine.describe(world), rep, err)
            self.worlds[e.id] = e
            while len(self.worlds) > KEEP_WORLDS:
                self.worlds.popitem(last=False)
        return e

    # -- work ---------------------------------------------------------------
    def start_forge(self, data: dict) -> Job:
        config = MapConfig.from_dict(data).validate()

        def work(job: Job) -> str:
            world = engine.forge(config, lambda f, m="": job.tick(0.82 * f, m))
            job.tick(0.84, "Weighing the omens")
            entry = self.add(world)
            try:
                job.tick(0.88, "Painting the map")
                self.image(entry, 0, "draft_summer")
            except BaseException:
                self.worlds.pop(entry.id, None)
                raise
            return entry.id

        return self.runner.start("forge", work, (ConfigError, engine.PartMissing, UnknownEntry, *engine.user_errors()))

    def start_check(self, entry: Entry) -> Job:
        def work(job: Job) -> dict:
            return engine.check_in_game(entry.world, tick=job.tick)
        return self.runner.start("check", work, (engine.PartMissing, OSError, RuntimeError, ValueError))

    def start_war(self, entry: Entry, kind: str) -> Job:
        if kind not in engine.wars():
            raise HttpError(501, "This copy of the map maker cannot play that kind of war.")

        def work(job: Job) -> dict:
            entry.wars[kind] = engine.war(entry.world, kind, job.tick)
            return {"world": entry.id, "kind": kind}
        return self.runner.start("war", work, (engine.PartMissing, OSError, RuntimeError, ValueError))

    def image(self, e: Entry, plane: int, kind: str) -> bytes:
        if not 0 <= plane < len(e.world.planes):
            raise HttpError(404, "This world has no such plane.")
        key = (plane, kind)
        with self.lock:
            lock = e.locks[key]
        with lock:                       # two requests for one picture share the work
            if key not in e.images:
                if kind == "labels":
                    made = engine.label_png(e.world, plane)
                elif kind == "thumb":
                    made = engine.shrink(self.image(e, plane, "draft_summer"), THUMB_WIDTH)
                else:
                    made = engine.picture(e.world, plane, kind.endswith("winter"), kind.startswith("draft"))
                e.images[key] = made
            return e.images[key]


ROUTES: list[tuple[str, re.Pattern, str]] = [
    ("GET", re.compile(r"/api/state"), "state"),
    ("GET", re.compile(r"/api/schema"), "schema"),
    ("GET", re.compile(r"/api/nations"), "nations"),
    ("GET", re.compile(r"/api/worlds"), "worlds"),
    ("GET", re.compile(r"/api/world/(w\d+)"), "world"),
    ("GET", re.compile(r"/api/world/(w\d+)/(\d)/(summer|winter|draft_summer|draft_winter|labels|thumb)"), "image"),
    ("GET", re.compile(r"/api/world/(w\d+)/download"), "download"),
    ("GET", re.compile(r"/api/world/(w\d+)/(\d)/poster_(summer|winter)(_names)?"), "poster"),
    ("POST", re.compile(r"/api/world/(w\d+)/install"), "install"),
    ("POST", re.compile(r"/api/world/(w\d+)/check"), "check"),
    ("POST", re.compile(r"/api/world/(w\d+)/war/(simulation|real)"), "war"),
    ("GET", re.compile(r"/api/world/(w\d+)/war/(simulation|real)"), "replay"),
    ("POST", re.compile(r"/api/forge"), "forge"),
    ("POST", re.compile(r"/api/surprise"), "surprise"),
    ("POST", re.compile(r"/api/share"), "share"),
    ("POST", re.compile(r"/api/read"), "read"),
    ("POST", re.compile(r"/api/reroll"), "reroll"),
    ("GET", re.compile(r"/api/job/(\d+)"), "job"),
    ("POST", re.compile(r"/api/job/(\d+)/cancel"), "cancel"),
]


class Handler(BaseHTTPRequestHandler):
    server_version, sys_version = "MapMaker", ""
    protocol_version = "HTTP/1.1"
    timeout = 60
    static, routes = STATIC, None           # another small app can bring its own pages and addresses

    @property
    def app(self) -> App:
        return self.server.app

    def log_message(self, *args: Any) -> None:
        pass

    # -- plumbing --------------------------------------------------------------
    def do_GET(self) -> None:
        self._serve("GET")

    def do_POST(self) -> None:
        self._serve("POST")

    def _guard(self) -> None:
        port = self.server.server_address[1]
        ours = {f"127.0.0.1:{port}", f"localhost:{port}"}
        if self.headers.get("Host", "").lower() not in ours:
            raise HttpError(403, "Wrong host. Open the map maker at its own address.")
        origin = self.headers.get("Origin")
        if origin is not None and origin.lower() not in {f"http://{h}" for h in ours}:
            raise HttpError(403, "Requests from other sites are refused.")

    def _body(self) -> dict:
        if self.headers.get("Content-Type", "").split(";")[0].strip().lower() != "application/json":
            raise HttpError(415, "Send JSON.")
        try:
            n = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            raise HttpError(400, "Bad length.") from None
        if not 0 <= n <= MAX_BODY:
            raise HttpError(413, "That is too much text.")
        try:
            self._body_read = True
            data = json.loads(self.rfile.read(n) or b"{}")
        except (ValueError, UnicodeDecodeError):
            raise HttpError(400, "That is not valid JSON.") from None
        if not isinstance(data, dict):
            raise HttpError(400, "Expected a JSON object.")
        return data

    def _drain(self) -> None:
        """Read what is left of a refused request. Closing with bytes unread makes Windows
        reset the connection, and the browser then never sees why it was refused."""
        n = self.headers.get("Content-Length", "")
        if not self._body_read and n.isdigit() and 0 < int(n) <= MAX_BODY:
            self._body_read = True
            self.connection.settimeout(2)
            try:
                self.rfile.read(int(n))
            except OSError:
                pass

    def _serve(self, method: str) -> None:
        self._body_read = False
        try:
            self._guard()
            path = urlsplit(self.path).path
            data = self._body() if method == "POST" else {}
            for verb, pattern, name in self.routes or ROUTES:
                m = pattern.fullmatch(path)
                if m and verb == method:
                    return getattr(self, "on_" + name)(*m.groups(), **({"data": data} if method == "POST" else {}))
            if method == "GET":
                return self._static(path)
            raise HttpError(404, "No such address.")
        except HttpError as exc:
            self._json({"error": str(exc)}, exc.code)
        except (ConfigError, UnknownEntry) as exc:
            self._json({"error": str(exc)}, 400)
        except Busy as exc:
            self._json({"error": str(exc)}, 409)
        except engine.PartMissing as exc:
            self._json({"error": str(exc)}, 501)
        except engine.user_errors() as exc:
            self._json({"error": f"{exc}"[:1].upper() + f"{exc}"[1:]}, 409)
        except (ConnectionError, TimeoutError):
            self.close_connection = True
        except Exception as exc:
            import traceback
            traceback.print_exc()
            self._json({"error": f"{type(exc).__name__}: {exc}"}, 500)

    def _send(self, body: bytes, ctype: str, code: int = 200, **headers: str) -> None:
        if code >= 400:
            self._drain()
            self.close_connection = True
        self.send_response(code)
        base = {"Content-Type": ctype, "Content-Length": str(len(body)), "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff", "Content-Security-Policy": CSP, "Referrer-Policy": "no-referrer",
                "Cross-Origin-Resource-Policy": "same-origin"}
        base.update({k.replace("_", "-"): v for k, v in headers.items()})
        if self.close_connection:
            base["Connection"] = "close"
        for k, v in base.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, data: Any, code: int = 200) -> None:
        self._send(json.dumps(data, default=_plain).encode(), "application/json", code)

    def _static(self, path: str) -> None:
        name = "index.html" if path == "/" else path.lstrip("/")
        file = self.static / name
        if not re.fullmatch(r"[a-z_]+\.[a-z]+", name) or file.suffix not in TYPES or not file.is_file():
            raise HttpError(404, "No such page.")
        self._send(file.read_bytes(), TYPES[file.suffix])

    # -- endpoints ---------------------------------------------------------------
    def on_state(self) -> None:
        job = self.app.runner.current()
        self._json({"plugins": engine.boot(), "game": engine.game_info(), "wars": engine.wars(), "war_hint": engine.war_block() or "",
                    "rerolls": engine.rerolls(),
                    "job": job.to_dict() if job else None})

    def on_schema(self) -> None:
        engine.boot()
        self._json(schema())

    def on_nations(self) -> None:
        self._json([{k: n.get(k) for k in ("id", "name", "era", "home")} for n in land_value.nations().values()])

    def on_worlds(self) -> None:
        self._json([e.summary() for e in self.app.worlds.values()])

    def on_world(self, id: str) -> None:
        e = self.app.entry(id)
        self._json({"id": id, **e.details, "report": e.report, "report_error": e.report_error, "wars": sorted(e.wars),
                    "arena": engine.arena(e.world)})

    def on_image(self, id: str, plane: str, kind: str) -> None:
        body = self.app.image(self.app.entry(id), int(plane), kind)
        self._send(body, "image/png" if kind == "labels" else "image/jpeg")

    def on_download(self, id: str) -> None:
        name, body = engine.export_zip(self.app.entry(id).world)
        self._send(body, "application/zip", Content_Disposition=f'attachment; filename="{name}"')

    def on_poster(self, id: str, plane: str, season: str, names: str | None) -> None:
        e = self.app.entry(id)
        if int(plane) >= len(e.world.planes):
            raise HttpError(404, "This world has no such plane.")
        body = engine.poster(e.world, int(plane), season == "winter", bool(names))
        name = re.sub(r"[^A-Za-z0-9]+", "_", e.world.name).strip("_") or "world"
        self._send(body, "image/png", Content_Disposition=f'attachment; filename="{name}.png"')

    def on_install(self, id: str, data: dict) -> None:
        self._json({"path": str(engine.install(self.app.entry(id).world))})

    def on_check(self, id: str, data: dict) -> None:
        self._json(self.app.start_check(self.app.entry(id)).to_dict(), 202)

    def on_war(self, id: str, kind: str, data: dict) -> None:
        self._json(self.app.start_war(self.app.entry(id), kind).to_dict(), 202)

    def on_replay(self, id: str, kind: str) -> None:
        found = self.app.entry(id).wars.get(kind)
        if found is None:
            raise HttpError(404, "That war has not been played out yet.")
        self._json(found)

    def on_forge(self, data: dict) -> None:
        engine.boot()
        self._json(self.app.start_forge(data.get("config") or {}).to_dict(), 202)

    def on_surprise(self, data: dict) -> None:
        engine.boot()
        cfg = MapConfig.from_dict(data.get("config") or {})
        self._json(engine.surprise(cfg, {str(k) for k in data.get("locked", [])}).to_dict())

    def on_share(self, data: dict) -> None:
        engine.boot()
        cfg = MapConfig.from_dict(data.get("config") or {}).validate()
        self._json({"code": sharing.share_code(cfg), "settings": cfg.to_dict()})

    def on_read(self, data: dict) -> None:
        engine.boot()
        self._json(sharing.read_settings(str(data.get("text", ""))).to_dict())

    def on_reroll(self, data: dict) -> None:
        engine.boot()
        self._json(engine.reroll(MapConfig.from_dict(data.get("config") or {}), str(data.get("part"))).to_dict())

    def on_job(self, id: str) -> None:
        job = self.app.runner.get(id)
        if job is None:
            raise HttpError(404, "That job is gone.")
        self._json(job.to_dict())

    def on_cancel(self, id: str, data: dict) -> None:
        job = self.app.runner.get(id)
        if job is None:
            raise HttpError(404, "That job is gone.")
        job.cancel()
        self._json(job.to_dict())


def _plain(o: Any) -> Any:
    if hasattr(o, "item"):
        return o.item()
    if hasattr(o, "tolist"):
        return o.tolist()
    if isinstance(o, (set, frozenset, tuple)):
        return sorted(o) if not isinstance(o, tuple) else list(o)
    return str(o)


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False       # on Windows reuse would let two map makers share a port

    def __init__(self, port: int = 0):
        super().__init__(("127.0.0.1", port), Handler)
        self.app = App()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server_address[1]}/"


def open_server(port: int, tries: int = 20) -> Server:
    """Bind the wanted port, or the next free one."""
    for p in range(port, port + tries):
        try:
            return Server(p)
        except OSError:
            continue
    raise OSError(f"No free port between {port} and {port + tries - 1}.")


__all__ = ["App", "Server", "open_server"]
