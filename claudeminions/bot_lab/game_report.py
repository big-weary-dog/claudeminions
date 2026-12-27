"""A recorded game as a page to read: month by month what one nation saw, what it did and why, and how its battles went.

    game = trial.play(world, seed, months, {}, traced=True)     # or one out of a file in out/expansion
    chapters(game, nation, names)                               # the whole story as plain data
    page(game, nation, world)                                   # one HTML file with the map in it

Games recorded before `sight` existed have no scouting reports. They can still be read: the lands are then worked out from the attacks that
were won, and "sure" is False in the months where that does not add up to the number of lands the game counted.
Used by scripts/write_game_report.py.
"""
from __future__ import annotations

import base64
import html
import json
from collections import defaultdict
from pathlib import Path

from ..bot.questions import situation
from ..dominions import game_tables
from ..dominions.hosted_game import Ground
from ..text_adventure import painted_map
from . import soldier_trace

PAGE = Path(__file__).with_name("game_report.html")
SPENT = ("soldiers", "captains", "mages", "buildings", "mercenaries")
STUCK = ("taken", "weak", "none", "dear", "shuffle", "rival", "patrol")     # an army with this reason did nothing for the expansion
BIG = 12                        # soldiers from which on an army counts as one that should do something
EASY = 0.9                      # a fight that half of the army wins this surely had too many soldiers in it


def counted(kinds: dict, leaders: list[int] = ()) -> list[list]:
    """[[how many, name of the type]], most first, without the *leaders*. Two types can have the same name."""
    out: dict[str, int] = defaultdict(int)
    for k, n in kinds.items():
        out[game_tables.kind(int(k)).name] += n
    for k in leaders:
        out[game_tables.kind(k).name] -= 1
    return sorted(([n, name] for name, n in out.items() if n > 0), key=lambda x: -x[0])


def battle(f: dict, chance: float | None, joint: int) -> dict:
    """An attack in short: who met whom, what the bot had expected, and what it cost."""
    theirs = counted(f["theirs"], f["chiefs"])
    ours = counted(f["ours"])
    return {"land": f.get("land"), "won": f["won"], "foe": situation.nation_name(f["foe"]) if f["foe"] else "independents", "chance": chance, "armies": joint,
            "ours": ours, "theirs": theirs, "men": sum(n for n, _ in ours), "foes": sum(n for n, _ in theirs), "chiefs": len(f["chiefs"]),
            "fell": sorted(([n, name] for name, n in f["fell"].items()), key=lambda x: -x[0]), "lost": sum(f["fell"].values()), "slain": f.get("slain"),
            "rounds": f.get("rounds"), "seen": f["seen"] or None, "guess": round(f["likely"]), "scouted": f["kinds"]}


def armies(month: dict) -> list[dict]:
    """The armies of a month. Those who go to the same land together are one."""
    groups: dict[tuple, list] = defaultdict(list)
    for p in month["parties"]:
        alone = p["why"] not in ("attack", "meet", "wait") or not p["goal"]
        groups[("alone", p["who"]) if alone else (p["why"], p["goal"], p["at"])].append(p)
    out = []
    for lot in groups.values():
        first = max(lot, key=lambda p: p["men"])
        aim = first["goal"] or first["to"]
        now = next((x for p in lot for x in (p["now"], p["best"]) if x and x[0] == aim), None)
        out.append({"who": [p["name"] for p in lot], "men": sum(p["men"] for p in lot), "at": first["at"], "to": first["to"], "goal": first["goal"], "why": first["why"],
                    "does": soldier_trace.DOING.get(first["why"], first["why"]), "chance": now[2] if now else None, "health": min(p["health"] for p in lot), "half": first.get("half", 0),
                    "end": first.get("end"), "others": [] if first["why"] == "attack" else [[x[0], x[5], x[2], x[7]] for x in first["passed"]]})
    return sorted(out, key=lambda a: (a["why"] != "attack", a["why"] in STUCK, -a["men"]))


def notes(month: dict, row: dict, teams: list[dict]) -> list[str]:
    """What a good player would point at in this month. Only plain facts out of the record."""
    out = []
    if stuck := [a for a in teams if a["why"] in STUCK and a["men"] >= BIG]:
        out.append(f"{sum(a['men'] for a in stuck)} soldiers in {len(stuck)} {'army' if len(stuck) == 1 else 'armies'} attacked nothing and were not on their way to an attack.")
    if easy := [a for a in teams if a["why"] == "attack" and a["half"] >= EASY]:
        out.append(f"{len(easy)} {'attack' if len(easy) == 1 else 'attacks'} would have been safe with half the soldiers.")
    if (loose := sum(x["men"] for x in month["loose"])) >= BIG:
        out.append(f"{loose} soldiers had nobody to lead them.")
    if row["left"] >= max(150, 0.25 * row["gold"]):
        out.append(f"{row['left']} of {row['gold']} gold was not spent.")
    return out


