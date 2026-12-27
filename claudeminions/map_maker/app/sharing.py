"""Things you send to friends: a one-line code for a world, and a poster of it."""
from __future__ import annotations

import base64
import binascii
import io
import json
import zlib
from functools import lru_cache
from pathlib import Path

import numpy as np

from ..world.config import ConfigError, MapConfig
from ..world.model import World

PREFIX = "PF1-"
MAX_TEXT = 64_000
MAX_POSTER = 9_500_000        # bytes; common chat upload limits start at 10 MB


# -- share codes -------------------------------------------------------------
def share_code(config: MapConfig) -> str:
    """Only what differs from the defaults, squeezed into one pasteable word."""
    plain = MapConfig().to_dict()
    diff = {k: v for k, v in config.to_dict().items() if v != plain[k]}
    raw = zlib.compress(json.dumps(diff, separators=(",", ":"), sort_keys=True).encode(), 9)
    return PREFIX + base64.urlsafe_b64encode(raw).decode().rstrip("=")


def read_settings(text: str) -> MapConfig:
    """Accept a share code or the full settings as JSON."""
    text = text.strip()
    if text.upper().startswith(PREFIX):
        body = "".join(text[len(PREFIX):].split())
        try:
            unzip = zlib.decompressobj()
            raw = unzip.decompress(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)), MAX_TEXT)
            if not unzip.eof:
                raise ValueError
            data = json.loads(raw)
        except (ValueError, binascii.Error, zlib.error):
            raise ConfigError("That share code is incomplete or mistyped. Copy the whole line again.") from None
    else:
        try:
            data = json.loads(text)
        except ValueError:
            raise ConfigError(f"That is neither a share code (they start with {PREFIX}) nor a full set of settings.") from None
    if not isinstance(data, dict):
        raise ConfigError("Those settings are not in the right shape.")
    return MapConfig.from_dict(data).validate()


# -- posters -------------------------------------------------------------------
INK, PAPER, DIM, GOLD = (11, 19, 18), (221, 231, 221), (157, 180, 170), (240, 185, 63)


@lru_cache(maxsize=64)
def _font(px: int, bold: bool = True):
    from PIL import ImageFont

    for name in (("palab.ttf", "georgiab.ttf") if bold else ("pala.ttf", "georgia.ttf")):
        for path in (str(Path("C:/Windows/Fonts") / name), name):
            try:
                return ImageFont.truetype(path, max(8, px))
            except OSError:
                pass
    return ImageFont.load_default(max(8, px))


HUES = ("338ced", "e76624", "00a888", "d28e05", "e24d8b", "0aac23", "9887ef", "eb6263")      # as in map.js


def player_rgb(i: int) -> tuple[int, int, int]:
    return tuple(bytes.fromhex(HUES[i % len(HUES)]))


def _shield(d, x, y, r, colour, text):
    d.polygon([(x - r, y - r), (x + r, y - r), (x + r, y + r * .2), (x + r * .6, y + r * .95), (x, y + r * 1.35),
               (x - r * .6, y + r * .95), (x - r, y + r * .2)], fill=colour, outline=INK, width=max(1, int(r / 7)))
    d.text((x, y), text, INK, _font(int(r * 1.3)), anchor="mm")


def _crown(d, x, y, r):
    d.polygon([(x - r, y + r * .7), (x - r * 1.1, y - r * .6), (x - r * .45, y), (x, y - r), (x + r * .45, y),
               (x + r * 1.1, y - r * .6), (x + r, y + r * .7)], fill=GOLD, outline=(42, 26, 5), width=max(1, int(r / 7)))


def _gate(d, x, y, r):
    r *= .8
    d.pieslice([x - r, y - r, x + r, y + r], 180, 360, fill=(13, 10, 18), outline=(203, 184, 232), width=max(1, int(r / 6)))
    d.rectangle([x - r, y, x + r, y + r * .7], fill=(13, 10, 18), outline=(203, 184, 232), width=max(1, int(r / 6)))


