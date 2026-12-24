"""The month's orders laid out before they are sent, as data that a page can show and change.

The steward drafts the whole month on a copy. What the player cancels is left out, what they order comes first, and how they
want an army to fight is put on top. The month then ends with exactly these orders.
"""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
from dataclasses import dataclass, field

from ..players import brief, codes, gamedata, plans, steward
from ..players.bots import Bot
from ..players.orders import FORT_GOLD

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
    from .tale import COURSES
    bot = Bot(COURSES[tale.course()].temper, tale.match.about.get("tale", 1), deepcopy(tale.mind) if mind is None else mind)
    bot.turn(tale.match.view(), busy(tale.given))
    out = Draft(tale.match.view(), bot, [{"key": key(p), "do": p, "by": "you", "ok": True, "said": "", "off": False}
                                         for a in tale.given for p in split(a)])
    for a in bot.given:
        parts = split(a)
        stay = [p for p in parts if key(p) not in tale.vetoed]
        done = brief.apply(out.view, stay)
        said = iter(done)
        for p in parts:
            off = key(p) in tale.vetoed
            r = {"ok": True, "said": ""} if off else next(said)
            out.rows.append({"key": key(p), "do": p, "by": "steward", "ok": r["ok"], "said": r["said"], "off": off})
    for a in tactics(tale, out.view):
        r = brief.apply(out.view, [a])[0]
        out.rows.append({"key": key(a), "do": a, "by": "you", "ok": r["ok"], "said": r["said"], "off": False})
    return out


def tactics(tale, view) -> list[dict]:
    """How the player wants their armies to fight. It stays until they change it, for as long as the commander lives."""
    alive = {c.number for c in view.orders.commanders}
    kept = tale.mind.get("tactics", {})
    return [a for who in sorted(kept, key=int) if int(who) in alive
            for a in sorted(kept[who].values(), key=lambda a: FIGHT.index(a["do"]))]


def change(tale, op: str, data: dict) -> None:
    """One thing the player did on the page."""
    if op == "order":
        action = data.get("do")
        if not isinstance(action, dict) or action.get("do") not in brief.ACTIONS:
            raise brief.BadAction("That is not an order.")
        kept, vetoed = list(tale.given), set(tale.vetoed)
        parts = split(action)
        keys = {key(p) for p in parts}
        tale.given = [p for a in kept for p in split(a) if key(p) not in keys] + parts
        tale.vetoed |= {k for k in keys if k.startswith("hire")}        # their number instead of the steward's, not on top of it
        refused = tale.redo()
        if refused:
            tale.given, tale.vetoed = kept, vetoed
            tale.redo()
            raise brief.BadAction(refused)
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
        action = data.get("do")
        if not isinstance(action, dict) or action.get("do") not in FIGHT:
            raise brief.BadAction("That is not a battle order.")
        now = draft(tale)
        result = brief.apply(now.view, [action])[0]
        if not result["ok"]:
            raise brief.BadAction(result["said"])
        tale.mind.setdefault("tactics", {}).setdefault(str(action["who"]), {})[key(action)] = action
        tale.keep()
    elif op == "fight as before":
        tale.mind.get("tactics", {}).pop(str(data.get("who")), None)
        tale.keep()
    else:
        raise brief.BadAction("There is nothing like that on the desk.")


# as data for the page

def page(tale) -> dict:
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
            t = next((t for t in steward.targets(v, group, tale.mind.get("guard", {})) if t.land == land), None)
            if t:
                chances[land] = {"odds": round(t.odds, 2), "words": steward.odds_words(t.odds, t.sure), "foes": t.foes}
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
    return {"month": f.turn, "gold": (start or tale.match.view()).orders.gold, "left": f.gold, "income": plans.income(v),
            "forts": _forts(now), "orders": rows, "commanders": heads, "lands": lands, "types": types, "names": v.names,
            "study": f.study_plan, "goal": (tale.mind.get("goal") or [""])[0], "yours": len(tale.given) + len(tale.vetoed),
            "words": {"order": list(codes.BATTLE), "target": list(codes.TARGETS), "formation": list(codes.FORMATIONS),
                      "script": list(codes.SCRIPT), "x": codes.SQUAD_X, "y": codes.SQUAD_Y}}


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
        return ", ".join(f"{n} {gamedata.kind(int(k)).name}" for part in ("commanders", "troops") for k, n in (a.get(part) or {}).items())
    if do == "raise defence":
        return f"local guard raised to {a['level']}"
    if do == "cast":
        return f"casts {gamedata.spell(a['spell']).name}" + (f" on {place(a['to'])}" if a.get("to") else "")
    if do in ("forge", "equip", "unequip"):
        return f"{ {'forge': 'forges', 'equip': 'takes', 'unequip': 'gives back'}[do]} {gamedata.item(a['item']).name}"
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
        k = gamedata.kind(number)
        strikes, shots = k.blows
        types[number] = {"name": k.name, "health": k.health, "protection": round(k.cover[0]), "attack": k.attack, "defence": k.defence,
                         "morale": k.morale, "moves": k.map_move, "gear": k.gear, "worth": round(steward.worth(number)),
                         "role": "rides" if k.value(gamedata.MOUNT) > 0 else "shoots" if shots > strikes / 3 else "fights",
                         "sacred": k.sacred, "flies": k.flies}
    return number


