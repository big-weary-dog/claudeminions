"""The promises every world keeps. ``problems(world)`` is empty for a playable map.

This is about validity, not quality: judging how *good* a map is belongs to
``claudeminions.map_maker.judge``.
"""
from __future__ import annotations

import numpy as np

from ..world.graph import components
from ..world.model import CAVES, LAND, WATER, Border, Terrain as T, World

ALL_YEAR = (Border.OPEN, Border.ROAD, Border.BRIDGE)


def problems(world: World) -> list[str]:
    out: list[str] = []
    cfg = world.config
    starts = world.starts()
    if len(starts) != cfg.players:
        out.append(f"{len(starts)} capitals for {cfg.players} players")
    for pi, plane in enumerate(world.planes):
        _check_plane(world, pi, plane, out)
    _check_whole(world, out)
    if not world.thrones():
        out.append("no thrones")
    names = [p.name for _, p in world.provinces()]
    if len(set(names)) != len(names):
        out.append("two provinces share a name")
    if any(not n or not n.isascii() or '"' in n for n in [*names, world.name]):
        out.append("a name is empty or not plain ASCII")
    return out


def _check_plane(world: World, pi: int, plane, out: list[str]) -> None:
    prov, cfg = plane.provinces, world.config
    n = len(prov)
    where = plane.name
    counts = np.bincount(plane.fields["labels"].ravel(), minlength=n)
    if (counts == 0).any() or len(counts) != n:
        out.append(f"{where}: a province has no area")
    allowed = {*CAVES, T.CAVE_WALL} if plane.is_cave else {*LAND, T.CAVE_WALL} if plane.realm else {*LAND, *WATER}
    if any(p.terrain not in allowed for p in prov):
        out.append(f"{where}: terrain does not belong on this plane")
    touch = [[j for j, _ in row] for row in plane.adjacency()]
    year = [[j for j, b in row if b in ALL_YEAR] for row in plane.adjacency()]
    caps = [p for p in prov if p.start is not None]
    claimed: set[int] = set()
    for c in caps:
        who = f"player {c.start + 1}"
        ring = set(touch[c.index])
        if len(ring) < 4:
            out.append(f"{who} has only {len(ring)} neighbours")
        if any(b in (Border.WALL, Border.PASS, Border.RIVER) for _, b in plane.adjacency()[c.index]):
            out.append(f"{who}'s capital has a blocked border")
        if any(prov[j].is_water != c.is_water or not prov[j].passable for j in ring):
            out.append(f"{who}'s ring mixes land and sea")
        if (ring | {c.index}) & claimed:
            out.append(f"{who} shares ring provinces with a rival")
        claimed |= ring | {c.index}
        if any(prov[j].throne for j in ring) or c.throne:
            out.append(f"{who} starts on top of a throne")
    for medium in ({p.index for p in prov if not p.is_water and p.passable}, ):
        homes = {c.index for c in caps if c.index in medium}
        if homes and not any(homes <= comp for comp in components(year, medium)):
            out.append(f"{where}: capitals are cut off from each other by land")
    seas = components(touch, {p.index for p in prov if p.is_water})
    for c in caps:
        if c.is_water and len(next(s for s in seas if c.index in s)) < 6:
            out.append(f"player {c.start + 1}'s sea is a pond")
    if cfg.symmetry == "twin":
        h = n // 2
        if any(prov[i].terrain is not prov[i + h].terrain or prov[i].throne != prov[i + h].throne
               or (prov[i].start is None) != (prov[i + h].start is None) for i in range(h)):
            out.append(f"{where}: the two halves are not twins")


def _check_whole(world: World, out: list[str]) -> None:
    """Everything you can stand on is reachable from everywhere else."""
    base = np.concatenate([[0], np.cumsum([len(p.provinces) for p in world.planes])]).tolist()
    adj: list[list[int]] = [[] for _ in range(base[-1])]
    solid = {base[pi] + p.index for pi, p in world.provinces() if not p.passable}
    for pi, plane in enumerate(world.planes):
        for (a, b), kind in plane.borders.items():
            if kind is not Border.WALL:
                adj[base[pi] + a].append(base[pi] + b)
                adj[base[pi] + b].append(base[pi] + a)
    ends: set[tuple[int, int]] = set()
    for g in world.gates:
        for end in ((g.plane_a, g.prov_a), (g.plane_b, g.prov_b)):
            if end in ends:
                out.append("two gates share a province")
            ends.add(end)
            if world.planes[end[0]].provinces[end[1]].throne:
                out.append("a gate opens onto a throne")
        a, b = base[g.plane_a] + g.prov_a, base[g.plane_b] + g.prov_b
        if a in solid or b in solid:
            out.append("a gate opens into solid rock")
        adj[a].append(b)
        adj[b].append(a)
    for pi, plane in enumerate(world.planes[1:], 1):
        ways = sum(pi in (g.plane_a, g.plane_b) for g in world.gates)
        if ways < (1 if plane.realm else 2):
            out.append(f"{plane.name if plane.realm else 'the underworld'} has too few entrances")
    if len(components(adj, set(range(base[-1])) - solid)) > 1:
        out.append("some provinces cannot be reached")
