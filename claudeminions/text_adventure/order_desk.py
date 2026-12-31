"""The month's orders laid out before they are sent, as data that a page can show and change.

The steward drafts the whole month on a copy. What the player cancels is left out, what they order comes first, and how they
want an army to fight is put on top. The month then ends with exactly these orders.
"""
from __future__ import annotations

import json
from collections import Counter
from copy import deepcopy
from dataclasses import dataclass, field

from ..bot.bot_player import Bot
from ..bot.decisions import building, many_mages, win_chances
from ..bot.decisions.month import Month
from ..bot.questions import (
    buildings, fight_outcome, land_production, options as asking, recruitable_units, situation, unit_strength)
from ..dominions import fort_types, game_tables, order_codes, plain_orders

FIGHT = ("arrange", "battle plan", "battle place", "battle script")     # how to fight, not what to do this month
QUIET = (*FIGHT, "gather", "dismiss", "unhire")                         # seen in the army view, or not worth a line
SIDE_JOBS = ("equip", "unequip", "give gems")                           # these leave the commander free for the month's order

PLAIN = {"search": "searches for magic sites", "research": "studies", "defend": "stays on guard", "patrol": "keeps order", "preach": "preaches",
         "become prophet": "becomes your prophet", "claim throne": "claims the throne", "hide": "stays hidden", "storm": "storms the fort"}


@dataclass
class Draft:
    view: object                                        # the turn with every order in it
    bot: Bot
    rows: list[dict] = field(default_factory=list)      # {"key", "do", "by", "ok", "said", "off"}


def split(action: dict) -> list[dict]:
    """One action for each thing that can be cancelled by itself: hiring two sorts of people is two."""
    if action["do"] != "hire":
        return [action]
    return [{"do": "hire", "at": action["at"], part: {str(k): n}}
            for part in ("commanders", "troops") for k, n in (action.get(part) or {}).items()]


def key(action: dict) -> str:
    """What an order is about. Two orders with one key replace each other."""
    do = action["do"]
    if do == "hire":
        part = "commanders" if action.get("commanders") else "troops"
        return f"hire {action['at']} {part} {next(iter(action[part]))}"
    if do in SIDE_JOBS:
        return f"{do} {action['who']} {action.get('item', action.get('path'))}"
    if do == "battle plan":
        return f"{do} {action['who']} {action.get('squad', 0)}"
    if do in QUIET and "who" in action:
        return f"{do} {action['who']}"
    if "who" in action:
        return f"who {action['who']}"
    for part in ("at", "company", "nation", "path"):
        if part in action:
            return f"{do} {action[part]}"
    return do


def busy(orders: list[dict]) -> set[int]:
    """Commanders who have been told by the player what to do this month."""
    return {a["who"] for a in orders if "who" in a and a["do"] not in QUIET + SIDE_JOBS}


def draft(tale, mind: dict | None = None) -> Draft:
    """The whole month. *mind* is what the steward remembers: a copy, unless the month really ends."""
    bot = _steward(tale, mind)
    out = Draft(tale.match.view(), bot, [{"key": key(p), "do": p, "by": "you", "ok": True, "said": "", "off": False}
                                         for a in tale.given for p in split(a)])
    for a in bot.month.given:
        parts = split(a)
        stay = [p for p in parts if key(p) not in tale.vetoed]
        done = plain_orders.apply(out.view, stay)
        said = iter(done)
        for p in parts:
            off = key(p) in tale.vetoed
            r = {"ok": True, "said": ""} if off else next(said)
            out.rows.append({"key": key(p), "do": p, "by": "steward", "ok": r["ok"], "said": r["said"], "off": off})
    for a in _follow(tale, out):
        off = key(a) in tale.vetoed
        r = {"ok": True, "said": ""} if off else plain_orders.apply(out.view, [a])[0]
        out.rows.append({"key": key(a), "do": a, "by": "army", "ok": r["ok"], "said": r["said"], "off": off})
    for a in tactics(tale, out.view):
        r = plain_orders.apply(out.view, [a])[0]
        out.rows.append({"key": key(a), "do": a, "by": "you", "ok": r["ok"], "said": r["said"], "off": False})
    return out


