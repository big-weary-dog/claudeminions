"""What can we do this month, commander by commander and land by land, and why not where we cannot?"""
from __future__ import annotations

from functools import lru_cache

from .. import codes, forts, gamedata
from .. import orders as o
from ..commander_orders import COMMANDS
from ..gamedata import PATHS
from .hiring import hiring
from .situation import idle_troops, kind_name, kinds_of, leads, offers, others
from . import means, travel

UNDEAD_PRIESTS = 210            # in a nation's list of values
# never offered in passing: they undo what the player has
COSTLY = {"demolish lab", "demolish temple", "demolish fort"}
RAISING = {codes.RAISE_GHOULS, codes.RAISE_SOULLESS, codes.RAISE_WARRIORS, codes.RAISE_HORSEMEN}


def reach(view, who: o.Commander) -> list[int]:
    """The lands next door, and those farther away if whoever plays asks for long marches: see `View.far`."""
    here, near = who.unit.province, view.near(who.unit.province)
    if not view.far:
        return near
    lands = travel.Lands(view.links, view.terrain, view.borders, view.mine, view.orders.turn, view.blocked)
    more = travel.reach(lands, here, travel.pace([who.unit.kind, *(u.kind for u in view.orders.army(who))]))
    return near + [n for n in more if n not in near]


def commander_options(view, c: o.Commander) -> dict:
    """What one commander can be told this month, and why not for what they cannot."""
    f, can, cannot = view.orders, [], {}
    here = c.unit.province
    busy = c.order in (codes.CAST, codes.CAST_MONTHLY, codes.FORGE, codes.FORGE_MONTHLY, codes.EMPOWER)
    for name, (code, _) in COMMANDS.items():
        if name in COSTLY:
            continue
        if reason := f.why_not(c, code):
            cannot[name] = reason
            continue
        row: dict = {"do": name}
        if name in ("move", "sneak"):
            row["to"] = reach(view, c)
            if not row["to"]:
                cannot[name] = "has no way out this month"
                continue
        elif name in ("storm", "break siege", "attack here", "raid", "pillage", "claim throne", "blood hunt", "become prophet",
                        "build lab", "build temple", "build fort", "sacrifice"):
            if reason := _here(view, c, name):
                cannot[name] = reason
                continue
            if name.startswith("build"):
                row["gold"] = 0 if view.reports[here].building else forts.price(f.nation) if name == "build fort" and not view.reports[here].fort \
                    else o.BUILDING_GOLD
        elif code in RAISING and f.levels(c).get("holy", 0) and not _raises(view):
            cannot[name] = "belongs to a nation that does not raise the dead"
            continue
        elif name == "cast":
            row["spells"] = [] if busy else [
                {"id": s.number, "name": s.name, "gems": {next(iter(s.needs), "astral"): s.gems}, "reach": s.reach}
                for s in f.rituals if strong(f, c, s.needs) and s.gems <= f.gems.get(next(iter(s.needs), "astral"), 0)]
            if not row["spells"]:
                cannot[name] = "is busy with paid magic already" if busy else "knows no ritual you can pay for"
                continue
        elif name == "forge":
            row["items"] = [] if busy else [{"id": i.number, "name": i.name, "gems": i.price(f.nation), "slot": i.slot}
                                            for i in _forgeable(f.nation, f.research["Construction"])
                                            if strong(f, c, i.needs) and all(f.gems[p] >= n for p, n in i.price(f.nation).items())]
            if not row["items"]:
                cannot[name] = "is busy with paid magic already" if busy else "can make nothing you can pay for"
                continue
        elif name == "empower":
            levels = f.levels(c)
            row["paths"] = {p: price for p in PATHS[:9]
                            if (price := 15 * (levels[p] + 1) if levels.get(p) else 50) <= f.gems[p]}
            if not row["paths"]:
                cannot[name] = "would need more gems than you have"
                continue
        can.append(row)
    if idle := idle_troops(view, here):
        room = leads(view, c) - len(f.army(c))
        if room > 0:
            can.append({"do": "gather", "idle": kinds_of(idle), "room": room})
    return {"who": c.number, "name": c.name, "at": here, "can": can, "cannot": cannot}


