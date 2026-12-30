"""One recorded month as plain data for the pages: what its player saw, owned and ordered. Every number is read from the turn file, or worked
out by the same questions the bot asks.

    month(game, 4)          # the fifth recorded month of a `Recording`, as a dictionary for JSON
    terrain(bits)           # the kind of ground, in words

Battles are those that were fought just before the month began, as the game shows them. Whoever is told of a month's end finds it in the next.
"""
from __future__ import annotations

import re
from collections import Counter

from ..battles import battle_log
from ..bot.questions import land_production, situation
from ..dominions import constants, game_tables, order_codes, order_file
from .recording import Recording

GROUND = ((constants.SEA, "sea"), (constants.DEEP, "deep"), (constants.CAVE, "cave"), (constants.MOUNTAINS, "mountains"), (constants.HIGHLAND, "highland"),
          (constants.SWAMP, "swamp"), (constants.WASTE, "waste"), (constants.FOREST, "forest"), (constants.FARM, "farmland"), (constants.FRESH_WATER, "fresh water"))
ON_THE_WAY = {order_codes.MOVE, order_codes.HIDE, order_codes.MOVE_AND_PATROL, order_codes.SNEAK_AND_ATTACK, order_codes.RAID}
EFFECT, GOLD = "##EFF", re.compile(r"^Gold \+?(-?\d+)", re.M)
TAX = re.compile(r"Tax [+-]")


def terrain(bits: int) -> str:
    words = [word for bit, word in GROUND if bits & bit]
    size = "large " if bits & constants.LARGE else "small " if bits & constants.SMALL else ""
    if constants.MOUNTAINS & bits and constants.HIGHLAND & bits:
        words.remove("highland")
    return size + (", ".join(words) or "plains")


def month(game: Recording, i: int) -> dict:
    begins, record = game.seen(i), game.months[i]
    view, _ = game.ordered(i)
    f = view.orders
    over = "given" not in record
    after = game.seen(i + 1) if i + 1 < len(game.months) else None
    out = {"month": f.turn, "over": over, "home": view.home, "gold": gold(game, i), "gems": {p: n for p, n in begins.orders.gems.items() if n},
           "research": {"levels": f.research, "plan": f.study_plan}, "treasury": [game_tables.item(n).name for n in f.treasury],
           "lands": {n: land(view, n, after) for n in known(view)}, "commanders": [commander(view, c) for c in f.commanders], "loose": loose(view),
           "messages": messages(begins), "battles": [battle(view, b) for b in (game.months[i - 1].get("battles", []) if i else [])]}
    if "truth" in record:
        out["truth"] = {n: sorted(kinds.items(), key=lambda x: -x[1]) for n, kinds in record["truth"].items()}
    return out


# gold

def gold(game: Recording, i: int) -> dict:
    """The month's money: how it came to what was there, and what it went for. What the income and the events do not explain is the upkeep: the
    game writes no number of its own into the file."""
    begins = game.seen(i)
    view, done = game.ordered(i)
    nation, start = begins.orders.nation, begins.orders.gold
    rows = begins.scores.get(nation)
    out: dict = {"start": start, "spent": bills(view, done), "left": start - sum(d["paid"] for d in done if d["ok"])}
    if i:
        told = [(n, "\n".join(effects(n))) for n in begins.news]
        events = [{"gold": int(m[1]), "land": place(n), "text": head(n)[1] or head(n)[0]} for n, did in told for m in [GOLD.search(did)] if m]
        taxes = [{"land": place(n), "text": head(n)[1] or head(n)[0]} for n, did in told if TAX.search(did)]
        before = game.months[i - 1].get("left", 0)
        out |= {"before": before, "income": rows[-1].income if rows else None, "events": events, "taxes": taxes}
        if rows:
            out["upkeep"] = before + rows[-1].income + sum(e["gold"] for e in events) - start
    return out


def bills(view, done: list[dict]) -> list[dict]:
    """What each thing bought cost, one row for each sort of soldier in each land. Whoever was taken out of a queue again is not in there."""
    hired: Counter = Counter()
    rows, at = [], {c.number: c.unit.province for c in view.orders.commanders}
    for d in done:
        order = d["do"]
        if not d["ok"]:
            continue
        if order["do"] in ("hire", "unhire"):
            sign = 1 if order["do"] == "hire" else -1
            for part in ("commanders", "troops"):
                for kind, many in (order.get(part) or {}).items():
                    hired[order["at"], part, int(kind)] += sign * many
        elif d["paid"]:
            what = {"raise defence": "defence", "bid": "mercenaries"}.get(order["do"], "building" if order["do"].startswith("build") else "other")
            rows.append({"what": what, "land": order.get("at") or at.get(order.get("who"), 0), "text": d["said"], "gold": d["paid"]})
    return [{"what": part, "land": land, "kind": kind, "count": n, "gold": n * game_tables.gold(kind, part == "commanders")} for (land, part, kind), n in hired.items() if n] + rows