def _steward(tale, mind: dict | None) -> Bot:
    """What the steward would do. How armies fight does not change it, so while only that is changed it is not thought out again."""
    from .storyteller import COURSES
    wits = lambda: {k: v for k, v in tale.mind.items() if k != "tactics"}                               # noqa: E731
    same = _state(tale, tale.given, wits()) if mind is None else ""
    if same and tale.thought and tale.thought[0] == same:
        return tale.thought[1]
    bot = Bot(COURSES[tale.course()].temper, tale.match.about.get("tale", 1), deepcopy(tale.mind) if mind is None else mind)
    view = tale.match.view()
    bot.turn(view, busy(tale.given) | set(_leaders(tale, view)), asks=True)              # scenes.py asks who the prophet shall be
    if same:
        tale.thought = same, bot
    return bot


def _state(tale, *what) -> str:
    return json.dumps([str(tale.match.folder), tale.view.orders.turn, tale.course(), *what], default=str, sort_keys=True)


def tactics(tale, view) -> list[dict]:
    """How the player wants their armies to fight. It stays until they change it, for as long as the commander lives."""
    alive = {c.number for c in view.orders.commanders}
    kept = tale.mind.get("tactics", {})
    return [a for who in sorted(kept, key=int) if int(who) in alive
            for a in sorted(kept[who].values(), key=lambda a: FIGHT.index(a["do"]))]


def change(tale, op: str, data: dict) -> None:
    """One thing the player did on the page."""
    if op == "order":
        kept, vetoed = list(tale.given), set(tale.vetoed)
        parts = [p for a in _several(data, plain_orders.ACTIONS, "That is not an order.") for p in split(a)]
        keys = {key(p) for p in parts}
        tale.given = [p for a in kept for p in split(a) if key(p) not in keys] + parts
        tale.vetoed |= {k for k in keys if k.startswith("hire")}        # their number instead of the steward's, not on top of it
        refused = tale.redo()
        if refused:
            tale.given, tale.vetoed = kept, vetoed
            tale.redo()
            raise plain_orders.BadAction(refused)
    elif op in ("cancel", "restore"):
        what = str(data.get("key", ""))
        mine = [p for a in tale.given for p in split(a)]
        if op == "cancel" and any(key(p) == what for p in mine):
            tale.given = [p for p in mine if key(p) != what]
            tale.vetoed.discard(what)                   # back to what the steward would do
            tale.redo()
        elif op == "cancel":
            tale.vetoed.add(what)
        else:
            tale.vetoed.discard(what)
    elif op == "fight":
        actions = _several(data, FIGHT, "That is not a battle order.")
        if refused := next((r["said"] for r in plain_orders.apply(draft(tale).view, actions) if not r["ok"]), ""):
            raise plain_orders.BadAction(refused)
        for action in actions:
            tale.mind.setdefault("tactics", {}).setdefault(str(action["who"]), {})[key(action)] = action
        tale.keep()
    elif op in ("join", "leave"):
        who, lead = data.get("who"), data.get("lead")
        heads = {c.number: c for c in tale.match.view().orders.commanders}
        if who not in heads or op == "join" and (lead not in heads or lead == who):
            raise plain_orders.BadAction("That commander is not there any more.")
        teams = tale.mind.setdefault("armies", {})
        teams.pop(str(who), None)
        if op == "join":
            teams = tale.mind["armies"] = {w: n for w, n in teams.items() if n != who} | {str(who): lead}   # nobody follows a follower
            if not tale.mind.get("tactics", {}).get(str(who)):      # behind the soldiers, not among them
                place = {"do": "battle place", "who": who, "order": "cast spells" if game_tables.kind(heads[who].unit.kind).mage else "stay behind troops",
                         "target": "none", "x": -14, "y": 0}
                tale.mind.setdefault("tactics", {})[str(who)] = {key(place): place}
            tale.given = [a for a in tale.given if a.get("who") != who or a["do"] in SIDE_JOBS]
            tale.redo()
        tale.keep()
    elif op == "fight as before":
        tale.mind.get("tactics", {}).pop(str(data.get("who")), None)
        tale.keep()
    else:
        raise plain_orders.BadAction("There is nothing like that on the desk.")


