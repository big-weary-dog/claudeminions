"""The one place where the app and the command line touch the rest of the forge.

Every call into generation, painting, scoring and export goes through here, so a
missing or broken part turns into one readable sentence instead of a traceback.
"""
from __future__ import annotations

import importlib
import io
import random
import re
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Callable

import numpy as np

from ..core import economy
from ..core.config import ConfigError, MapConfig, schema
from ..core.model import World
from ..core.registry import load_plugins

Progress = Callable[[float, str], None]


class PartMissing(RuntimeError):
    """A piece of the forge is not installed or failed to import."""


def part(module: str, attr: str) -> Any:
    try:
        return getattr(importlib.import_module(f"pforge.{module}"), attr)
    except (ImportError, AttributeError) as exc:
        raise PartMissing(f"This copy of the forge cannot do that: pforge.{module}.{attr} is unavailable ({exc}).") from exc


_loaded: list[str] | None = None


def boot() -> list[str]:
    """Register built-ins and plugins once. Returns plugin names."""
    global _loaded
    if _loaded is None:
        part("bootstrap", "bootstrap")()
        _loaded = load_plugins(part("bootstrap", "PLUGIN_DIR"))      # already imported, so this only lists them
    return _loaded


# -- forging -----------------------------------------------------------------
def forge(config: MapConfig, progress: Progress | None = None) -> World:
    boot()
    return part("pipeline", "forge")(config, progress or (lambda f, m: None))


def report(world: World) -> dict:
    if world.scores is None:
        world.scores = part("evaluate", "evaluate")(world)
    return world.scores.to_dict()


# Options that change how long you wait or what the files are called, not the world.
NOT_SURPRISING = {"name", "nations", "options", "candidates", "province_px", "winter", "borders", "fairness", "players",
                  "provinces_per_player", "team_size", "seed", "thrones"}


def surprise(config: MapConfig, locked: set[str], rng: random.Random | None = None) -> MapConfig:
    """Roll every unlocked world option, staying inside tasteful ranges. Always valid."""
    boot()
    rng = rng or random.Random()
    base = config.to_dict()
    taste = {"water": (0.05, 0.5), "mountains": (0.4, 1.8), "rivers": (0.4, 1.8), "roads": (0.0, 1.0),
             "aspect": (1.3, 1.9), "underworld_size": (0.25, 0.5), "cap_ring": (5, 6),
             "water_players": (0, max(0, config.players // 4)), "cave_players": (0, max(0, config.players // 5))}
    for _ in range(200):
        new = dict(base)
        for item in schema():
            key = item["key"]
            if key in locked or key in NOT_SURPRISING:
                continue
            if item.get("choices"):
                names = [c["name"] for c in item["choices"]]
                new[key] = "none" if key == "symmetry" and rng.random() < 0.8 else rng.choice(names)
            elif item["type"] == "bool":
                new[key] = rng.random() < 0.4
            elif item["type"] in ("int", "float") and "min" in item and "max" in item:
                lo, hi = taste.get(key, (item["min"], item["max"]))
                if key == "water" and rng.random() < 0.6:
                    new[key] = -1.0
                elif item["type"] == "int":
                    new[key] = rng.randint(int(lo), int(hi))
                else:
                    step = item.get("step", 0.1)
                    new[key] = round(round(rng.uniform(lo, hi) / step) * step, 4)
        if new["wrap"] == "none" and "wrap" not in locked and rng.random() < 0.7:
            new["wrap"] = "both"       # corners make unfair starts, so keep them rare
        if not new["underworld"] and "cave_players" not in locked:
            new["cave_players"] = 0
        if new["water_players"] and "water" not in locked and 0 <= new["water"] < 0.2:
            new["water"] = -1.0
        if "seed" not in locked:
            new["seed"] = rng.randrange(1, 2**31 - 1)
        try:
            return MapConfig.from_dict(new).validate()
        except ConfigError:
            continue
    raise ConfigError("The locked options contradict each other, so nothing could be rolled. Unlock one and try again.")


# -- describing worlds ---------------------------------------------------------
def nation_name(config: MapConfig, player: int | None) -> str:
    if player is None or not config.nations or player >= len(config.nations):
        return ""
    nat = economy.nations().get(int(config.nations[player]))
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
            "name": plane.name, "cave": plane.is_cave, "aspect": part_.aspect,
            "wrap_x": part_.wrap_x, "wrap_y": part_.wrap_y,
            "borders": [[a, b, k.value] for (a, b), k in sorted(plane.borders.items())],
            "provinces": [{
                "i": p.index, "x": round(p.x, 5), "y": round(p.y, 5), "name": p.name or f"Province {p.index + 1}",
                "terrain": p.terrain.value, "size": p.size, "water": p.is_water, "fresh": p.fresh_water,
                "warmer": bool(p.warmer), "colder": bool(p.colder), "many_sites": bool(p.many_sites),
                "throne": p.throne, "start": p.start, "region": p.region, "wall": not p.passable,
                "gold": round(economy.gold(p), 2), "resources": round(economy.resources(p), 2),
                "gates": gates.get((pi, p.index), []),
            } for p in plane.provinces],
        })
    return {"name": world.name, "description": world.description, "notes": list(world.notes),
            "config": world.config.to_dict(), "planes": planes,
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


def picture(world: World, plane: int, season: str, max_width: int) -> bytes:
    """The painting without borders, shrunk to at most *max_width* pixels across."""
    size = part("render", "image_size")(world, plane)
    scale = min(1.0, max_width / size[0])
    image = part("render", "render")(world, plane, season=season, scale=scale, borders=False)
    return encode(image, "JPEG")


# -- game files ------------------------------------------------------------------
def safe_name(name: str) -> str:
    """Dominions wants plain letters: no spaces, digits or accents."""
    return re.sub(r"[^A-Za-z_]", "", name.replace(" ", "_").replace("-", "_"))[:40].strip("_") or "Pantokrator_Map"


def export(world: World, folder: Path) -> Path:
    """Write the map folder inside *folder* and return it."""
    return Path(part("dominions", "export")(world, Path(folder)))


def export_zip(world: World) -> tuple[str, bytes]:
    with TemporaryDirectory(prefix="pforge") as tmp:
        made = export(world, Path(tmp))
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=3) as z:
            for f in sorted(p for p in made.rglob("*") if p.is_file()):
                z.write(f, Path(made.name) / f.relative_to(made))
        return f"{made.name}.zip", buf.getvalue()


def lint(folder: Path) -> list[Any]:
    return list(part("dominions", "lint")(Path(folder)))


def install(world: World) -> Path:
    with TemporaryDirectory(prefix="pforge") as tmp:
        return Path(part("dominions.install", "install_map")(export(world, Path(tmp))))


def game_info() -> dict:
    try:
        found = part("dominions.install", "find_install")()
    except PartMissing as exc:
        return {"found": False, "detail": str(exc)}
    return {"found": bool(found), "detail": str(found) if found else "Dominions 6 was not found on this PC."}


def check_in_game(world: World) -> dict:
    with TemporaryDirectory(prefix="pforge") as tmp:
        res = part("dominions.game", "check_in_game")(export(world, Path(tmp)))
    return res if isinstance(res, dict) else getattr(res, "__dict__", {"detail": str(res)})
