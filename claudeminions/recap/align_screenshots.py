"""Line up in-game screenshots with one of our maps.

The game draws our own map image, so a screenshot is a scaled, shifted window onto it.
find() recovers the scale and shift; mosaic() pastes a turn's screenshots into one
steady picture; state() reads which provinces were visible and which were snowy.
"""
import json
import re
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

WORK = 463            # screenshots are matched at this width
BOX = (45, 275, 95, 375)   # y0 y1 x0 x1 of the part never covered by the game's panels
ZOOMS = (.21, .235, .24, .245)   # map px -> WORK px, the zoom levels the game uses
K = .62               # size of the rebuilt picture, relative to the map


class GameMap:
    def __init__(self, path):
        path = Path(path)
        text = path.read_text(encoding="utf8", errors="replace")
        self.art = np.array(Image.open(path.with_suffix(".tga")).convert("RGB"))
        winter = path.with_name(path.stem + "_winter.tga")
        self.winter = np.array(Image.open(winter).convert("RGB")) if winter.exists() else self.art
        h, w = self.art.shape[:2]
        self.ids = np.zeros((h, w), np.uint8)
        for x, y, n, p in re.findall(r"^#pb (\d+) (\d+) (\d+) (\d+)", text, re.M):
            self.ids[h - 1 - int(y), int(x):int(x) + int(n)] = int(p)
        self.names = {int(p): n for p, n in re.findall(r'^#landname (\d+) "(.*)"', text, re.M)}
        dots = np.argwhere((self.art == 255).all(2))
        self.centres = {int(self.ids[y, x]): (int(x), int(y)) for y, x in dots}


def _feature(a):
    a = a.astype(np.float32)
    return a[..., 2] - a[..., 0]     # blueness: survives snow, flags and dimming


def _match(big, small):
    """Normalised correlation of small at every wrapped position of big."""
    th, tw = small.shape
    small = small - small.mean()
    F = np.fft.rfft2(big)
    pad, one = np.zeros_like(big), np.zeros_like(big)
    pad[:th, :tw], one[:th, :tw] = small, 1
    inv = lambda spec: np.fft.irfft2(spec, big.shape)
    O = np.conj(np.fft.rfft2(one))
    mean = inv(F * O) / small.size
    var = inv(np.fft.rfft2(big * big) * O) / small.size - mean ** 2
    return inv(F * np.conj(np.fft.rfft2(pad))) / (small.size * small.std() * np.sqrt(np.maximum(var, 1)))


def find(shot, gmap, zooms=ZOOMS):
    """(score, zoom, x shift, y shift) of a screenshot; a score over .62 is a sure match."""
    im = shot.resize((WORK, int(shot.height * WORK / shot.width)), Image.BOX)
    y0, y1, x0, x1 = BOX
    small = _feature(np.array(im)[y0:y1, x0:x1])
    base = Image.fromarray((_feature(gmap.art) + _feature(gmap.winter)) / 2)
    best = None
    for z in zooms:
        w, h = int(gmap.art.shape[1] * z), int(gmap.art.shape[0] * z)
        big = np.array(base.resize((w, h), Image.BOX))
        big = np.tile(big, (-(-(h + small.shape[0]) // h), -(-(w + small.shape[1]) // w)))
        score = _match(big, small)[:h, :w]
        i = np.unravel_index(score.argmax(), score.shape)
        if best is None or score[i] > best[0]:
            best = (float(score[i]), z, int(i[1]) - x0, int(i[0]) - y0)
    return best


def mosaic(files, gmap, least=.62):
    """The map as the player saw it, in map orientation. Black where no screenshot looked."""
    H, W = int(gmap.art.shape[0] * K), int(gmap.art.shape[1] * K)
    out = np.zeros((H, W, 3), np.uint8)
    yy, xx = np.mgrid[0:H, 0:W]
    y0, y1, x0, x1 = BOX
    used = []
    for f in files:
        im = Image.open(f).convert("RGB")
        if abs(im.width / im.height - 1.6) > .02 or im.width < 550:
            continue
        if np.array(im.resize((WORK, 289)))[y0:y1, x0:x1].mean() < 62:
            continue                       # dimmed behind a dialog
        hit = find(im, gmap)
        if hit[0] > least:
            used.append((im.width, f, hit, im))
    for _, _, (_, z, ox, oy), im in sorted(used, key=lambda u: (u[0], str(u[1]))):
        a, k = np.array(im), im.width / WORK
        for ax in (-1, 0, 1):
            for ay in (-1, 0, 1):
                X = xx / K * z - ox + ax * gmap.art.shape[1] * z
                Y = yy / K * z - oy + ay * gmap.art.shape[0] * z
                ok = (X > x0 + 5) & (X < x1 + 1) & (Y > 24) & (Y < y1 - 5)
                out[ok] = a[np.clip((Y[ok] * k).astype(int), 0, a.shape[0] - 1),
                            np.clip((X[ok] * k).astype(int), 0, a.shape[1] - 1)]
    return Image.fromarray(out), len(used)


def label(pic, gmap):
    """A copy with province numbers, for reading flags by eye."""
    pic = pic.copy()
    d = ImageDraw.Draw(pic)
    for p, (x, y) in gmap.centres.items():
        d.text((x * K - 6, y * K + 12), str(p), fill="yellow", stroke_width=2, stroke_fill="black")
    return pic


def state(mosaics, gmap):
    """Per turn: provinces seen so far, and which of them were snowy."""
    H, W = int(gmap.art.shape[0] * K), int(gmap.art.shape[1] * K)
    small = lambda a: np.array(Image.fromarray(a).resize((W, H), Image.BOX)).astype(np.float32)
    art, winter = small(gmap.art), small(gmap.winter)
    ids = np.array(Image.fromarray(gmap.ids).resize((W, H), Image.NEAREST))
    seen, snowy, out = set(), {}, {}
    for t, pic in sorted(mosaics.items()):
        m = np.array(pic).astype(np.float32)
        for p in gmap.names:
            here = ids == p
            ok = here & (m.sum(2) > 6)
            if ok.sum() < .25 * here.sum() or not ok.any():
                continue
            a = np.median(np.abs(m[ok] - art[ok]).sum(1))
            b = np.median(np.abs(m[ok] - winter[ok]).sum(1))
            if min(a, b) < 75:
                seen.add(p)
            if p in seen and min(a, b) < 90:
                snowy[p] = bool(b < a)
        out[t] = {"seen": sorted(seen), "snow": sorted(p for p in seen if snowy.get(p))}
    return out


def _turn(job):
    t, files, map_path = job
    return t, mosaic(files, GameMap(map_path))


def rebuild(folder, map_path, turns, workers=6):
    """turns = {turn: [first image number, last]}. Writes maps/ and state.json into folder."""
    folder = Path(folder)
    gmap = GameMap(map_path)
    (folder / "maps").mkdir(exist_ok=True)
    pics = {int(f.name[:4]): f for f in (folder / "img").iterdir()}
    jobs = [(int(t), [pics[i] for i in range(a, b + 1) if i in pics], str(map_path)) for t, (a, b) in turns.items()]
    done = {}
    with ProcessPoolExecutor(workers) as pool:
        for t, (pic, n) in pool.map(_turn, jobs):
            done[t] = pic
            pic.save(folder / "maps" / f"t{t:02d}.png")
            label(pic, gmap).save(folder / "maps" / f"t{t:02d}_numbered.png")
            print(f"turn {t}: {n} screenshots placed")
    result = state(done, gmap)
    (folder / "state.json").write_text(json.dumps(result), encoding="utf8")
    return result