def _several(data: dict, allowed, problem: str) -> list[dict]:
    actions = data.get("do")
    actions = actions if isinstance(actions, list) else [actions]
    if not actions or not all(isinstance(a, dict) and a.get("do") in allowed for a in actions):
        raise plain_orders.BadAction(problem)
    return actions


def _leaders(tale, view) -> dict[int, int]:
    """Commanders whom the player put in someone's army, and that leader."""
    alive = {c.number for c in view.orders.commanders}
    return {int(w): lead for w, lead in tale.mind.get("armies", {}).items() if int(w) in alive and lead in alive}


def _follow(tale, now: Draft) -> list[dict]:
    """Those who were put in an army do what its leader does, or catch up with it."""
    v, out = now.view, []
    where = {c.number: c.unit.province for c in v.orders.commanders}
    told = {a["who"]: a for r in now.rows if "who" in (a := r["do"]) and r["ok"] and not r["off"] and a["do"] not in QUIET + SIDE_JOBS}
    for who, lead in _leaders(tale, v).items():
        if who in told:
            continue
        order, here = told.get(lead, {}), where[who]
        if where[lead] != here:
            step = v.paths(where[lead]).get(here)
            order = {"do": "move", "to": step[1]} if step else {"do": "defend"}
        elif order.get("do") not in ("move", "sneak", "attack here", "storm", "break siege"):
            order = {"do": "research"} if v.reports[here].lab else {"do": "defend"}
        out.append({**order, "who": who})
    return out


# as data for the page

def page(tale) -> dict:
    """The whole desk. It is kept until something on it changes, so going between the views takes no time."""
    same = _state(tale, tale.given, sorted(tale.vetoed), tale.mind)
    if not tale.laid_out or tale.laid_out[0] != same:
        tale.laid_out = same, _page(tale)
    return tale.laid_out[1]


def _page(tale) -> dict:
    now = draft(tale)
    v, f = now.view, now.view.orders
    start = tale.match.view() if not tale.given else None
    lead = {c.number: c for c in f.commanders}
    rows, merged = [], {}
    for r in now.rows:
        a = r["do"]
        if a["do"] in QUIET:
            continue
        if a["do"] == "hire" and r["key"] in merged and not r["off"]:       # called up in two goes
            old = merged[r["key"]]
            part = "commanders" if "commanders" in a else "troops"
            for k, n in a[part].items():
                old["do"][part][k] = old["do"][part].get(k, 0) + n
            continue
        row = merged[r["key"]] = r | {"do": deepcopy(a)}
        rows.append(row)
    team: dict[int, list] = {}
    for r in rows:
        a = r["do"]
        if a["do"] in ("move", "attack here") and not r["off"] and a.get("to") not in v.mine:
            team.setdefault(a.get("to", 0), []).append(lead.get(a["who"]))
    chances = {}
    for land, group in team.items():
        group = [c for c in group if c]
        if group and land:
            t = win_chances.target(Month(v, memory=tale.mind), group, land)
            if t:
                chances[land] = {"odds": round(t.odds, 2), "words": fight_outcome.odds_words(t.odds, t.sure), "foes": t.foes}
    for r in rows:
        a, who = r["do"], lead.get(r["do"].get("who"))
        r.update(sort=sort(a), text=words(v, a))
        if who:
            r.update(who=who.number, name=who.name, at=who.unit.province, men=len(f.army(who)))
        elif "at" in a:
            r["at"] = a["at"]
        if a.get("to"):
            r["to"] = a["to"]
            if not r["off"] and a["to"] in chances:
                r["chance"] = chances[a["to"]]
    types: dict[int, dict] = {}
    heads = [_commander(tale, now, c, types) for c in f.commanders]
    lands = [_land(v, n, types) for n in sorted(v.mine, key=lambda n: (n != v.home, not v.reports[n].fort, n))]
    return {"month": f.turn, "gold": (start or tale.match.view()).orders.gold, "left": f.gold, "income": land_production.income(v),
            "forts": _forts(now), "orders": rows, "commanders": heads, "lands": lands, "types": types, "names": v.names,
            "study": f.study_plan, "goal": (tale.mind.get("goal") or [""])[0], "yours": len(tale.given) + len(tale.vetoed),
            "words": {"order": list(order_codes.BATTLE), "target": list(order_codes.TARGETS), "formation": list(order_codes.FORMATIONS),
                      "script": list(order_codes.SCRIPT), "x": order_codes.SQUAD_X, "y": order_codes.SQUAD_Y}}