# lands

def names(turn: bytes) -> dict[int, str]:
    """What each land is called in this game. The map file names only some of them."""
    return {n: order_file.readable(bytes(c ^ order_file.MASK for c in r[4:r.index(order_file.MASK, 4)])) for n, r in order_file._provinces(order_file._opened(turn)).items()}


def known(view) -> list[int]:
    return [n for n, r in view.reports.items() if r.seen or r.scouted or r.throne]


def land(view, n: int, after=None) -> dict:
    now, own = view.reports[n], n in view.mine
    out = {"holder": now.holder}
    for key in ("lab", "temple", "fort", "unrest", "population", "defence", "strength", "throne", "building", "months"):
        if (value := getattr(now, key)) is not None and (value or own and key in ("unrest", "defence", "strength")):
            out[key] = value
    if now.strength:
        out["faith"] = now.faith
    if now.scales:
        out["scales"] = {k: v for k, v in now.scales.items() if v}
    if now.sites:
        out["sites"] = [{"name": s.name, "gems": s.gems, "gold": s.gold} for s in map(game_tables.site, now.sites)]
    if now.scouted:
        out["scouted"] = {"units": now.scouted.units, "kinds": list(now.scouted.kinds), "text": now.scouted.text}
    if own:
        f = view.orders
        out |= {"defence": f.facts(n)["defence"], "income": land_production.tax(view, n), "raise": recruiting(view, n, after)}
    elif now.resources is not None:
        out["ground"] = now.resources
    return out


def recruiting(view, n: int, after=None) -> dict:
    """What the land has for recruits this month, what its queue asks for, and who of the queue still waits in *after*, the next month. Without
    that month it is worked out, and "sure" is False. Recruitment points of soldiers are our estimate: see `game_tables.Kind.points`."""
    have, places = land_production.means(view, n), land_production.places(view, n)
    heads, bodies = land_production.needs(view, n)
    queue, later, sure = view.orders.provinces[n], after and after.orders.provinces.get(n), True
    if later:
        late_heads, late_bodies = Counter(k for k, _ in later.commanders), Counter(k for k, _ in later.troops)
    else:
        sure, left, late_heads = False, places, Counter()
        for (kind, _), need in zip(queue.commanders, heads):
            left -= need.points
            late_heads[kind] += left < 0
        late_bodies = Counter(land_production.equipped(view, n, have)[1])
    all_heads, all_bodies = (Counter(k for k, _ in part) for part in (queue.commanders, queue.troops))
    return {"arms": [sum(k.arms for k in heads + bodies), round(have.arms)], "points": [sum(k.points for k in bodies), round(have.points)],
            "holy": [sum(k.holy for k in heads + bodies), have.holy], "places": [sum(k.points for k in heads), places], "sure": sure,
            **{part: [[k, many - late[k], late[k]] for k, many in every.items()]
               for part, every, late in (("commanders", all_heads, late_heads), ("troops", all_bodies, late_bodies))}}


# who stands where

def soldier(f, u) -> list:
    """[type, health, experience, wounds]: one row for each man, so rows are short."""
    return [u.kind, u.health, f.experience(u), f.afflictions(u)]


def commander(view, c) -> dict:
    f = view.orders
    plan, squads = f.battle_plan(c), [situation.counted(s) for s in f.squads(c)]
    kind, health, xp, wounds = soldier(f, c.unit)
    out = {"id": c.number, "name": c.name, "kind": kind, "at": max(0, c.unit.province), "health": health, "xp": xp, "wounds": wounds, "magic": f.levels(c), "gems": f.carried(c),
           "items": [game_tables.item(n).name for n in f.worn(c).values()], "order": order(c), "stand": plan["stand"], "script": [step(s) for s in plan["script"]],
           "squads": [{**how, "men": [soldier(f, u) for u in men]} for how, men in zip(plan["squads"], squads) if men]}
    if c.order in ON_THE_WAY and c.target > 0 and c.target != c.unit.province:
        out["to"] = c.target
    return out


