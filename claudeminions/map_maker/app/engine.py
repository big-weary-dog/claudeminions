"""The one place where the app and the command line touch the rest of the map maker.

Every call into generation, painting, scoring and export goes through here, so a
missing or broken part turns into one readable sentence instead of a traceback.
"""
from __future__ import annotations

import importlib
import io
import random
import threading
import zipfile
from collections import OrderedDict
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Callable

import numpy as np

from ..world import land_value
from ..world.config import ConfigError, MapConfig
from ..world.model import World
from ..world.registry import load_plugins
from . import sharing, war_replay

Progress = Callable[[float, str], None]
DRAFT_WIDTH, MAX_PREVIEW = 900, 4000


class PartMissing(RuntimeError):
    """A piece of the map maker is not installed or failed to import."""


def part(module: str, attr: str) -> Any:
    try:
        return getattr(importlib.import_module(f"claudeminions.{module}"), attr)
    except (ImportError, AttributeError) as exc:
        raise PartMissing(f"This copy of the map maker cannot do that: claudeminions.{module}.{attr} is unavailable ({exc}).") from exc


_loaded: list[str] | None = None
_boot_lock = threading.Lock()


def boot() -> list[str]:
    """Register built-ins and plugins once. Returns plugin names."""
    global _loaded
    with _boot_lock:                   # the page asks for several things at once
        if _loaded is None:
            part("map_maker.startup", "bootstrap")()
            _loaded = load_plugins(part("map_maker.startup", "PLUGIN_DIR"))      # already imported, so this only lists them
    return _loaded


# -- forging -----------------------------------------------------------------
def forge(config: MapConfig, progress: Progress | None = None) -> World:
    boot()
    return part("map_maker.make_map", "forge")(config, progress or (lambda f, m: None))


def report(world: World) -> dict:
    if world.scores is None:
        world.scores = part("map_maker.judge", "evaluate")(world)
    return world.scores.to_dict()


# "Surprise me" leaves these as they are, locked or not.
KEPT = ("name", "nations", "options", "candidates", "province_px", "winter", "borders", "fairness", "thrones", "realm_recipe")


def surprise(config: MapConfig, locked: set[str], rng: random.Random | None = None) -> MapConfig:
    """Roll every unlocked world option. The result is always valid."""
    boot()
    rng, mix = rng or random.Random(), part("map_maker.make_map", "mix")
    now = config.to_dict()
    keep = {k: now[k] for k in {*KEPT, *locked} if k in now and k != "seed"}
    if config.nations:
        keep["players"] = config.players
    why = ""
    for _ in range(60):
        try:
            rolled = mix(rng.randrange(1, 2**31 - 1), **keep)
            return rolled.replace(seed=config.seed) if "seed" in locked else rolled
        except ConfigError as exc:
            why = str(exc)
    raise ConfigError(f"The locked options rule out every roll ({why}). Unlock one and try again.")


# -- optional parts: the app shows these only when they exist -----------------------
def rerolls() -> dict[str, str]:
    """What can be rolled again while the rest of a world stays put, as {part: label}.

    Filled by ``claudeminions.map_maker.make_map.REROLLS`` together with ``reroll(config, part) -> MapConfig``.
    """
    try:
        part("map_maker.make_map", "reroll")
        return dict(part("map_maker.make_map", "REROLLS"))
    except PartMissing:
        return {}


def reroll(config: MapConfig, what: str) -> MapConfig:
    if what not in rerolls():
        raise ConfigError(f"'{what}' cannot be rolled on its own.")
    return part("map_maker.make_map", "reroll")(config.validate(), what)


def arena(world: World) -> dict | None:
    """Results of games the computer played on this map, from ``claudeminions.ai_wars.summary(world)``:
    {"headline": str, "rows": [{"player": int, "wins": int, "games": int, "note": str}]}, or None."""
    try:
        return part("ai_wars", "summary")(world)
    except PartMissing:
        return None


# -- wars ------------------------------------------------------------------------
def war_block() -> str | None:
    """Why the real game cannot play a war here: "" when it can, None when this copy has no arena."""
    try:
        part("ai_wars.war_replay", "war")
        return part("ai_wars", "ready")()
    except PartMissing:
        return None


def wars() -> list[str]:
    """Kinds of war this copy can play out right now."""
    return ["simulation"] + (["real"] if war_block() == "" else [])


def war(world: World, kind: str, tick: Progress) -> dict:
    boot()
    log = war_replay.simulate(world, tick) if kind == "simulation" else part("ai_wars.war_replay", "war")(world, progress=tick)
    return war_replay.prepare(log, world)


