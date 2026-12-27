"""What the scoreboard counts in a recorded game. Each function takes a game and gives the observations of one measure. A record that does
not hold what is needed gives none, which the scoreboard shows as a dash.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from ...dominions import game_tables
from ...dominions.hosted_game import Ground
from .. import measured_game, soldier_trace
from ..part_scores.fights import _by_name, _dismounted, _heads, attack
from ..part_scores.games import YEAR
from ..part_scores.odds import start
from .certainty import Ob

NEVER = YEAR + 1            # the month a nation is given that never made its first or second attack
SOLDIERS = measured_game.ARMY       # men that make an army
FREE_FOE = 4                # holders up to this number are independents and the like, not a nation


def nations(g: dict) -> list[int]:
    return [int(n) for n in g["curves"]]


def lands_at(g: dict, nation: int, month: int) -> int:
    """Lands after so many months. Who was wiped out has a shorter curve and nothing."""
    curve = g["curves"][str(nation)]
    return curve[month] if len(curve) > month else 0


def lands(g: dict, month: int, leaders: bool = False) -> list[Ob]:
    return [Ob(start(g), lands_at(g, n, month), nation=n, month=month) for n in nations(g) if not leaders or n in measured_game.LEADERS]


def lands_of(g: dict, month: int, least: int, leaders: bool = False) -> list[Ob]:
    """1 for each nation with at least so many lands."""
    return [o._replace(top=float(o.top >= least)) for o in lands(g, month, leaders)]


def pace(g: dict) -> list[Ob]:
    """Lands gained a month from the end of month 1 to the end of month 6, months 2 to 6."""
    return [Ob(start(g), lands_at(g, n, 6) - lands_at(g, n, 1), 5, nation=n) for n in nations(g)]


def _rows(g: dict, key: str) -> list[dict]:
    return [r for r in g.get("rows", []) if key in r and r["month"] <= YEAR]


def nth_attack(g: dict, nth: int) -> list[Ob]:
    """The month of a nation's first or second attack. Two lands attacked in one month count as two."""
    if not _rows(g, "attacks"):
        return []
    out = []
    for n in nations(g):
        made, month = 0, NEVER
        for r in sorted((r for r in _rows(g, "attacks") if r["nation"] == n), key=lambda r: r["month"]):
            made += r["attacks"]
            if made >= nth:
                month = r["month"]
                break
        out.append(Ob(start(g), month, nation=n))
    return out


def party(ours: dict) -> int:
    """Soldiers in an attack, without their leaders, each rider once."""
    men = _dismounted(ours)
    return sum((men - _heads(men)).values())


def enemy(f: dict) -> str:
    """Whom an attack met: a nation, or else the commonest soldier that stood there."""
    if f["foe"] > FREE_FOE:
        return "a nation"
    there = _dismounted(f.get("theirs", {}))
    return game_tables.kind(int(there.most_common(1)[0][0])).name if there else "not noted"


def attacks(g: dict, months: int = YEAR, rivals: bool = False) -> list[Ob]:
    """One for each attack on independents (or with *rivals* on anybody): 1 if it was won."""
    return [Ob(start(g), float(f["won"]), nation=f["nation"], month=f.get("month", 0), size=party(f["ours"]) if f.get("ours") else 0, foe=enemy(f))
            for f in g.get("fights", []) if f.get("month", 0) <= months and (rivals or f["foe"] <= FREE_FOE)]


@lru_cache(None)
def unpaid() -> frozenset[int]:
    """Horses, and the crews of mammoths and chariots: bought with their rider."""
    return frozenset(x.number for k in game_tables.kinds() for x in (k.rides, *k.crew) if x)


def fallen_gold(fell: dict[str, int]) -> int:
    """What the attacker's dead soldiers cost. Commanders are written by their own names, which are no type, and a dead horse or archer on
    a mammoth was paid for with the rider."""
    return sum(game_tables.gold(k) * n for name, n in fell.items() if (k := _by_name().get(name)) and k not in unpaid())


def price(g: dict) -> list[Ob]:
    """Gold of the attackers' dead over lands won by attack, on independents."""
    fights = [f for f in g.get("fights", []) if f["foe"] <= FREE_FOE and "fell" in f and f.get("month", 0) <= YEAR]
    return [Ob(start(g), fallen_gold(f["fell"]), float(f["won"]), f["nation"], f["month"], party(f["ours"]), enemy(f)) for f in fights]


def lost_commanders(g: dict) -> list[Ob]:
    """Per nation and year."""
    rows = _rows(g, "commanders lost")
    return [Ob(start(g), sum(r["commanders lost"] for r in rows if r["nation"] == n), nation=n) for n in nations(g)] if rows else []