def step(what: int | str) -> str:
    return "" if what == "nothing" else what if isinstance(what, str) else game_tables.spell(what).name


def order(c) -> str:
    """This month's order. Where it goes is told apart, in "to"."""
    words = situation.order_words(c)
    if c.order == order_codes.HIDE and 0 < c.target != c.unit.province:
        return "sneak"
    if c.order in (order_codes.CAST, order_codes.CAST_MONTHLY) and c.target > 0:
        return f"{words}: {game_tables.spell(c.target).name}"
    if c.order in (order_codes.FORGE, order_codes.FORGE_MONTHLY) and c.target > 0:
        return f"{words}: {game_tables.item(c.target).name}"
    return words


def loose(view) -> dict[int, list]:
    """The soldiers in each land who have no leader."""
    f, out = view.orders, {}
    heads = {c.unit.number for c in f.commanders}
    for u in situation.counted(f.units.values()):
        if u.squad == -1 and u.number not in heads and u.province > 0:
            out.setdefault(u.province, []).append(soldier(f, u))
    return out


# what the month began with

def place(n) -> int:
    """The land a message is about. Where it names somebody or a battle first, the land comes second."""
    return max(0, n.values[1] if n.sort in (2, 4) else 0 if n.sort in (0, 7) else n.values[0])


def head(n) -> tuple[str, str]:
    """A message's first line, and the rest without the codes for what the event did."""
    text = n.text.split(EFFECT)[0].strip()
    first, _, rest = text.partition("\n")
    return first.strip(), rest.strip()


def effects(n) -> list[str]:
    """What an event did, as the game notes it below the text: "Gold +97". A loss is written "+-63" there."""
    return [e.strip().replace("+-", "-") for part in n.text.split(EFFECT)[1:] for e in part.split("\n") if e.strip()]


def messages(view) -> list[dict]:
    out = []
    for n in view.news:
        title, text = head(n)
        did = effects(n)
        out.append({"sort": situation.SORTS.get(n.sort, ""), "title": title, "text": text, "land": place(n), **({"effects": did} if did else {}),
                    **({"from": n.sender} if n.sender > 0 else {})})
    return out


def battle(view, b) -> dict:
    """Who met whom: of each type how many stood there at the start and how many died. The province's own defence is in no turn file, so
    its types have only the names from the log."""
    everybody, sides = {u.number: u for u in b.units}, {}
    # the dead by side and by who they were: a leader's number, a type and whether it carries or serves another, or only a name
    leaders, dead = {c.unit.number: c.name for c in b.leaders}, Counter()
    for r in b.rounds:
        for name, number, *_ in r.deaths:
            if not battle_log.SCENERY.search(name):
                known = everybody.get(number)
                dead[(b.whose(name, number), number if number in leaders else (known.kind, bool(known.rider)) if known else name)] += 1
    for side, nation in (("attacker", b.attacker), ("defender", b.defender)):
        men = [u for u in situation.counted(b.units) if u.owner == nation]
        rows = Counter(u.kind for u in men if u.number not in leaders)
        guards = b.guards if side == "defender" else {}
        heads = [u for u in men if u.number in leaders]
        beside = Counter(u.kind for u in b.units if u.owner == nation and u.rider and u.number not in leaders)      # mounts and crews
        told = {(side, k) for k in [*((k, False) for k in rows), *((k, True) for k in beside), *guards, *(u.number for u in heads)]}
        sides[side] = {"nation": nation, "men": len(men) + sum(guards.values()), "died": b.lost(side),
                       "types": [[k, n, dead[side, (k, False)]] for k, n in rows.most_common()], "beside": [[k, n, dead[side, (k, True)]] for k, n in beside.most_common()],
                       "guards": [[name, n, dead[side, name]] for name, n in guards.items()],
                       "leaders": [[leaders[u.number], u.kind, dead[side, u.number]] for u in heads],
                       "others": [[game_tables.kind(k[0]).name if isinstance(k, tuple) else leaders.get(k, k), n] for (whose, k), n in dead.items()
                                  if whose == side and (whose, k) not in told]}
    return {"land": b.province, "winner": b.winner, "rounds": len(b.rounds), "sides": sides}


def nations(view) -> dict[int, dict]:
    """Everybody in the game, as the window with all pretenders lists them."""
    return {n: {"name": game_tables.nation(n).name} for n in sorted({view.orders.nation, *view.gods})}
