"""How do things stand this month? As plain data (JSON): what the player knows, and nothing hidden."""
from __future__ import annotations

from collections import Counter

from ...dominions import game_tables, order_codes, order_file as o
from ...dominions.commander_orders import COMMANDS
from ...dominions.game_tables import DataError
from ...dominions.monthly_news import PEACE_OFFER
from .recruitable_units import capital, site

VERSION = 1
SORTS = {0: "letter", 1: "event", 2: "personal", 4: "battle", 5: "scouting", 7: "research", 10: "retreat",
         20: "peace offer", 21: "war declared"}
FORTS = ("none", "palisade", "fortress", "castle", "citadel")
ORDER_WORDS = {code: name for name, (code, _) in COMMANDS.items() if name != "sneak"}


def others(view) -> list[int]:
    """The other players. Everyone can look up who they are."""
    return sorted(n for n in view.gods if n != view.orders.nation)


def offers(view) -> list[int]:
    return [n.sender for n in view.news if n.sort == PEACE_OFFER and n.sender > 4]


def nation_name(n: int | None) -> str | None:
    if n is None:
        return None
    try:
        return "independent" if n == 0 else game_tables.nation(n).name
    except DataError:
        return f"nation {n}"


def kind_name(number: int) -> str:
    """A unit type in words. A few entries have the number 0, and we do not know why."""
    try:
        return game_tables.kind(number).name
    except DataError:
        return "unknown"


def leads(view, c: o.Commander) -> int:
    return game_tables.kind(c.unit.kind).leads


def counted(units) -> list[o.Unit]:
    """Those who take up a place under a leader. The files list horses and mammoth crews as units of their own, but in the game only the
    rider counts: hosted, a commander for 50 marched with 50 knights and their horses, and with 50 mammoths and their crews."""
    return [u for u in units if not u.rider]


def led(view, c: o.Commander) -> list[o.Unit]:
    """Whom this commander leads, as the game counts them against `leads`."""
    return counted(view.orders.army(c))


def leads_summoned(view, c: o.Commander, sort: str) -> int:
    """How many more "undead" (or demons), or "magic" beings this commander can take."""
    have = sum(game_tables.kind(u.kind).needs_leader_for == sort for u in led(view, c))
    return max(0, game_tables.kind(c.unit.kind).leads_summoned(sort, view.orders.levels(c)) - have)


def saddled(riders: list[o.Unit], among) -> list[o.Unit]:
    """These soldiers, each followed by their own horse and crew, if those are *among* the units given."""
    whose: dict[int, list[o.Unit]] = {}
    for u in among:
        if u.rider:
            whose.setdefault(u.rider, []).append(u)
    return [x for u in riders for x in (u, *whose.get(u.number, ()))] if whose else list(riders)


def present(view) -> list[o.Commander]:
    """Our commanders who stand in some land. The file lists the dead and a god who is not awake yet as well, in no land."""
    return [c for c in view.orders.commanders if c.unit.province > 0]


def idle_troops(view, province: int, special: bool = False) -> list[o.Unit]:
    """Ordinary troops in no army, fastest first. Or, with *special*, the undead, demons and magic beings, who need leaders
    with a gift for them: necromancers and priests, or mages. Horses and crews are left out, see `counted`."""
    f = view.orders
    heads = {c.unit.number for c in f.commanders}
    out = [u for u in counted(f.units.values()) if u.province == province and u.squad == -1 and u.number not in heads
           and u.owner == f.nation and game_tables.kind(u.kind).map_move
           and special == bool(game_tables.kind(u.kind).needs_leader_for)]
    return sorted(out, key=lambda u: (-game_tables.kind(u.kind).map_move, u.kind))


def count_words(kinds: list[int]) -> str:
    return ", ".join(f"{n} {game_tables.kind(k).name}" for k, n in Counter(kinds).items())


def kinds_of(units) -> list[dict]:
    return [{"id": k, "name": game_tables.kind(k).name, "count": n} for k, n in Counter(u.kind for u in units).most_common()]


def bill(gems: dict[str, int]) -> str:
    return " and ".join(f"{n} {p}" for p, n in gems.items()) or "nothing"


def order_words(c: o.Commander) -> str:
    return ORDER_WORDS.get(c.order) or next(
        (k.lower().replace("_", " ") for k, v in vars(o).items() if k.isupper() and v == c.order and k in vars(order_codes)), str(c.order))


