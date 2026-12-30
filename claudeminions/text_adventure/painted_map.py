"""The map beside the story: the painted map, which province each pixel belongs to, and what this player knows of them."""
from __future__ import annotations

import io
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

from ..ai_wars.play import plane_files
from ..bot.questions import commander_skills, situation
from ..dominions import game_tables

WIDTH = 1000                # pixels of the picture sent to the browser


@dataclass
class Plane:
    title: str
    size: tuple[int, int]
    land: bytes             # the painting, a JPEG
    lands: bytes            # a PNG of the same size: a province's number is red + 256 * green
    middles: dict[int, tuple[int, int]]


@lru_cache(8)
def planes(folder: str, width: int = WIDTH) -> list[Plane]:
    """Every plane of a map, at most *width* pixels wide. The game numbers provinces through all planes, and its map files count rows from the bottom."""
    out, base = [], 0
    for i, file in enumerate(plane_files(Path(folder))):
        text = file.read_text("latin-1")
        w, h = map(int, re.search(r"^#mapsize (\d+) (\d+)", text, re.M).groups())
        ids = np.zeros(w * h, np.int32)
        runs = np.array([m.groups() for m in re.finditer(r"^#pb (\d+) (\d+) (\d+) (\d+)", text, re.M)], int).reshape(-1, 4)
        for x, y, n, p in runs:
            ids[y * w + x:y * w + x + n] = p
        ids = ids.reshape(h, w)[::-1]
        count = max([int(n) for n in re.findall(r"^#terrain (\d+)", text, re.M)] or [0])
        size = min(width, w), round(h * min(width, w) / w)
        small = np.asarray(Image.fromarray(ids).resize(size, Image.Resampling.NEAREST))
        middles = {}
        for p, box in enumerate(ndimage.find_objects(small, max_label=count), 1):
            if box is None:
                continue
            deep = ndimage.distance_transform_edt(np.pad(small[box] == p, 1))        # the point furthest from its border
            y, x = np.unravel_index(int(deep.argmax()), deep.shape)
            middles[base + p] = int(box[1].start + x - 1), int(box[0].start + y - 1)
        known = np.where(small > 0, small + base, 0)
        code = np.dstack([known % 256, known // 256, np.zeros_like(known)]).astype(np.uint8)
        painting, land, lands = file.parent / re.search(r"^#imagefile (\S+)", text, re.M)[1], io.BytesIO(), io.BytesIO()
        with Image.open(painting) as picture:
            picture.convert("RGB").resize(size, Image.Resampling.LANCZOS).save(land, "JPEG", quality=88)
        Image.fromarray(code).save(lands, "PNG")
        out.append(Plane("The world" if i == 0 else f"Realm {i}", size, land.getvalue(), lands.getvalue(), middles))
        base += count
    return out


def known(view, folder: Path, aim: int = 0) -> dict:
    """What to draw for this player, and nothing they could not know."""
    f, me = view.orders, view.orders.nation
    men: dict[int, int] = {}
    for team in commander_skills.armies(view, 1):
        men[team[0].unit.province] = sum(len(f.army(c)) for c in team)
    lands = {}
    for n, now in view.reports.items():
        row: dict = {}
        if now.holder is not None:
            row["who"] = now.holder
        if n in men:
            row["men"] = men[n]
        if now.scouted and n not in view.mine:
            row["seen"] = now.scouted.units
            row["sorts"] = [game_tables.kind(k).name for k in now.scouted.kinds]
        for key in ("throne", "fort"):
            if getattr(now, key):
                row[key] = True
        if now.building:
            row["building"] = now.months or 1
        if n == view.home:
            row["home"] = True
        if row:
            lands[n] = {"name": view.names.get(n) or f"Province {n}", "near": any(m in view.mine for m in view.near(n)), **row}
    holders = {row["who"] for row in lands.values() if row.get("who", 0) > 4}
    return {"key": Path(folder).name, "me": me, "aim": aim, "lands": lands,
            "names": {n: situation.nation_name(n) for n in sorted({me, *holders})},
            "planes": [{"title": p.title, "size": p.size, "middles": p.middles} for p in planes(str(folder))]}
