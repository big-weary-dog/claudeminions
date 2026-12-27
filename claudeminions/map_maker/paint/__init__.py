"""Painting worlds. ``render(world)`` gives the finished picture of one plane."""
from __future__ import annotations

import numpy as np

from ..world.model import World
from .overlay import LAYERS as OVERLAYS, overlay
from .scene import Scene
from .styles import Style, make

MAX_WIDTH, MIN_SIDE = 4000, 256


def image_size(world: World, plane: int = 0) -> tuple[int, int]:
    """(height, width) of the finished image, from the detail setting."""
    part = world.planes[plane].partition
    h = max(MIN_SIDE, world.config.province_px / part.spacing)
    h = min(h, MAX_WIDTH / part.aspect)
    h = int(round(h / 2)) * 2
    return h, int(round(h * part.aspect / 2)) * 2


def render(world: World, plane: int = 0, winter: bool = False, width: int | None = None, height: int | None = None,
           style: str | Style | None = None) -> np.ndarray:
    """Paint a plane as a top-down uint8 RGB image that never contains pure white."""
    aspect = world.planes[plane].partition.aspect
    if width is None and height is None:
        h, w = image_size(world, plane)
    elif width is None:
        h, w = int(height), int(round(height * aspect))
    else:
        h, w = int(height or round(width / aspect)), int(width)
    painter = style if isinstance(style, Style) else make(style or world.config.style)
    scene = Scene(world, plane, h, w, winter, sculpt=painter.sculpt)
    scene.warm()
    img = painter.paint(scene)
    return np.clip(np.nan_to_num(img) * 255 + 0.5, 0, 253).astype(np.uint8)


__all__ = ["render", "overlay", "image_size", "OVERLAYS", "Style", "Scene"]
