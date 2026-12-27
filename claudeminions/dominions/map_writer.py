"""Write a World as a folder the game can load."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import numpy as np
from scipy import ndimage

from ..map_maker.world.land_value import gold, nations as nation_table
from ..map_maker.world.model import Border, Terrain as T, World
from . import constants as K

RenderFn = Callable[..., np.ndarray]

FLAT = {
    T.PLAINS: (150, 170, 95), T.FARM: (200, 185, 95), T.FOREST: (70, 110, 60), T.HIGHLAND: (150, 130, 100),
    T.MOUNTAIN: (125, 120, 118), T.SWAMP: (90, 105, 80), T.WASTE: (200, 170, 120), T.SEA: (70, 115, 165),
    T.DEEP: (35, 65, 115), T.KELP: (60, 125, 130), T.GORGE: (55, 90, 150), T.CAVE: (110, 95, 90),
    T.CAVE_FOREST: (85, 105, 95), T.CAVE_HIGHLAND: (125, 110, 95), T.CAVE_SWAMP: (80, 95, 100),
    T.CAVE_WASTE: (140, 105, 80), T.CAVE_WALL: (38, 33, 36),
}


class ExportError(RuntimeError):
    pass


@dataclass
class ExportResult:
    name: str
    folder: Path
    map_path: Path
    files: list[Path] = field(default_factory=list)
    numbers: list[list[int]] = field(default_factory=list)   # [plane][province index] -> number in the .map file


def ascii_text(s: str) -> str:
    folded = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", folded.replace('"', "'")).strip()


def file_name(title: str) -> str:
    """The game rejects spaces and special characters in map file names."""
    name = re.sub(r"[^A-Za-z0-9]+", "_", ascii_text(title).replace("'", "")).strip("_")
    name = re.sub(r"_plane(\d+)", r"_realm\1", name, flags=re.I)
    return name[:48].strip("_") or "Forged_World"


def image_size(world: World, plane: int) -> tuple[int, int]:
    """(height, width) giving provinces about config.province_px across."""
    part = world.planes[plane].partition
    h = max(K.MIN_IMAGE, int(round(world.config.province_px / part.spacing / 2)) * 2)
    w = max(K.MIN_IMAGE, int(round(h * part.aspect / 2)) * 2)
    return h, w


def capital_pixels(labels: np.ndarray, count: int) -> list[tuple[int, int]]:
    """(row, col) of the roomiest spot in every province: where the game puts its marker."""
    edge = np.ones(labels.shape, bool)
    mid = labels[1:-1, 1:-1]
    edge[1:-1, 1:-1] = ((mid != labels[:-2, 1:-1]) | (mid != labels[2:, 1:-1])
                        | (mid != labels[1:-1, :-2]) | (mid != labels[1:-1, 2:]))
    room = ndimage.distance_transform_edt(~edge)
    missing = np.setdiff1d(np.arange(count), labels)
    if missing.size:
        raise ExportError(f"provinces {missing.tolist()} own no pixels at this image size; raise the detail setting")
    return [(int(r), int(c)) for r, c in ndimage.maximum_position(room, labels, np.arange(count))]


def number_provinces(pixels: list[tuple[int, int]], height: int) -> list[int]:
    """The game counts white pixels from the bottom row up, left to right, starting at 1."""
    order = sorted(range(len(pixels)), key=lambda i: (height - 1 - pixels[i][0], pixels[i][1]))
    out = [0] * len(pixels)
    for number, i in enumerate(order, 1):
        out[i] = number
    return out


def write_tga(path: Path, rgb: np.ndarray) -> None:
    """Uncompressed 24-bit TGA, bottom row first (descriptor 0)."""
    h, w, _ = rgb.shape
    head = bytearray(18)
    head[2] = 2
    head[12:14], head[14:16] = w.to_bytes(2, "little"), h.to_bytes(2, "little")
    head[16] = 24
    with open(path, "wb") as f:
        f.write(head)
        f.write(np.ascontiguousarray(rgb[::-1, :, ::-1], np.uint8).tobytes())


def stamp(rgb: np.ndarray, pixels: list[tuple[int, int]]) -> np.ndarray:
    """Make the province pixels the only pure white in the image."""
    out = np.array(rgb, np.uint8, copy=True)
    out[(out == 255).all(-1)] = 253
    r, c = np.array(pixels).T
    out[r, c] = 255
    return out


def flat_render(world: World, plane: int = 0, winter: bool = False, width: int | None = None,
                height: int | None = None) -> np.ndarray:
    """Plain colours, used when no painter is supplied."""
    pl = world.planes[plane]
    if height is None or width is None:
        height, width = image_size(world, plane)
    lut = np.array([FLAT[p.terrain] for p in pl.provinces], np.uint8)
    if winter:
        lut = (lut * 0.45 + 130).astype(np.uint8)
    return lut[pl.partition.rasterise(height, width)]


def province_mask(p, near_capital: bool, underground: bool = False) -> int:
    m = K.TERRAIN_MASK[p.terrain] | (K.UNDERGROUND if underground else 0)
    if p.terrain is T.CAVE_WALL:
        return m | K.UNDERGROUND
    m |= {-1: K.SMALL, 0: 0, 1: K.LARGE}[p.size]
    if p.fresh_water and not p.is_water:
        m |= K.FRESH_WATER
    if "mountainous" in p.tags and not underground and not p.is_water:
        m |= K.MOUNTAINS
    if p.warmer:
        m |= K.WARMER
    elif p.colder:
        m |= K.COLDER
    if p.many_sites:
        m |= K.MANY_SITES
    if p.throne:
        m |= K.GOOD_THRONE | K.NO_START
    elif near_capital:
        m |= K.BAD_THRONE
    if p.start is not None:
        m |= K.GOOD_START
    elif p.no_start:
        m |= K.NO_START
    return m


def province_orders(plane, num: list[int]) -> list[str]:
    """Guardians, known sites, people and battlefield colours, for provinces that ask for any of it."""
    out: list[str] = []
    looks = plane.realm["colours"] if plane.realm else None
    rgb = lambda c: " ".join(str(int(c[i:i + 2], 16)) for i in (0, 2, 4))
    for p in sorted(plane.provinces, key=lambda p: num[p.index]):
        if not p.passable or p.start is not None or not (plane.realm or p.garrison or p.sites):
            continue
        # #land also sends away the independents the game would have rolled.
        out.append(f"#{'land' if plane.realm or p.garrison else 'setland'} {num[p.index]}")
        if p.wealth != 1:
            out.append(f"#population {min(K.MOST_PEOPLE, int(round(K.PLAINS_PEOPLE * gold(p) / 100) * 100))}")
        out += [f"#knownfeature {site}" for site, _, _ in p.sites]
        if looks:
            out += [f"#groundcol {rgb(looks['ground'][0])}", f"#rockcol {rgb(looks['ridge'])}", f"#fogcol {rgb(looks['gulf'][1])}"]
        for squad in p.garrison:
            out.append(f"#commander {squad.leader}")
            if squad.name:
                out.append(f'#comname "{ascii_text(squad.name)}"')
            out += [f"#units {count} {unit}" for unit, _, count in squad.units]
    return ["", "-- Guardians and treasure", *out] if out else []


def pixel_runs(numbers: np.ndarray) -> np.ndarray:
    """(x, y from bottom, length, province) for every horizontal run."""
    up = numbers[::-1]
    h, w = up.shape
    first = np.ones((h, w), bool)
    first[:, 1:] = up[:, 1:] != up[:, :-1]
    y, x = np.nonzero(first)
    length = np.diff(np.append(y * w + x, h * w))
    return np.stack([x, y, length, up[y, x]], 1)


def map_text(world: World, pi: int, base: str, size: tuple[int, int], numbers: list[list[int]],
             labels: np.ndarray, image: str) -> str:
    plane, cfg = world.planes[pi], world.config
    num = numbers[pi]
    h, w = size
    out = [K.SIGNATURE, f"-- seed {cfg.seed}, theme {cfg.theme}, landform {cfg.landform}", "",
           f"#dom2title {ascii_text(world.name) or base}", f"#imagefile {image}", f"#mapsize {w} {h}",
           f"#domversion {K.DOM_VERSION}"]
    part = plane.partition
    wrap = "#wraparound" if part.wrap_x and part.wrap_y else "#hwraparound" if part.wrap_x else ""
    if wrap:
        out.append(wrap)
    # We supply (or deliberately omit) the underworld, so stop the game adding a random one.
    out += ["#nodeepcaves", "#nodeepchoice", "#maptextcol 0.15 0.08 0.04 1.0", "#mapdomcol 255 235 150 36"]
    if pi:
        out.append(f"#planename {ascii_text(plane.name)}")
    text = ascii_text(world.description) or f"A world for {cfg.players} players."
    out += [f'#description "{text}"', "", "-- Provinces"]
    near = {j for p in plane.provinces if p.start is not None for j in plane.neighbours(p.index)}
    for p in sorted(plane.provinces, key=lambda p: num[p.index]):
        if p.name and p.passable:
            out.append(f'#landname {num[p.index]} "{ascii_text(p.name)}"')
        out.append(f"#terrain {num[p.index]} {province_mask(p, p.index in near, plane.is_cave)}")
    out += ["", "-- Neighbours"]
    spec_of = {**K.BORDER_SPEC, Border.WALL: K.ROCK_SPEC} if plane.is_cave or plane.realm else K.BORDER_SPEC
    for a, b, spec in sorted((*sorted((num[a], num[b])), spec_of[kind]) for (a, b), kind in plane.borders.items()):
        out.append(f"#neighbour {a} {b}")
        if spec:
            out.append(f"#neighbourspec {a} {b} {spec}")
    gates = [(num[p], n) for n, g in enumerate(world.gates, 1)
             for q, p in ((g.plane_a, g.prov_a), (g.plane_b, g.prov_b)) if q == pi]
    if gates:
        out += ["", "-- Gates"] + [f"#gate {p} {n}" for p, n in gates]
    if pi == 0:
        out += ["", "-- Starts"]
        offset = np.cumsum([0] + [len(p.provinces) for p in world.planes])
        ids = nation_table()
        for player, (spi, prov) in enumerate(world.starts()):
            number = int(offset[spi]) + numbers[spi][prov]
            out.append(f"#start {number}")
            if cfg.team_size > 1:
                out.append(f"#teamstart {number} {player // cfg.team_size}")
            if cfg.nations:
                label = ids.get(int(cfg.nations[player]), {}).get("name", "")
                if label:
                    out.append(f"-- {ascii_text(label)}")
                out.append(f"#specstart {int(cfg.nations[player])} {number}")
    out += province_orders(plane, num)
    out += ["", "-- Province areas"]
    runs = pixel_runs(np.array(num, np.int64)[labels])
    out += [f"#pb {x} {y} {n} {p}" for x, y, n, p in runs.tolist()]
    return "\n".join(out) + "\n"


def claim_folder(folder: Path, base: str) -> None:
    """Create the folder, or clear our own previous export. Never touches anyone else's map."""
    if not folder.exists():
        folder.mkdir(parents=True)
        return
    main = folder / f"{base}.map"
    if not main.exists():
        if any(folder.iterdir()):
            raise ExportError(f"{folder} already exists and holds other files; choose another map name")
        return
    if not main.read_text("latin-1")[:200].startswith(K.SIGNATURE):
        raise ExportError(f"{folder} holds a map this tool did not make; choose another map name")
    ours = re.compile(rf"{re.escape(base)}(_plane\d+)?(_winter)?\.(map|tga)")
    for f in folder.iterdir():
        if f.is_file() and ours.fullmatch(f.name):
            f.unlink()