def _units(types: dict, units) -> list[dict]:
    return [{"id": _type(types, k), "count": n} for k, n in Counter(u.kind for u in units).most_common()]


def _commander(tale, now: Draft, c, types: dict) -> dict:
    v, f = now.view, now.view.orders
    kind, plan = gamedata.kind(c.unit.kind), f.battle_plan(c)
    _type(types, c.unit.kind)
    spells = [{"id": s.number, "name": s.name, "gems": s.gems} for s in f.spells
              if not s.ritual and s.needs and brief._strong(f, c, s.needs)]
    squads = [{"squad": i, "units": _units(types, units), **plan["squads"][i]} for i, units in enumerate(f.squads(c)) if units]
    return {"id": c.number, "name": c.name, "kind": c.unit.kind, "type": kind.name, "at": c.unit.province,
            "god": c.name == v.gods.get(f.nation), "mage": kind.mage, "magic": f.levels(c), "leads": brief.leads(v, c),
            "men": len(f.army(c)), "order": brief.order_words(c), "to": c.target if c.order in (codes.MOVE, codes.HIDE) else 0,
            "health": [c.unit.health, kind.health], "items": [gamedata.item(i).name for i in f.worn(c).values() if i > 0],
            "wounds": f.afflictions(c.unit), "squads": squads, "stand": plan["stand"], "script": plan["script"],
            "spells": sorted(spells, key=lambda s: s["name"]), "yours": str(c.number) in tale.mind.get("tactics", {}),
            "strength": round(steward.strength(v, [c]))}


def _land(view, n: int, types: dict) -> dict:
    now, f = view.reports[n], view.orders
    can = brief.hiring(view, n)
    month = steward.left(view, n, steward.means(view, n)) if can["troops"] else None
    queue = f.provinces[n]
    return {"id": n, "name": view.names.get(n) or f"Province {n}", "home": n == view.home,
            "fort": (brief.FORTS[now.fort] if now.fort < len(brief.FORTS) else "fort") if now.fort else "",
            "building": now.months or 1 if now.building else 0, "lab": bool(now.lab), "temple": bool(now.temple), "throne": now.throne or 0,
            "population": now.population or 0, "unrest": now.unrest or 0, "defence": f.facts(n)["defence"],
            "left": {"resources": max(0, round(month.arms)), "points": max(0, round(month.points)), "sacred": max(0, month.holy)} if month else None,
            "idle": _units(types, brief.idle_troops(view, n)),
            "queue": {part: dict(Counter(k for k, _ in getattr(queue, part))) for part in ("commanders", "troops")},
            "can": {part: [{"id": _type(types, k), "gold": price, "resources": gamedata.kind(k).arms, "points": gamedata.kind(k).points}
                           for k, price in kinds.items()] for part, kinds in can.items()}}


def _forts(now: Draft) -> dict:
    """What there is, what the steward wants, and what is in the way."""
    v, bot = now.view, now.bot
    have = plans.forts(v)
    want = plans.forts_wanted(v, bot.temper.forts, bot.temper.mages)
    begun = [r for r in now.rows if r["do"]["do"] == "build fort" and r["ok"] and not r["off"]]
    site = bot.memory.get("site")
    if len(have) >= want:
        why = "enough for now"
    elif any(not v.reports[c.unit.province].building for r in begun for c in v.orders.commanders if c.number == r["do"]["who"]):
        why = "the next one is begun this month"
    elif not (sites := plans.fort_sites(v)):
        why = "no good place for the next one yet"
    elif v.orders.gold < FORT_GOLD:
        why = f"saving for the next one: {v.orders.gold} of {FORT_GOLD} gold"
    elif not bot.memory.get("mason"):
        why = "waiting for a builder"
    else:
        why = f"a builder is on the way to {v.names.get(site if site in sites else sites[0])}"
    return {"have": sum(bool(v.reports[n].fort) for n in have), "building": sum(bool(v.reports[n].building) for n in have), "want": want,
            "why": why, "saving": bot.saving}


def options(tale, who: int) -> dict:
    """What one commander could be told instead. The player's gold comes before the steward's plans, so it counts as unspent."""
    v = tale.view
    c = next((c for c in v.orders.commanders if c.number == who), None)
    if not c:
        raise brief.BadAction("That commander is not there any more.")
    out = brief.commander_options(v, c)
    around = {}
    for row in out["can"]:
        for n in row.get("to", []) if isinstance(row.get("to"), list) else []:
            now = v.reports.get(n)
            around[n] = {"name": v.names.get(n) or f"Province {n}", "mine": n in v.mine,
                         "holder": brief.nation_name(now.holder) if now and now.holder is not None else "unknown",
                         "seen": round(v.averages.get(n, now.scouted.units)) if now and now.scouted else None}
    return out | {"places": around}
