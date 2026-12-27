"""Information drawn over a finished picture for the app: never part of the exported map."""
from __future__ import annotations

import colorsys
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from ..world.model import Border, World
from .image_tools import F, mix
from .scene import Scene

LAYERS = ("regions", "barriers", "provinces", "names", "thrones", "starts")
BARRIER = {Border.RIVER: (60, 170, 255), Border.BRIDGE: (90, 235, 220), Border.PASS: (255, 200, 60),
           Border.WALL: (235, 50, 50), Border.ROAD: (240, 225, 190)}


def player_colour(i: int) -> tuple[int, int, int]:
    """Distinct colour per player: golden-angle hues, alternating brightness."""
    r, g, b = colorsys.hsv_to_rgb((0.02 + i * 0.381966) % 1, 0.78 if i % 2 else 0.62, 0.92 if i % 3 else 0.78)
    return int(r * 250), int(g * 250), int(b * 250)


@lru_cache(maxsize=32)
def _font(px: int):
    for name in ("segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"):
        for path in (name, str(Path("C:/Windows/Fonts") / name)):
            try:
                return ImageFont.truetype(path, max(8, px))
            except OSError:
                pass
    return ImageFont.load_default()


def overlay(world: World, img: np.ndarray, layers=("regions", "starts", "thrones"), plane: int = 0) -> np.ndarray:
    """Copy of *img* with the named information layers drawn on it."""
    unknown = set(layers) - set(LAYERS)
    if unknown:
        raise ValueError(f"unknown overlay {sorted(unknown)}; choose from {', '.join(LAYERS)}")
    h, w = img.shape[:2]
    sc = Scene(world, plane, h, w)
    out, S = img.astype(F), sc.S
    if "regions" in layers:
        cols = np.array([player_colour(p.region) if p.region >= 0 else (128, 128, 128) for p in sc.provinces], F)
        solid = np.array([p.passable for p in sc.provinces])[sc.lab]
        out = mix(out, cols[sc.lab], F(0.34) * solid)
        reg = np.array([p.region for p in sc.provinces])[sc.lab]
        edge = (reg != np.roll(reg, 1, 0)) | (reg != np.roll(reg, 1, 1))
        out = mix(out, np.array([20, 16, 14], F), sc.line(sc.distance(edge & solid, 0.1), 5) * F(0.85))
    if "barriers" in layers:
        for kind, col in BARRIER.items():
            ks = [] if kind is Border.WALL and sc.cave else sc.pairs(kind)
            if ks:
                d = sc.roads if kind is Border.ROAD else sc.distance(sc.pair_mask(ks), 0.1)
                out = mix(out, np.array([15, 12, 10], F), sc.line(d, 9) * F(0.7))
                out = mix(out, np.array(col, F), sc.line(d, 5.5))
    pic = Image.fromarray(np.clip(out, 0, 253).astype(np.uint8))
    draw = ImageDraw.Draw(pic)

    def text(x, y, s, size):
        draw.text((x, y), s, font=_font(int(size * S)), fill=(250, 246, 235), anchor="mm",
                  stroke_width=max(1, int(S * 0.012)), stroke_fill=(15, 12, 10))

    for p in sc.provinces:
        if not p.passable:
            continue
        x, y = sc.site[p.index]
        if p.throne and "thrones" in layers:
            r = S * 0.15
            star = [(x + r * (1 if k % 2 == 0 else 0.45) * np.sin(k * np.pi / 5),
                     y - r * (1 if k % 2 == 0 else 0.45) * np.cos(k * np.pi / 5)) for k in range(10)]
            draw.polygon(star, fill=(248, 205, 70), outline=(30, 20, 5))
        if p.start is not None and "starts" in layers:
            r = S * 0.17
            draw.ellipse([x - r, y - r, x + r, y + r], fill=player_colour(p.start), outline=(250, 246, 235), width=max(1, int(S * 0.02)))
            text(x, y, str(p.start + 1), 0.17)
        if "provinces" in layers:
            text(x, y + S * 0.27, str(p.index + 1), 0.115)
        if "names" in layers and p.name:
            text(x, y - S * 0.27, p.name, 0.095)
    return np.minimum(np.asarray(pic), 253)