def export(world: World, out_dir: str | Path, render: RenderFn | None = None, winter: bool | None = None,
           name: str | None = None) -> ExportResult:
    """Write ``out_dir/<name>/<name>.map`` with its images and extra planes."""
    if len(world.planes) > K.MAX_PLANES:
        raise ExportError(f"the game allows at most {K.MAX_PLANES} planes")
    render = render or flat_render
    winter = world.config.winter if winter is None else winter
    base = file_name(name or world.name)
    folder = Path(out_dir) / base
    # Do everything that can fail before touching an earlier export.
    sizes, labels, pixels, numbers = [], [], [], []
    for pi, plane in enumerate(world.planes):
        h, w = image_size(world, pi)
        lab = plane.partition.rasterise(h, w)
        px = capital_pixels(lab, len(plane.provinces))
        sizes.append((h, w))
        labels.append(lab)
        pixels.append(px)
        numbers.append(number_provinces(px, h))
    images = {}
    for pi, (h, w) in enumerate(sizes):
        for snow in (False, True) if winter and not (world.planes[pi].is_cave or world.planes[pi].realm) else (False,):
            img = np.asarray(render(world, plane=pi, winter=snow, width=w, height=h))
            if img.shape != (h, w, 3):
                raise ExportError(f"painter returned {img.shape}, expected {(h, w, 3)}")
            images[pi, snow] = img

    claim_folder(folder, base)
    result = ExportResult(base, folder, folder / f"{base}.map", numbers=numbers)
    for (pi, snow), img in images.items():
        stem = base + (f"_plane{pi + 1}" if pi else "")
        path = folder / f"{stem}{'_winter' if snow else ''}.tga"
        write_tga(path, stamp(img, pixels[pi]))
        result.files.append(path)
    for pi in range(len(world.planes)):
        stem = base + (f"_plane{pi + 1}" if pi else "")
        path = folder / f"{stem}.map"
        path.write_text(map_text(world, pi, base, sizes[pi], numbers, labels[pi], f"{stem}.tga"),
                        encoding="ascii", newline="\n")
        result.files.append(path)
    return result