def army_months(g: dict) -> list[Ob]:
    """One for each army in each month: 1 if it neither attacked, besieged nor guarded. *foe* holds the cause."""
    return [Ob(start(g), float(p["why"] not in soldier_trace.USEFUL), 1, t["nation"], t["month"], p["men"], p["why"])
            for t in g.get("trace", []) if t["month"] <= YEAR for p in t["parties"] if p["men"] >= SOLDIERS]


def soldier_months(g: dict) -> list[Ob]:
    """Every soldier and month by what they did, with or without a leader. *foe* holds the cause, as `soldier_trace.about` takes it."""
    out = []
    for t in (t for t in g.get("trace", []) if t["month"] <= YEAR):
        some = [(p["why"], p["men"]) for p in t["parties"]] + [("loose " + x["why"], x["men"]) for x in t["loose"]]
        out += [Ob(start(g), men, 0, t["nation"], t["month"], foe=why) for why, men in some]
    return out


def at_end(g: dict, key: str) -> list[Ob]:
    """What each nation had when the last month of the year began; nothing for who was wiped out."""
    rows = {r["nation"]: r for r in _rows(g, key) if r["month"] == YEAR}
    if not _rows(g, key):
        return []
    return [Ob(start(g), rows.get(n, {}).get(key, 0), nation=n, month=YEAR) for n in nations(g)]


def monthly(g: dict, key: str, over: str = "") -> list[Ob]:
    """A number of the rows for every nation and month; with *over*, as a share of that number."""
    return [Ob(start(g), r[key], r[over] if over else 1, r["nation"], r["month"]) for r in _rows(g, key) if not over or over in r]


@lru_cache(None)
def _links(folder: str) -> tuple[dict[int, list[int]], set[int]] | None:
    if not (Path(folder) / f"{Path(folder).name}.map").is_file():
        return None
    ground = Ground.read(Path(folder))
    return ground.links, ground.blocked


def _owned(g: dict, nation: int, month: int) -> set[int] | None:
    """The lands a nation held when *month* began, from the trace. The record stops as month 12 begins, so for 13 it is month 12 and what
    was won in it; a land lost in that month is missed."""
    asked = min(month, YEAR)
    seen = next((t for t in g.get("trace", []) if t["nation"] == nation and t["month"] == asked), None)
    if not seen:
        return None
    mine = {int(n) for n in seen["sight"]["mine"]}
    if month > YEAR:
        mine |= {f["land"] for f in g["fights"] if f["nation"] == nation and f.get("month") == YEAR and f["won"] and "land" in f}
    return mine


def _noted(g: dict, nation: int, month: int) -> Ob | None:
    """The capital's circle as the rows hold it: at the start of the month after, or noted at the end of the last month played."""
    rows = {r["month"]: r for r in g.get("rows", []) if r["nation"] == nation and "circle" in r}
    for row, key in ((rows.get(month + 1), "circle owned"), (rows.get(month), "end circle owned")):
        if row and key in row:
            return Ob(start(g), row[key], row["circle"], nation)
    return None


def _worked_out(g: dict, nation: int, month: int, maps: Path | None) -> Ob | None:
    """The same from the trace and the map file, for records that did not note it."""
    links = _links(str(maps / g["map"])) if maps else None
    home = next((t["home"] for t in g.get("trace", []) if t["nation"] == nation), None)
    if not links or home is None:
        return None
    ring = set(links[0].get(home, [])) - links[1]
    mine = _owned(g, nation, month + 1) if len(g["curves"][str(nation)]) > month else set()
    return None if mine is None else Ob(start(g), len(ring & mine), len(ring), nation)


def circle(g: dict, month: int, maps: Path | None) -> list[Ob]:
    """Lands next to the capital that are ours, after *month* months, over all lands next to it."""
    return [o for n in nations(g) if (o := _noted(g, n, month) or _worked_out(g, n, month, maps))]


def promised(g: dict) -> dict[tuple[int, int, int], float]:
    """The chance to win that the bot wrote down when it ordered each attack, by nation, month and land."""
    return {(t["nation"], t["month"], p["to"]): p["now"][2] for t in g.get("trace", []) for p in t["parties"]
            if p["why"] == "attack" and p.get("now") and p["now"][0] == p["to"]}


def said(g: dict) -> list[Ob]:
    """Attacks on independents: *top* is won, *bottom* the chance the bot acted on. Games without a trace give none: a chance worked out
    afterwards from the single land is another number, and on the same attacks came out several points lower."""
    out, told = [], promised(g)
    for f in g.get("fights", []):
        if f["foe"] > FREE_FOE or not f.get("ours") or f.get("month", 0) > YEAR:
            continue
        chance = told.get((f["nation"], f.get("month", 0), f["land"]))
        if chance is not None:
            out.append(Ob(start(g), float(f["won"]), chance, f["nation"], f.get("month", 0), attack(f)["men"]))
    return out