# -- describing worlds ---------------------------------------------------------
def nation_name(config: MapConfig, player: int | None) -> str:
    if player is None or not config.nations or player >= len(config.nations):
        return ""
    nat = land_value.nations().get(int(config.nations[player]))
    return nat["name"] if nat else ""


def describe(world: World) -> dict:
    """Everything the page needs apart from pictures."""
    gates: dict[tuple[int, int], list[dict]] = {}
    for g in world.gates:
        gates.setdefault((g.plane_a, g.prov_a), []).append({"plane": g.plane_b, "province": g.prov_b})
        gates.setdefault((g.plane_b, g.prov_b), []).append({"plane": g.plane_a, "province": g.prov_a})
    planes = []
    for pi, plane in enumerate(world.planes):
        part_ = plane.partition
        planes.append({
            "name": plane.name, "cave": plane.is_cave or bool(plane.realm),       # no winter painting
            "realm": plane.realm and {k: plane.realm[k] for k in ("label", "role", "story", "danger")}, "aspect": part_.aspect,
            "wrap_x": part_.wrap_x, "wrap_y": part_.wrap_y,
            "borders": [[a, b, k.value] for (a, b), k in sorted(plane.borders.items())],
            "provinces": [{
                "i": p.index, "x": round(p.x, 5), "y": round(p.y, 5), "name": p.name or f"Province {p.index + 1}",
                "terrain": p.terrain.value, "size": p.size, "water": p.is_water, "fresh": p.fresh_water,
                "warmer": bool(p.warmer), "colder": bool(p.colder), "many_sites": bool(p.many_sites),
                "throne": p.throne, "start": p.start, "region": p.region, "wall": not p.passable,
                "gold": round(land_value.gold(p), 2), "resources": round(land_value.resources(p), 2),
                "gates": gates.get((pi, p.index), []),
                "guards": [{"leader": s.name, "kind": s.leader_kind, "units": [[n, kind] for _, kind, n in s.units],
                            "power": round(s.power)} for s in p.garrison],
                "sites": [{"name": name, "gives": gives} for _, name, gives in p.sites],
            } for p in plane.provinces],
        })
    return {"name": world.name, "description": world.description, "notes": list(world.notes),
            "config": world.config.to_dict(), "planes": planes, "code": sharing.share_code(world.config),
            "setup": game_settings(world),
            "theme": getattr(getattr(world, "theme", None), "label", ""),
            "players": [{"player": i, "nation": nation_name(world.config, i)} for i in range(world.config.players)]}


def label_png(world: World, plane: int, height: int = 900) -> bytes:
    """Province ids packed into colours (id + 1 = R + 256 G), for picking and overlays."""
    from PIL import Image

    part_ = world.planes[plane].partition
    h = min(height, 1200)
    h += h % 2
    w = int(round(h * part_.aspect))
    w += w % 2
    ids = part_.rasterise(h, w) + 1
    rgb = np.stack([ids & 255, ids >> 8, np.zeros_like(ids)], -1).astype(np.uint8)
    return encode(Image.fromarray(rgb), "PNG")


def encode(image: Any, fmt: str) -> bytes:
    buf = io.BytesIO()
    opts = {"quality": 90} if fmt == "JPEG" else {"compress_level": 1}
    image.convert("RGB").save(buf, fmt, **opts)
    return buf.getvalue()


class Studio:
    """Paints each picture once and keeps the latest few, since a full painting takes many seconds."""

    def __init__(self, keep_bytes: int = 300_000_000):
        self.keep_bytes = keep_bytes
        self._done: OrderedDict[tuple, tuple[World, np.ndarray]] = OrderedDict()
        self._busy: dict[tuple, threading.Lock] = {}
        self._lock = threading.Lock()
        self._big = threading.Semaphore(2)

    def render(self, world: World, plane: int = 0, winter: bool = False, width: int | None = None,
               height: int | None = None) -> np.ndarray:
        key = (id(world), plane, winter, height, width)      # the entry holds the world, so its id stays unique
        with self._lock:
            busy = self._busy.setdefault(key, threading.Lock())
        with busy:
            with self._lock:
                if key in self._done:
                    self._done.move_to_end(key)
                    return self._done[key][1].copy()
            with self._big:
                img = part("map_maker.paint", "render")(world, plane=plane, winter=winter, width=width, height=height)
            with self._lock:
                self._done[key] = (world, img)
                self._busy.pop(key, None)
                while len(self._done) > 1 and sum(i.nbytes for _, i in self._done.values()) > self.keep_bytes:
                    self._done.popitem(last=False)
            return img.copy()


studio = Studio()


