"""Invented names for provinces, worlds and their histories. ASCII only: the game wants it."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from ..world.model import Terrain as T
from ..world.registry import stages
from .context import Context

BANKS = Path(__file__).resolve().parent.parent / "data" / "names.json"


@lru_cache(maxsize=1)
def banks() -> dict:
    return json.loads(BANKS.read_text(encoding="utf-8"))


def root(rng, bank: dict) -> str:
    """A made-up place root such as 'Thorn' + 'mar'."""
    word = str(rng.choice(bank["start"]))
    if rng.random() < 0.35:
        word += str(rng.choice(bank["middle"]))
    end = str(rng.choice(bank["end"]))
    return (word + end.removeprefix(word[-1])).capitalize()


def province_name(rng, bank: dict, common: dict, kind: str) -> str:
    nouns, joins = common["nouns"][kind], common["suffixes"].get(kind, [])
    adj = bank["adjectives"]
    pick = lambda xs: str(xs[int(rng.integers(len(xs)))])
    roll = rng.random()
    if roll < 0.30 and joins:
        stem = pick(bank["stems"])
        tail = pick(joins)
        return stem + (tail[1:] if stem[-1] == tail[0] else tail)
    if roll < 0.55:
        return f"{root(rng, bank)} {pick(nouns)}"
    if roll < 0.80:
        return f"The {pick(adj)} {pick(nouns)}"
    if roll < 0.92:
        return f"{pick(nouns)} of {root(rng, bank)}"
    return root(rng, bank)


@stages.register("names", order=90, help="Name every province and the world itself.")
def names(ctx: Context) -> None:
    data = banks()
    bank, common = data["banks"].get(ctx.theme.names, data["banks"]["classic"]), data
    used: set[str] = {p.name for plane in ctx.planes for p in plane.provinces if p.name}      # realms name their own
    rng = ctx.rng("names")
    for plane in ctx.planes:
        for p in plane.provinces:
            if p.name:
                continue
            kind = "throne" if p.throne else "capital" if p.start is not None else p.terrain.value
            for attempt in range(60):
                name = province_name(rng, bank, common, kind)
                if name not in used and len(name) <= 28:
                    break
            else:
                name = f"{root(rng, bank)} {p.index + 1}"
                while name in used:
                    name += "a"
            used.add(name)
            p.name = name
    rng = ctx.rng("world-name")
    own = root(rng, bank)
    ctx.name = ctx.config.name.strip() or str(rng.choice(bank["worlds"])).format(root=own)
    ctx.description = lore(ctx, rng, bank, own)


def lore(ctx: Context, rng, bank: dict, own: str) -> str:
    pick = lambda xs: str(xs[int(rng.integers(len(xs)))])
    prov = ctx.surface.provinces
    counts: dict[T, int] = {}
    for p in prov:
        if p.terrain is not T.PLAINS:
            counts[p.terrain] = counts.get(p.terrain, 0) + 1
    thrones = [p for p in prov if p.throne]
    parts = [pick(bank["lore"]).format(root=own, name=ctx.name)]
    if thrones:
        parts.append(f"{len(thrones)} thrones stand empty, and the greatest prize is {pick([p.name for p in thrones])}.")
    down = sum(ctx.planes[g.plane_b].is_cave for g in ctx.gates)
    if down:
        parts.append(f"{down} gates lead down into the dark.")
    parts += [plane.realm["story"] for plane in ctx.planes if plane.realm]
    parts.append(f"A map for {ctx.config.players} pretenders, {len(prov)} provinces above ground.")
    return " ".join(parts)
