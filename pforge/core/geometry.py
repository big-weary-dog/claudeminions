"""Turning province sites into province shapes, and shapes into adjacency.

A :class:`Partition` is a weighted Voronoi diagram seen through a noise warp.
It is a continuous function, so it can be rasterised small (for logic) or at
full size (for the real image) with the same borders.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy import ndimage
from scipy.spatial import cKDTree

from .field import Field, pixel_coords

LOGIC_PX_PER_PROVINCE = 26


@dataclass
class Partition:
    sites: np.ndarray            # (n, 2) world coordinates
    weights: np.ndarray          # (n,) additive weights on squared distance
    warp_x: Field
    warp_y: Field
    aspect: float
    wrap_x: bool = True
    wrap_y: bool = True
    twin: bool = False           # second half of sites mirrors the first under a half turn
    pull: np.ndarray | None = None   # (n,) multipliers on squared distance; unequal pulls bend borders into arcs
    _master: np.ndarray | None = field(default=None, repr=False, compare=False)

    @property
    def count(self) -> int:
        return len(self.sites)

    @property
    def spacing(self) -> float:
        return float(np.sqrt(self.aspect / max(1, self.count)))

    def delta(self, a, b) -> np.ndarray:
        """Shortest vector from a to b respecting wraparound."""
        d = np.asarray(b, float) - np.asarray(a, float)
        if self.wrap_x:
            d[..., 0] -= self.aspect * np.round(d[..., 0] / self.aspect)
        if self.wrap_y:
            d[..., 1] -= np.round(d[..., 1])
        return d

    def distance(self, a, b) -> np.ndarray:
        return np.hypot(*np.moveaxis(self.delta(a, b), -1, 0))

    def logic_shape(self) -> tuple[int, int]:
        h = int(np.ceil(LOGIC_PX_PER_PROVINCE / self.spacing))
        h += h % 2
        w = int(round(h * self.aspect))
        return h, w + w % 2

    def rasterise(self, h: int, w: int) -> np.ndarray:
        """Label image (int32, 0-based province index), each province in one piece.

        Where a province pinches to a hairline, the pixel size would decide which half
        it keeps. So that question is settled once, at logic size, and every other size
        follows: a pixel only counts for a province that owns the ground there.
        """
        if self._master is None:
            raw = self._raw(*self.logic_shape())
            solid = tidy(raw, self.count, self.wrap_x, self.wrap_y, firm=True)
            self._master = self._finish(solid)
        if (h, w) == self._master.shape:
            return self._master.copy()
        raw = self._raw(h, w)
        return self._finish(tidy(raw, self.count, self.wrap_x, self.wrap_y, valid=self._agrees(raw)))

    def _agrees(self, raw: np.ndarray) -> np.ndarray:
        m, (h, w) = self._master, raw.shape
        r = np.minimum(((np.arange(h) + 0.5) * m.shape[0] / h).astype(int), m.shape[0] - 1)
        c = np.minimum(((np.arange(w) + 0.5) * m.shape[1] / w).astype(int), m.shape[1] - 1)
        ok = m[np.ix_(r, c)] == raw
        y, x = np.nonzero(~ok)
        want, hit = raw[y, x], np.zeros(len(y), bool)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                a, b = r[y] + dy, c[x] + dx
                a = a % m.shape[0] if self.wrap_y else np.clip(a, 0, m.shape[0] - 1)
                b = b % m.shape[1] if self.wrap_x else np.clip(b, 0, m.shape[1] - 1)
                hit |= m[a, b] == want
        ok[y[hit], x[hit]] = True
        return ok

    def _finish(self, labels: np.ndarray) -> np.ndarray:
        labels = tidy(labels, self.count, self.wrap_x, self.wrap_y)
        return self._mirror(labels) if self.twin else labels

    def _raw(self, h: int, w: int) -> np.ndarray:
        x, y = pixel_coords(h, w, self.aspect)
        qx = x + self.warp_x.at(x, y)
        qy = y + self.warp_y.at(x, y)
        box = [self.aspect if self.wrap_x else 0.0, 1.0 if self.wrap_y else 0.0]
        sites = self.sites.astype(float).copy()
        q = np.stack([qx.ravel(), qy.ravel()], 1).astype(float)
        for ax in (0, 1):
            if box[ax]:
                sites[:, ax] = _wrap(sites[:, ax], box[ax])
                q[:, ax] = _wrap(q[:, ax], box[ax])
        k = min(7, self.count)
        dist, idx = cKDTree(sites, boxsize=box).query(q, k=k, workers=-1)
        if k == 1:
            return np.zeros((h, w), np.int32)
        d2 = dist**2 if self.pull is None else dist**2 * self.pull[idx]
        best = np.argmin(d2 - self.weights[idx], axis=1)
        return idx[np.arange(len(idx)), best].astype(np.int32).reshape(h, w)

    def _mirror(self, labels: np.ndarray) -> np.ndarray:
        # Two pixels swapped by the half turn must belong to twinned provinces.
        # Whichever of the pair comes first in scan order decides for both.
        half = self.count // 2
        h, w = labels.shape
        flat = labels.ravel().copy()
        n = h * w // 2
        flat[h * w - n:] = (flat[:n][::-1] + half) % self.count
        return tidy(flat.reshape(h, w), self.count, self.wrap_x, self.wrap_y)


def _wrap(v: np.ndarray, period: float) -> np.ndarray:
    v = np.mod(v, period)
    return np.where(v >= period, 0.0, v)


def components(mask: np.ndarray, wrap_x: bool, wrap_y: bool) -> tuple[np.ndarray, int]:
    """4-connected components, joined across wrapped edges. Labels are 1..n."""
    lab, n = ndimage.label(mask)
    if n < 2 or not (wrap_x or wrap_y):
        return lab, n
    parent = np.arange(n + 1)

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    seams = []
    if wrap_x:
        seams.append((lab[:, 0], lab[:, -1]))
    if wrap_y:
        seams.append((lab[0], lab[-1]))
    for a, b in seams:
        for i, j in set(zip(a.tolist(), b.tolist())):
            if i and j:
                parent[find(i)] = find(j)
    roots = np.array([find(i) for i in range(n + 1)])
    uniq, inv = np.unique(roots, return_inverse=True)
    return inv.reshape(-1)[lab], len(uniq) - 1


def tidy(labels: np.ndarray, count: int, wrap_x: bool, wrap_y: bool, valid: np.ndarray | None = None,
         firm: bool = False) -> np.ndarray:
    """Keep only each province's largest piece; hand stray specks to whoever surrounds them.

    Pixels outside *valid* never count. With *firm*, pieces joined only by a neck a
    pixel or two wide count as separate.
    """
    h, w = labels.shape
    pad = 2
    keep = np.zeros((h, w), bool)
    inner = None
    if firm:
        inner = np.ones((h, w), bool)
        for ax, wrap in ((0, wrap_y), (1, wrap_x)):
            for step in (1, -1):
                same = labels == np.roll(labels, step, ax)
                if not wrap:
                    same[(0 if step == 1 else -1,) if ax == 0 else (slice(None), 0 if step == 1 else -1)] = True
                inner &= same
    objs = ndimage.find_objects(labels + 1, max_label=count)
    for i, sl in enumerate(objs):
        if sl is None:
            continue
        full = (sl[0].stop - sl[0].start == h and wrap_y) or (sl[1].stop - sl[1].start == w and wrap_x)
        if full:
            sl = (slice(0, h), slice(0, w))
        mask = labels[sl] == i
        if valid is not None:
            mask &= valid[sl]
        core = mask & inner[sl] if firm else mask
        lab, n = components(core, wrap_x and full, wrap_y and full)
        if firm and n > 1:
            sizes = np.bincount(lab.ravel())
            sizes[0] = 0
            mask = ndimage.binary_dilation(lab == sizes.argmax(), iterations=2, mask=mask)
        elif n > 1:
            sizes = np.bincount(lab.ravel())
            sizes[0] = 0
            mask = lab == sizes.argmax()
        keep[sl] |= mask
    if keep.all() or not keep.any():
        return labels
    # nearest kept pixel, looking across wrapped edges
    py, px = (h // pad if wrap_y else 0), (w // pad if wrap_x else 0)
    big_keep = np.pad(keep, ((py, py), (px, px)), mode="wrap") if (py or px) else keep
    big_lab = np.pad(labels, ((py, py), (px, px)), mode="wrap") if (py or px) else labels
    iy, ix = ndimage.distance_transform_edt(~big_keep, return_distances=False, return_indices=True)
    filled = big_lab[iy, ix]
    return filled[py:py + h, px:px + w].astype(np.int32)


def contacts(labels: np.ndarray, wrap_x: bool, wrap_y: bool) -> dict[tuple[int, int], int]:
    """Pairs of touching provinces and the length of their shared border in pixels."""
    pairs = [np.stack([labels[:, :-1].ravel(), labels[:, 1:].ravel()]),
             np.stack([labels[:-1].ravel(), labels[1:].ravel()])]
    if wrap_x:
        pairs.append(np.stack([labels[:, -1], labels[:, 0]]))
    if wrap_y:
        pairs.append(np.stack([labels[-1], labels[0]]))
    p = np.concatenate(pairs, 1)
    p = np.sort(p[:, p[0] != p[1]], axis=0)
    if not p.size:
        return {}
    n = int(labels.max()) + 1
    code, cnt = np.unique(p[0].astype(np.int64) * n + p[1], return_counts=True)
    return {(int(c // n), int(c % n)): int(k) for c, k in zip(code, cnt)}


def corners(labels: np.ndarray, wrap_x: bool, wrap_y: bool) -> list[tuple[int, int, frozenset[int]]]:
    """Points (row, col) where three or more provinces meet, one per distinct meeting."""
    lab = np.pad(labels, ((0, int(wrap_y)), (0, int(wrap_x))), mode="wrap")
    q = np.sort(np.stack([lab[:-1, :-1], lab[:-1, 1:], lab[1:, :-1], lab[1:, 1:]], -1), -1)
    distinct = (np.diff(q, axis=-1) != 0).sum(-1) + 1
    seen: dict[frozenset[int], tuple[int, int]] = {}
    for r, c in zip(*np.nonzero(distinct >= 3)):
        key = frozenset(q[r, c].tolist())
        seen.setdefault(key, (int(r), int(c)))
    return [(r, c, key) for key, (r, c) in seen.items()]


def border_mask(labels: np.ndarray, pairs, wrap_x: bool, wrap_y: bool) -> np.ndarray:
    """Pixels lying on the shared border of any of the given province pairs."""
    n = int(labels.max()) + 1
    codes = np.array(sorted({min(a, b) * n + max(a, b) for a, b in pairs}), np.int64)
    out = np.zeros(labels.shape, bool)
    if not len(codes):
        return out
    L = labels.astype(np.int64)
    for axis, wrap in ((1, wrap_x), (0, wrap_y)):
        other = np.roll(L, -1, axis)
        hit = (L != other) & np.isin(np.minimum(L, other) * n + np.maximum(L, other), codes)
        if not wrap:
            hit[(slice(None), -1) if axis else (-1, slice(None))] = False
        out |= hit | np.roll(hit, 1, axis)
    return out