def chapters(game: dict, nation: int, names: dict[int, str]) -> list[dict]:
    """One dictionary for each month."""
    rows = {r["month"]: r for r in game["rows"] if r["nation"] == nation}
    fights, out, mine = defaultdict(list), [], set()
    for f in game["fights"]:
        if f["nation"] == nation:
            fights[f["month"]].append(f)
    curve = game["curves"][str(nation)]
    months = sorted((t for t in game.get("trace", []) if t["nation"] == nation), key=lambda t: t["month"])
    for i, t in enumerate(months):
        row, teams, sight = rows[t["month"]], armies(t), t.get("sight")
        mine = {int(n) for n in sight["mine"]} if sight else mine or {t["home"]}
        by_land = {a["to"]: a for a in teams if a["why"] == "attack"}
        told = []
        # an old record does not say where a fight was, but it has the fights in the order of the lands' attackers' odds
        spare = [a for a in by_land.values() if a["end"] in ("won", "lost")]
        for f in fights[t["month"]]:
            men = sum(f["ours"].values())
            a = by_land.get(f.get("land")) or min((a for a in spare if (a["end"] == "won") == f["won"]), key=lambda a: abs(a["men"] + len(a["who"]) - men), default=None)
            if a in spare:
                spare.remove(a)
            told.append(battle(f, a["chance"] if a else None, len(a["who"]) if a else 1) | {"land": a["to"] if a else f.get("land")})
        chance = dict(t.get("weighed") or (t.get("more") or {}).get("as is", []))          # an old record has only the attacks worth making
        near = []
        for n in ([int(x) for x in sight["near"]] if sight else t["beside"]):
            now = sight["near"][str(n)] if sight else {}
            near.append({"land": n, "seen": now.get("seen"), "guess": now.get("guess"), "kinds": now.get("kinds", []), "throne": now.get("throne", False), "fort": now.get("fort", False),
                         "holder": situation.nation_name(now["holder"]) if (now.get("holder") or 0) > 4 else "", "chance": chance.get(n), "need": (t.get("need") or {}).get(str(n), 0),
                         "taken": n in by_land})
        out.append({"month": t["month"], "lands": t["lands"], "after": curve[i + 1] if i + 1 < len(curve) else t["lands"], "gold": row["gold"], "left": row["left"],
                    "spent": {k: row[k] for k in SPENT if row.get(k)}, "income": sight and sight["income"], "forts": row["forts done"], "building": row["forts building"], "mages": row["scholars"],
                    "research": row["research"], "men": row["army"], "lost": row.get("soldiers lost", 0), "armies": teams, "fights": told, "raids": t.get("raids", []),
                    "near": sorted(near, key=lambda x: (bool(x["holder"]), -(x["chance"] or 0), x["land"])), "mine": sorted(mine), "sure": len(mine) == t["lands"],
                    "places": sight["mine"] if sight else {}, "rivals": {n: situation.nation_name(w) for n, w in sight["rivals"].items()} if sight else {},
                    "hired": [[at, [[n, game_tables.kind(int(k)).name] for k, n in heads.items()], men] for at, heads, men in t["hired"]], "notes": notes(t, row, teams)})
        if not sight:
            mine = mine | {a["to"] for a in by_land.values() if a["end"] in ("won", "walked in")}
    return out


def round_world(plane, links: dict) -> list[bool]:
    """Whether the map goes on over its side edge, and over its top edge: then some neighbours lie at opposite ends of the picture."""
    spots = plane.middles
    pairs = [(spots[a], spots[b]) for a in spots for b in links.get(a, ()) if b in spots]
    return [any(abs(a[i] - b[i]) > plane.size[i] / 2 for a, b in pairs) for i in (0, 1)]


def page(game: dict, nation: int, world: Path, about: str = "") -> str:
    """The whole story as one file that needs nothing else. *about* is a sentence on which bot played."""
    planes, ground = painted_map.planes(str(world)), Ground.read(world)
    link = lambda kind, data: f"data:image/{kind};base64,{base64.b64encode(data).decode()}"                    # noqa: E731
    who, story = game_tables.nation(nation).name, chapters(game, nation, ground.names)
    data = {"nation": who, "map": game["map"], "seed": game["seed"], "about": about, "home": next((t["home"] for t in game["trace"] if t["nation"] == nation), 0), "curve": game["curves"][str(nation)],
            "others": {game_tables.nation(int(n)).name: c for n, c in game["curves"].items() if int(n) != nation}, "months": story,
            "names": {n: x for n, x in ground.names.items() if x}, "total": len(ground.links) - len(ground.blocked),
            "planes": [{"title": "Above ground" if i == 0 else "Underground", "size": p.size, "art": link("jpeg", p.land), "ids": link("png", p.lands), "middles": p.middles, "round": round_world(p, ground.links)} for i, p in enumerate(planes)]}
    title = f"{who}, {data['curve'][-1]} lands in {len(story)} months"
    return PAGE.read_text("utf8").replace("{{title}}", html.escape(title)).replace("{{data}}", json.dumps(data, ensure_ascii=False).replace("</", "<\\/"))