def _wrap(name: str, font, room: float) -> list[str]:
    words = name.split(" ")
    if len(words) < 2 or font.getlength(name) <= room:
        return [name]
    pairs = [(" ".join(words[:k]), " ".join(words[k:])) for k in range(1, len(words))]
    return list(min(pairs, key=lambda p: max(font.getlength(s) for s in p)))


def poster(world: World, painting: np.ndarray, plane: int = 0, names: bool = False, details: str = "") -> bytes:
    """The painting with markers, a title and a key, as a PNG small enough to post."""
    from PIL import Image, ImageDraw

    h, w = painting.shape[:2]
    band = max(110, int(w * 0.075))
    img = Image.new("RGB", (w, h + band), INK)
    img.paste(Image.fromarray(painting), (0, 0))
    d = ImageDraw.Draw(img)
    pl = world.planes[plane]
    part = pl.partition
    cell = part.spacing * h
    r = max(9, cell * 0.13)
    gates = {g.prov_a for g in world.gates if g.plane_a == plane} | {g.prov_b for g in world.gates if g.plane_b == plane}
    font = _font(int(max(12, cell * 0.115)))
    for p in pl.provinces:
        if not p.passable:
            continue
        x, y = p.x / part.aspect * w, p.y * h
        x, y = min(max(x, 2 * r), w - 2 * r), min(max(y, 2 * r), h - 2 * r)
        marked = True
        if p.start is not None:
            _shield(d, x, y, r, player_rgb(p.start), str(p.start + 1))
        elif p.throne:
            _crown(d, x, y, r)
        elif p.index in gates:
            _gate(d, x, y, r)
        else:
            marked = False
        if names and p.name:
            lines = _wrap(p.name, font, cell * 0.95)
            step = font.size * 1.02
            wide = max(font.getlength(s) for s in lines) / 2 + 4
            cx = min(max(x, wide), w - wide)
            top = y + (r * 1.6 + step * 0.6 if marked else -step * (len(lines) - 1) / 2)
            if top + step * len(lines) > h:
                top = y - (r * 1.5 if marked else 0) - step * (len(lines) - 0.5)
            for k, line in enumerate(lines):
                d.text((cx, top + k * step), line, (246, 238, 216), font, anchor="mm", stroke_width=max(2, font.size // 8), stroke_fill=INK)

    pad = int(band * 0.24)
    title = int(band * 0.40)
    head = world.name if plane == 0 else f"{world.name}: {pl.name}"
    items = [("shield", "Capital"), ("crown", "Throne")] + ([("gate", "Way to the other plane")] if gates else [])
    small = _font(int(band * 0.17), False)
    key_w = sum(small.getlength(t) + band * 0.62 for _, t in items)
    while title > 14 and _font(title).getlength(head) > w - 3 * pad - key_w:
        title -= 2
    d.text((pad, h + band * 0.36), head, PAPER, _font(title), anchor="lm")
    d.text((pad, h + band * 0.74), details, DIM, small, anchor="lm")
    x, y, s = w - pad - key_w + band * 0.3, h + band * 0.38, band * 0.13
    for kind, text in items:
        if kind == "shield":
            _shield(d, x, y, s, player_rgb(0), "1")
        elif kind == "crown":
            _crown(d, x, y, s)
        else:
            _gate(d, x, y, s)
        d.text((x + s * 1.7, y), text, PAPER, small, anchor="lm")
        x += small.getlength(text) + band * 0.62

    while True:
        buf = io.BytesIO()
        img.save(buf, "PNG", compress_level=6)
        size = buf.tell()
        if size <= MAX_POSTER or img.width < 900:
            return buf.getvalue()
        k = max(0.6, 0.97 * (MAX_POSTER / size) ** 0.5)
        img = img.resize((int(img.width * k), int(img.height * k)), Image.LANCZOS)