def commander_state(view, c: o.Commander) -> dict:
    f, kind = view.orders, game_tables.kind(c.unit.kind)
    row = {"id": c.number, "name": c.name, "type": kind.name, "type id": kind.number, "at": c.unit.province,
           "order": order_words(c), "to": c.target if c.order in (order_codes.MOVE, order_codes.HIDE) else 0,
           "health": c.unit.health, "full health": kind.health, "leads up to": leads(view, c),
           "army": kinds_of(f.army(c)), "magic": f.levels(c), "gems carried": f.carried(c),
           "items": [{"id": i, "name": game_tables.item(i).name} for i in f.worn(c).values()],
           "wounds": f.afflictions(c.unit), "experience": f.experience(c.unit),
           "traits": [w for w, yes in (("stealthy", kind.stealthy), ("flies", kind.flies), ("spy", kind.spy),
                                       ("assassin", kind.assassin), ("sacred", kind.sacred)) if yes]}
    return {k: v for k, v in row.items() if v not in ([], {}, 0, "") or k in ("health",)}


def province_state(view, n: int) -> dict:
    now = view.reports.get(n)
    row = {"id": n, "name": view.names.get(n, ""), "next to": sorted(view.links.get(n, [])),
           "open to": view.near(n)}
    if n in view.blocked:
        row["impassable"] = True
    if now is None or not now.seen and not now.scouted:
        return row
    row["holder"] = nation_name(now.holder)
    if now.fort_holder is not None and now.fort_holder != now.holder:
        row["fort held by"] = nation_name(now.fort_holder)
    row["seen by"] = list(now.seen)
    if now.fort is not None:
        row["fort"] = FORTS[now.fort] if now.fort < len(FORTS) else "fort of a kind we have no name for"
    if now.building:
        row["building"] = {"fort": FORTS[now.building] if now.building < len(FORTS) else "fort", "months so far": now.months}
    for key in ("lab", "temple", "defence", "unrest", "population", "resources"):
        if getattr(now, key) is not None:
            row[key] = getattr(now, key)
    if n in view.mine:
        row["defence"] = view.orders.facts(n)["defence"]        # with what was raised this month
    if now.faith is not None:
        row["faith"] = {"of": nation_name(now.faith) if now.strength else None, "strength": now.strength}
    if now.scales:
        row["scales"] = now.scales
    if now.sites:
        row["sites"] = [{"id": s, "name": site(s).name if site(s) else str(s)} for s in now.sites]
    if now.throne:
        row["throne points"] = now.throne
    if now.scouted:
        row["scouted"] = {"units": now.scouted.units, "accuracy percent": now.scouted.accuracy, "report": now.scouted.text}
    if n in view.mine:
        queue = view.orders.provinces[n]
        if queue.commanders or queue.troops:
            row["recruiting"] = count_words([k for k, _ in queue.commanders + queue.troops])
        if idle := idle_troops(view, n):
            row["idle troops"] = kinds_of(idle)
        if idle := idle_troops(view, n, True):
            row["idle undead or magical troops"] = kinds_of(idle)
    return row


def state(view) -> dict:
    """Everything the player knows this month. A missing key means it is not known, or there is none."""
    f = view.orders
    mine = view.scores.get(f.nation, [])
    known = [n for n in sorted(set(view.reports) | set(view.links)) if n > 0]
    out = {
        "format": VERSION, "turn": f.turn,
        "you": {"nation": f.nation, "name": nation_name(f.nation), "god": view.gods.get(f.nation), "capital": capital(view)},
        "gold": f.gold, "gems": {p: n for p, n in f.gems.items() if n},
        "treasury": [{"id": i, "name": game_tables.item(i).name, "slot": game_tables.item(i).slot} for i in f.treasury],
        "research": {"levels": f.research, "queue": f.study_plan},
        "income": vars(mine[-1]) if mine else None,
        "scores": {nation_name(n): vars(rows[-1]) for n, rows in view.scores.items() if n != f.nation and any(vars(rows[-1]).values())},
        "commanders": [commander_state(view, c) for c in f.commanders],
        "provinces": [province_state(view, n) for n in known],
        "news": [{"sort": SORTS.get(n.sort, str(n.sort)), "text": n.text} | ({"from": nation_name(n.sender)} if n.sender > 0 else {})
                 for n in view.news if n.sort != 5],
        "players": [{"nation": n, "name": nation_name(n), "god": view.gods[n],
                     "treaty": "peace" if view.treaties.get(n, 0) < 0 else "war" if view.treaties.get(n, 0) > 0 else "none"}
                    for n in others(view)],
        "mercenaries": [{"id": c.number, "name": c.name, "type": kind_name(c.troop), "troops": c.troops,
                         "works for": nation_name(c.employer) if c.employer >= 0 else None, "months left": c.months}
                        for c in view.companies],
        "enchantments": [{"spell": game_tables.spell(e.spell).name if e.spell else "an event", "by": nation_name(e.owner), "months": e.months,
                          "at": e.province} for e in view.enchantments],
        "hall of fame": [{"name": h.name, "type": kind_name(h.kind), "nation": nation_name(h.nation)} for h in view.fame],
    }
    return out