def sort(a: dict) -> str:
    do = a["do"]
    if do in ("move", "sneak", "attack here", "storm", "break siege", "raid", "pillage", "patrol", "defend"):
        return "march"
    if do in ("build fort", "build lab", "build temple", "raise defence"):
        return "build"
    if do in ("hire", "bid"):
        return "hire"
    if do in ("study", "research", "cast", "forge", "empower", "search", "alchemy", *SIDE_JOBS):
        return "magic"
    return "other"


def words(view, a: dict) -> str:
    """An order in a few words, without who gets it."""
    do, place = a["do"], lambda n: view.names.get(n) or f"province {n}"                         # noqa: E731
    if do == "move":
        return f"{'marches to' if a['to'] in view.mine else 'attacks'} {place(a['to'])}"
    if do == "sneak":
        return f"sneaks to {place(a['to'])}"
    if do == "hire":
        return ", ".join(f"{n} {game_tables.kind(int(k)).name}" for part in ("commanders", "troops") for k, n in (a.get(part) or {}).items())
    if do == "raise defence":
        return f"local guard raised to {a['level']}"
    if do == "cast":
        return f"casts {game_tables.spell(a['spell']).name}" + (f" on {place(a['to'])}" if a.get("to") else "")
    if do in ("forge", "equip", "unequip"):
        return f"{ {'forge': 'forges', 'equip': 'takes', 'unequip': 'gives back'}[do]} {game_tables.item(a['item']).name}"
    if do == "study":
        return "study " + ", then ".join(a["schools"])
    if do == "bid":
        name = next((c.name for c in view.companies if c.number == a["company"]), "a company")
        return f"bid {a['gold']} gold for {name}"
    if do in ("build fort", "build lab", "build temple"):
        return {"build fort": "works on the fort" if view.reports and any(
            c.number == a["who"] and view.reports[c.unit.province].building for c in view.orders.commanders) else "begins a fort",
            "build lab": "builds a laboratory", "build temple": "builds a temple"}[do]
    if do in PLAIN:
        return PLAIN[do]
    rest = [str(v) for k, v in a.items() if k not in ("do", "who", "at")]
    return " ".join([do, *rest])


def _type(types: dict, number: int) -> int:
    if number not in types:
        k = game_tables.kind(number)
        strikes, shots = k.blows
        types[number] = {"name": k.name, "health": k.health, "protection": round(k.cover[0]), "attack": k.attack, "defence": k.defence,
                         "morale": k.morale, "moves": k.map_move, "gear": k.gear, "worth": round(unit_strength.worth(number)),
                         "role": "rides" if k.value(game_tables.MOUNT) > 0 else "shoots" if shots > strikes / 3 else "fights",
                         "sacred": k.sacred, "flies": k.flies}
    return number


def _units(types: dict, units) -> list[dict]:
    return [{"id": _type(types, k), "count": n} for k, n in Counter(u.kind for u in units).most_common()]


def _commander(tale, now: Draft, c, types: dict) -> dict:
    v, f = now.view, now.view.orders
    kind, plan = game_tables.kind(c.unit.kind), f.battle_plan(c)
    _type(types, c.unit.kind)
    spells = [{"id": s.number, "name": s.name, "gems": s.gems, "needs": s.needs} for s in f.spells
              if not s.ritual and s.needs and asking.strong(f, c, s.needs)]
    squads = [{"squad": i, "units": _units(types, units), **plan["squads"][i]} for i, units in enumerate(f.squads(c)) if units]
    return {"id": c.number, "name": c.name, "kind": c.unit.kind, "type": kind.name, "at": c.unit.province,
            "god": c.name == v.gods.get(f.nation), "mage": kind.mage, "magic": f.levels(c), "leads": situation.leads(v, c),
            "men": len(f.army(c)), "order": situation.order_words(c), "to": c.target if c.order in (order_codes.MOVE, order_codes.HIDE) else 0,
            "health": [c.unit.health, kind.health], "items": [game_tables.item(i).name for i in f.worn(c).values() if i > 0],
            "wounds": f.afflictions(c.unit), "squads": squads, "stand": plan["stand"], "script": plan["script"],
            "spells": sorted(spells, key=lambda s: s["name"]), "yours": str(c.number) in tale.mind.get("tactics", {}),
            "with": _leaders(tale, v).get(c.number),
            "strength": round(unit_strength.army(v, [c]))}