def _here(view, c, name: str) -> str:
    """Why an order does not fit the place, where `why_not` does not look."""
    f, here = view.orders, c.unit.province
    now, ours = view.reports.get(here), here in view.mine
    if name == "claim throne" and not (now and now.throne):
        return "is not at a throne"
    if name == "break siege" and not (now and ours is False and now.fort_holder == f.nation):
        return "is not besieged"
    if name in ("attack here", "raid") and ours:
        return "is on your own land"
    if name in ("pillage", "blood hunt") and not ours or name.startswith("build") and not ours:
        return "is not on your own land"
    if name == "become prophet" and c.name == view.gods.get(f.nation):
        return "is your god"
    if name == "become prophet" and any(f.levels(x).get("holy", 0) >= 3 and not gamedata.kind(x.unit.kind).priest for x in f.commanders):
        return "cannot, you have a prophet"
    if name == "sacrifice" and not f.carried(c).get("blood"):
        return "carries no blood slaves"
    if name.startswith("build"):
        if now.fort_holder != f.nation:
            return "cannot build while someone else holds the fort"
        if name == "build lab" and now.lab or name == "build temple" and now.temple:
            return "stands where there is one already"
        if name == "build fort" and (now.fort or 0) >= o.CASTLE:
            return "stands in a fort that cannot grow"
        price = forts.price(f.nation) if name == "build fort" and not now.fort else o.BUILDING_GOLD
        if f.gold < price and not (name == "build fort" and now.building):
            return f"would need {price} gold"
    return ""


def _raises(view) -> bool:
    """Whether the nation's priests can raise the dead: Ermor, Sceleria, C'tis and a few others share this value."""
    return any(k == UNDEAD_PRIESTS for k, _ in gamedata.nation(view.orders.nation).values)


def strong(f, c, needs: dict[str, int]) -> bool:
    have = f.levels(c)
    return all(have.get(p, 0) >= n for p, n in needs.items())


@lru_cache(None)
def _forgeable(nation: int, construction: int) -> tuple:
    return tuple(i for i in gamedata.items() if 0 <= i.level <= construction and (not i.nations or nation in i.nations))


def _recruit(k: int, price: int) -> dict:
    kind = gamedata.kind(k)
    row = {"id": k, "name": kind.name, "gold": price, "most a month": max(0, kind.value(gamedata.LIMIT)) or None,
           "resources": kind.arms, "recruitment points": kind.points, "gear": kind.gear, "health": kind.health, "attack": kind.attack,
           "defence": kind.defence, "protection": kind.protection, "morale": kind.morale, "moves": kind.map_move, "magic": kind.levels}
    return {key: v for key, v in row.items() if v not in ({}, [], None)}


def options(view) -> dict:
    """Everything that can be done right now. Orders already given are taken into account."""
    f = view.orders
    lands = []
    for n in sorted(view.mine):
        now, row = view.reports[n], {"at": n, "name": view.names.get(n, "")}
        hire = hiring(view, n)
        row["hire"] = {part: [_recruit(k, price) for k, price in kinds.items()]
                       for part, kinds in hire.items() if kinds}
        if hire["troops"]:
            month = means.left(view, n, means.means(view, n))         # what soldiers can still use: gold is only one of three limits
            row["left this month"] = {"resources": max(0, round(month.arms)), "recruitment points": max(0, round(month.points)),
                                      "sacred": max(0, month.holy)}
        level, most = f.facts(n)["defence"], min(100, (now.population or 0) // 10)
        if level < most and now.fort_holder == f.nation:
            row["raise defence"] = {"now": level, "next costs": max(1, level + 1) if level else 0, "most": most}
        lands.append(row)
    free = [c for c in view.companies if c.employer < 0]
    return {
        "commanders": [commander_options(view, c) for c in f.commanders],
        "provinces": lands,
        "nation": {
            "study": [s for s in o.SCHOOLS if f.research[s] < 9],
            "bid": [{"company": c.number, "name": c.name, "troops": c.troops, "type": kind_name(c.troop)} for c in free],
            "offer peace": [n for n in others(view) if view.treaties.get(n, 0) >= 0],
            "answer peace": offers(view),
            "declare war": others(view),
            "letter": others(view),
        },
    }