def picture(world: World, plane: int, winter: bool, draft: bool) -> bytes:
    """The painting as the game will show it. A draft is the same scene, small and quick."""
    from PIL import Image

    winter = winter and not (world.planes[plane].is_cave or world.planes[plane].realm)
    h, w = part("dominions.map_writer", "image_size")(world, plane)
    if draft or w > MAX_PREVIEW:
        img = part("map_maker.paint", "render")(world, plane=plane, winter=winter, width=min(w, DRAFT_WIDTH if draft else MAX_PREVIEW))
    else:
        img = studio.render(world, plane, winter, w, h)       # same size as the export, which can then reuse it
    return encode(Image.fromarray(img), "JPEG")


def poster(world: World, plane: int, winter: bool, names: bool) -> bytes:
    winter = winter and not (world.planes[plane].is_cave or world.planes[plane].realm)
    h, w = part("dominions.map_writer", "image_size")(world, plane)
    if w > MAX_PREVIEW:
        img = part("map_maker.paint", "render")(world, plane=plane, winter=winter, width=MAX_PREVIEW)
    else:
        img = studio.render(world, plane, winter, w, h)
    cfg = world.config
    count = sum(p.passable for p in world.planes[plane].provinces)
    text = f"{cfg.players} players, {count} provinces, {len(world.thrones())} thrones. Made with the claudeminions map maker."
    return sharing.poster(world, img, plane, names, text)


def shrink(jpeg: bytes, width: int) -> bytes:
    from PIL import Image

    img = Image.open(io.BytesIO(jpeg))
    img.thumbnail((width, width))
    return encode(img, "JPEG")


# -- game files ------------------------------------------------------------------
def export(world: World, folder: Path) -> Path:
    """Write the map folder inside *folder* and return it."""
    return Path(part("dominions", "export")(world, Path(folder), render=studio.render).folder)


def export_zip(world: World) -> tuple[str, bytes]:
    with TemporaryDirectory(prefix="claudeminions-") as tmp:
        made = export(world, Path(tmp))
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=3) as z:
            for f in sorted(p for p in made.rglob("*") if p.is_file()):
                z.write(f, Path(made.name) / f.relative_to(made))
        return f"{made.name}.zip", buf.getvalue()


def user_errors() -> tuple[type[Exception], ...]:
    """Exceptions whose message is already written for the person using the app."""
    found = []
    for module, name in (("map_maker.make_map", "ForgeError"), ("dominions", "InstallError"), ("dominions", "ExportError")):
        try:
            found.append(part(module, name))
        except PartMissing:
            pass
    return tuple(found)


def lint(folder: Path) -> list[Any]:
    return list(part("dominions", "lint")(Path(folder)))


def install(world: World) -> Path:
    with TemporaryDirectory(prefix="claudeminions-") as tmp:
        return Path(part("dominions", "install_map")(export(world, Path(tmp))))


def game_info() -> dict:
    try:
        found = part("dominions", "find_install")()
    except PartMissing as exc:
        return {"found": False, "detail": str(exc)}
    return {"found": bool(found), "detail": f"Dominions 6 found at {found.folder}" if found else "Dominions 6 was not found on this PC."}


FIRST_STEPS = {
    "not_installed": ["Install Dominions 6 from Steam.", "Run this test again."],
    "licence": ["Start Dominions 6 once from Steam and close it again.", "Run this test again."],
    "needs_pretender": ["Start Dominions 6 and create a pretender god from its menu.",
                        "Pick any nation, make any god and save it. The test only plays a copy.", "Run this test again."],
}


def check_in_game(world: World, turns: int = 2, tick: Progress | None = None) -> dict:
    """Read the files back for mistakes, then have the real game host a few turns on them, windowless."""
    tick = tick or (lambda f, m: None)
    with TemporaryDirectory(prefix="claudeminions-") as tmp:
        tick(0.05, "Painting and writing the map")
        folder = export(world, Path(tmp))
        tick(0.6, "Reading the files back")
        issues = lint(folder)
        wrong = [i.text for i in issues if i.severity == "error"]
        if wrong:
            return {"ok": False, "stage": "lint", "message": "The map files have mistakes: " + "; ".join(wrong[:5]),
                    "steps": [], "warnings": [], "log": ""}
        tick(0.7, "Dominions 6 is playing the first turns, without its window")
        got = part("dominions", "check_in_game")(folder, turns=turns)
    return {"ok": bool(got.ok), "stage": got.stage_reached, "message": got.reason,
            "steps": FIRST_STEPS.get(got.stage_reached, []),
            "warnings": [i.text for i in issues] + list(got.warnings), "log": got.log[-4000:]}


def game_settings(world: World) -> dict:
    """What to enter when creating the game, so it adds no thrones of its own."""
    n = len(world.thrones())
    return {"thrones": n, "points": n // 2 + 1}