def _land(view, n: int, types: dict) -> dict:
    now, f = view.reports[n], view.orders
    can = recruitable_units.hiring(view, n)
    month = land_production.left(view, n, land_production.means(view, n)) if can["troops"] else None
    queue = f.provinces[n]
    return {"id": n, "name": view.names.get(n) or f"Province {n}", "home": n == view.home,
            "fort": (situation.FORTS[now.fort] if now.fort < len(situation.FORTS) else "fort") if now.fort else "",
            "building": now.months or 1 if now.building else 0, "lab": bool(now.lab), "temple": bool(now.temple), "throne": now.throne or 0,
            "population": now.population or 0, "unrest": now.unrest or 0, "defence": f.facts(n)["defence"],
            "left": {"resources": max(0, round(month.arms)), "points": max(0, round(month.points)), "sacred": max(0, month.holy)} if month else None,
            "idle": _units(types, situation.idle_troops(view, n)),
            "queue": {part: dict(Counter(k for k, _ in getattr(queue, part))) for part in ("commanders", "troops")},
            "can": {part: [{"id": _type(types, k), "gold": price, "resources": game_tables.kind(k).arms, "points": game_tables.kind(k).points}
                           for k, price in kinds.items()] for part, kinds in can.items()}}


def _forts(now: Draft) -> dict:
    """What there is, what the steward wants, and what is in the way."""
    v, bot = now.view, now.bot
    have = buildings.forts(v)
    m = bot.month
    want = len(have) + (many_mages.places_to_come(m) if many_mages.MAGES(m) else int(building.wants_first_fort(m)))
    begun = [r for r in now.rows if r["do"]["do"] == "build fort" and r["ok"] and not r["off"]]
    goals = list(bot.memory.get("masons", {}).values()) or [bot.memory.get("site")]
    if len(have) >= want:
        why = "enough for now"
    elif any(not v.reports[c.unit.province].building for r in begun for c in v.orders.commanders if c.number == r["do"]["who"]):
        why = "the next one is begun this month"
    elif not (sites := buildings.fort_sites(v)):
        why = "no good place for the next one yet"
    elif v.orders.gold < (cost := fort_types.price(v.orders.nation)):
        why = f"not enough gold for the next one: {v.orders.gold} of {cost}"
    elif not building.known_masons(bot.memory):
        why = "waiting for a builder"
    else:
        why = f"a builder is on the way to {v.names.get(next((n for n in goals if n in sites), sites[0]))}"
    return {"have": sum(bool(v.reports[n].fort) for n in have), "building": sum(bool(v.reports[n].building) for n in have), "want": want,
            "why": why, "saving": bot.month.saving}


def options(tale, who: int) -> dict:
    """What one commander could be told instead. The player's gold comes before the steward's plans, so it counts as unspent."""
    v = tale.view
    c = next((c for c in v.orders.commanders if c.number == who), None)
    if not c:
        raise plain_orders.BadAction("That commander is not there any more.")
    out = asking.commander_options(v, c)
    around = {}
    for row in out["can"]:
        for n in row.get("to", []) if isinstance(row.get("to"), list) else []:
            now = v.reports.get(n)
            around[n] = {"name": v.names.get(n) or f"Province {n}", "mine": n in v.mine,
                         "holder": situation.nation_name(now.holder) if now and now.holder is not None else "unknown",
                         "seen": round(v.averages.get(n, now.scouted.units)) if now and now.scouted else None}
    return out | {"places": around}
