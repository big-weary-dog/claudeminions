"""What a player may know about each province: the fair view of a turn file.

A turn file holds more than the game's window shows. We found every rival's exact treasury, the
place of every capital, and the exact position of pretenders and mercenaries across the map. Those
are never read here. What each province shows follows the scouting table in the game's manual
(page 30), and anything it does not grant is left as None.
"""
from __future__ import annotations

from dataclasses import dataclass

from . import orders as o

OWN = tuple(("holder fort_holder lab temple fort defence unrest population resources faith strength scales "
             "building months").split())
GRANTS = {                      # why a province is seen -> what that shows
    "own": OWN,
    "dominion": ("holder", "population", "resources", "faith", "strength"),
    "commander": ("holder", "fort", "building"),
    "border": ("holder",),
}


@dataclass
class Report:
    number: int
    seen: tuple[str, ...]       # keys of GRANTS; empty when nothing is known
    holder: int | None = None   # 0 for independents
    fort_holder: int | None = None
    lab: bool | None = None
    temple: bool | None = None
    fort: int | None = None     # 0 none, 1 palisade, 2 fortress, 3 castle, 4 citadel
    defence: int | None = None
    unrest: int | None = None
    population: int | None = None
    resources: int | None = None
    faith: int | None = None    # whose dominion it is
    strength: int | None = None
    scales: dict[str, int] | None = None
    building: int | None = None     # the fort going up, 0 for none
    months: int | None = None       # already spent on it


def look(turn_file: bytes, links: dict[int, list[int]]) -> dict[int, Report]:
    """A report on every province, holding only what its player is entitled to see."""
    b = o._opened(turn_file)
    me = int.from_bytes(b[26:30], "little")
    known = {n: o.facts(r) for n, r in o._provinces(b).items()}
    own = {n for n, f in known.items() if f["holder"] == me}
    present = {c.unit.province for c in o.armies(b)[0][1] if c.unit.owner == me}
    border = {n for p in own for n in links.get(p, [])}
    out = {}
    for n, f in known.items():
        seen = ("own",) if n in own else tuple(why for why, true in (
            ("dominion", f["faith"] == me and f["strength"] > 0), ("commander", n in present), ("border", n in border)) if true)
        shown = {key for why in seen for key in GRANTS[why]}
        out[n] = Report(n, seen, **{key: f[key] for key in shown})
    return out
