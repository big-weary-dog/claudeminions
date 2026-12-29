"""Writes a recorded game as a folder of pages that need nothing from the internet and open from a plain folder as well.

    write(Recording.open(file, maps), "out/after_action/caelum_nuke_b_202")

A browser does not load data files from a plain folder, but it does run scripts from one. So every data file is a script that hands its data to
`keep` in static/app.js: data/game.js for what stays the same, data/month_1.js and so on for each month and data/battle_3_1.js for the
replay of the first battle before month 3, loaded when somebody looks at it.
The pictures come out of the installed game. They stay in the folder and never go into git.
"""
from __future__ import annotations

import base64
import json
import re
import shutil
import tempfile
from pathlib import Path

from ..battles.battle_film import film
from ..dominions import unit_pictures
from ..text_adventure import painted_map
from . import month_data, recruits, unit_card
from .recording import Recording

STATIC = Path(__file__).with_name("static")
THEATRE = Path(painted_map.__file__).with_name("static") / "theatre.js"      # the battle in 3D
WIDTH = 1600                # pixels of the painted map: it fills the page and is looked at closely


def _goes_round(world: Path) -> list[bool]:
    """Whether the map goes on over its side edge, and over its top edge."""
    has = set(re.findall(r"^#(h?v?wraparound)", (world / f"{world.name}.map").read_text("latin-1"), re.M))
    return [bool(has & {"wraparound", way}) for way in ("hwraparound", "vwraparound")]


def _data(folder: Path, name: str, data) -> None:
    (folder / "data").mkdir(exist_ok=True)
    (folder / "data" / f"{name}.js").write_text(f"keep({json.dumps(name)}, {json.dumps(data, ensure_ascii=False, separators=(',', ':'))});\n", "utf-8")


def _kinds(data, found: set[tuple[int, bool]]) -> None:
    """Every type of unit in a month's data, and whether it is there as a commander."""
    lands = data["lands"].values()
    found |= {(c["kind"], True) for c in data["commanders"]} | {(m[0], False) for c in data["commanders"] for s in c["squads"] for m in s["men"]}
    found |= {(m[0], False) for men in data["loose"].values() for m in men} | {(k, False) for kinds in data.get("truth", {}).values() for k, _ in kinds}
    found |= {(k, False) for now in lands for k in now.get("scouted", {}).get("kinds", ())}
    found |= {(row[0], part == "commanders") for now in lands if "raise" in now for part in ("commanders", "troops") for row in now["raise"][part]}
    found |= {(row["kind"], row["what"] == "commanders") for row in data["gold"]["spent"] if "kind" in row}
    for b in data["battles"]:
        found |= {(t["kind"], bool(t["commander"])) for t in b["types"] if t["kind"]}


def _in_short(b: dict) -> dict:
    """A battle's line in the list of all battles. Mounts and crews count with their riders."""
    many = {side: [sum(t[what] for t in b["types"] if t["side"] == side and t["rider_of"] is None) for what in ("start", "died")] for side in b["sides"]}
    return {"land": b["land"], "winner": b["winner"], "sides": {side: {**who, "men": many[side][0], "died": many[side][1]} for side, who in b["sides"].items()}}


def _cards(found: set[tuple[int, bool]]) -> dict[str, dict]:
    """A card for each type, for its mount and its crew. One seen as a commander gets a second one, "418c"."""
    out: dict[str, dict] = {}
    todo = sorted(found)
    while todo:
        kind, leads = todo.pop()
        name = f"{kind}c" if leads else str(kind)
        if kind > 0 and name not in out:
            out[name] = unit_card.card(kind, leads)
            todo += [(out[name][k], False) for k in ("mount", "crew") if k in out[name]]
    return out


def write(game: Recording, folder: str | Path) -> Path:
    """Makes the folder, or makes it anew, and returns its index.html. Until all is done the pages stand beside it, so a run that breaks off
    leaves the old ones alone."""
    done = Path(folder)
    if done.exists() and not (done / "data" / "game.js").exists():
        raise FileExistsError(f"{done} is there already and is not a report. Choose another folder.")
    done.parent.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix=f"{done.name}_unfinished_", dir=done.parent))
    folder.chmod(0o755)
    try:
        _fill(game, folder)
        if done.exists():
            shutil.rmtree(done)
        folder.rename(done)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    return done / "index.html"


def _replay(folder: Path, name: str, battle) -> bool:
    """The battle as a film, if the log is enough for one. Its pictures travel in the data: from a plain folder a browser gives none to a 3D drawing."""
    if not (shot := film(battle)):
        return False
    pictures = {kind: ["data:image/png;base64," + base64.b64encode(p).decode() if (p := unit_pictures.unit(kind, strikes)) else "" for strikes in (False, True)]
                for kind in {t["kind"] for t in shot["types"]} if kind}
    _data(folder, name, {"film": shot, "pictures": pictures})
    return True


def _fill(game: Recording, folder: Path) -> None:
    shutil.copytree(STATIC, folder, dirs_exist_ok=True)
    shutil.copy(THEATRE, folder)
    found: set[tuple[int, bool]] = set()
    bought, fought = recruits.follow(game), []
    found |= {(row["kind"], row["chief"]) for row in bought}
    for i in range(len(game.months)):
        month = month_data.month(game, i)
        for n, (b, told) in enumerate(zip(game.months[i - 1].get("battles", []) if i else [], month["battles"])):
            told["replay"] = _replay(folder, f"battle_{month['month']}_{n + 1}", b)
        _kinds(month, found)
        _data(folder, f"month_{i + 1}", month)
        fought += [{"month": month["month"], "battle": n + 1, **_in_short(b)} for n, b in enumerate(month["battles"])]
    cards = _cards(found)
    (folder / "units").mkdir()
    for kind in {int(name.rstrip("c")) for name in cards}:
        if picture := unit_pictures.unit(kind):
            (folder / "units" / f"{kind}.png").write_bytes(picture)
    first, ground = game.seen(0), game.ground
    called = month_data.names(game.months[0]["turn"])
    planes = []
    for i, plane in enumerate(painted_map.planes(str(game.world), WIDTH)):
        (folder / f"map_{i}.jpg").write_bytes(plane.land)
        # the numbers of the lands go in as data: a page from a plain folder may not read the points of a picture beside it
        planes.append({"title": "The world" if i == 0 else "Underground" if i == 1 else plane.title, "picture": f"map_{i}.jpg", "size": plane.size, "middles": plane.middles,
                       "lands": "data:image/png;base64," + base64.b64encode(plane.lands).decode()})
    months = [m["month"] for m in game.months]
    _data(folder, "game", {"nation": game.nation, "nations": month_data.nations(first), "map": game.game["map"], "months": months, "home": first.home,
                           "lands": {n: {"name": called.get(n) or name or f"Province {n}", "ground": month_data.terrain(ground.terrain.get(n, 0))}
                                     for n, name in {**dict.fromkeys(ground.links, ""), **ground.names}.items() if n not in ground.blocked},
                           "planes": planes, "round": _goes_round(game.world), "cards": cards, "recruits": bought, "battles": fought})
