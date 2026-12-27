"""Check a game file and build the turn-by-turn page from it."""
import base64
import html
import io
import json
import re
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

from .align_screenshots import GameMap

TEMPLATE = Path(__file__).with_name("template")


def load(path):
    game = json.loads(Path(path).read_text(encoding="utf8"))
    for b in game["battles"]:
        for side in b["sides"]:
            for part in ("units", "guard"):
                side[part] = [_unit(u) for u in side.get(part, [])]
    return game


def _unit(text):
    m = re.fullmatch(r"(.+) (\d+)/(\d+)/(\d+)", text)
    if not m:
        raise ValueError(f'Write a unit as "name start/kills/lost", not "{text}".')
    return [m[1], int(m[2]), int(m[3]), int(m[4])]


def owners(game):
    """[{province: nation}] per turn, from the list of changes."""
    now, out = {}, []
    for t in range(1, len(game["turns"]) + 1):
        moves = [(n, p) for n, by in game["changes"].items() for p in by.get(str(t), [])]
        for n, p in moves:
            if p < 0:
                if now.get(-p) != n:
                    raise ValueError(f"Turn {t}: {n} loses {-p}, which it did not hold.")
                del now[-p]
        for n, p in moves:
            if p > 0:
                if p in now:
                    raise ValueError(f"Turn {t}: {n} takes {p}, but {now[p]} still holds it.")
                now[p] = n
        out.append(dict(now))
    return out


def check(game, names, truth=None):
    """Everything in the game file that contradicts something else in it, or the saves."""
    bad, me, n = [], game["player"], len(game["turns"])
    held = owners(game)
    for nation, counts in game["provinces"].items():
        if len(counts) != n:
            bad.append(f"{nation} has {len(counts)} province counts for {n} turns.")
            continue
        for t, own in enumerate(held, 1):
            have = sum(o == nation for o in own.values())
            if have != counts[t - 1] if nation == me else have > counts[t - 1]:
                bad.append(f"Turn {t}: {nation} holds {have} provinces here, but the game counted {counts[t - 1]}.")
    for title, graph in game.get("graphs", {}).items():
        bad += [f"{title}: {k} has {len(v)} points." for k, v in graph["lines"].items() if len(v) != n]
    for b in game["battles"]:
        where = f"Turn {b['turn']}, {names.get(b['at'], b['at'])}"
        if b["at"] not in names:
            bad.append(f"{where}: no such province.")
        if (held[b["turn"] - 1].get(b["at"]) == me) != b["won"]:
            bad.append(f"{where}: the result does not fit who holds the province.")
        for side in b["sides"]:
            units = side["units"] + side["guard"]
            for key, i in (("start", 1), ("lost", 3)):
                if sum(u[i] for u in units) != side[key]:
                    bad.append(f"{where}: {side['nation']} units add up to {sum(u[i] for u in units)} {key}, not {side[key]}.")
            bad += [f"{where}: {u[0]} lost more than it had." for u in units if u[3] > u[1]]
    for t, own in (truth or {}).items():
        for nation, counts in game["provinces"].items():
            if sum(o == nation for o in own.values()) != counts[t - 1]:
                bad.append(f"Turn {t}: the save and the game's own count disagree about {nation}.")
        for p, o in held[t - 1].items():
            if own.get(p) != o:
                bad.append(f"Turn {t}: {names[p]} is {own.get(p, 'nobody')}'s in the save, not {o}'s.")
        bad += [f"Turn {t}: the save gives {me} province {p} too." for p, o in own.items() if o == me and held[t - 1].get(p) != me]
    return bad


def best_cut(ids, axis, near=None):
    """The row (axis 0) or column (1) where a wrapping map can be cut through the fewest provinces.
    With *near*, the best one within 60 pixels of it."""
    through = (ids == np.roll(ids, 1, axis)).sum(1 - axis)
    if near is None:
        return int(through.argmin())
    window = np.arange(near - 60, near + 61) % len(through)
    return int(window[through[window].argmin()])


def _uri(pic, kind, **how):
    f = io.BytesIO()
    pic.save(f, kind, **how)
    return f"data:image/{kind.lower()};base64," + base64.b64encode(f.getvalue()).decode()


def _script(name, value):
    text = json.dumps(value, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    return f"window.{name}={text};\n"


def build(game_file, map_path, state_file, out, truth=None):
    """Write index.html, data.js and assets.js into *out*. Raises if the game file contradicts itself."""
    game, gmap = load(game_file), GameMap(map_path)
    names = {**gmap.names, **{int(k): v for k, v in game.get("rename", {}).items()}}
    truth = {int(t): {p: o for p, o in own.items()} for t, own in (truth or {}).items()}
    if bad := check(game, names | {p: str(p) for own in truth.values() for p in own}, truth):
        raise ValueError("The game file does not add up:\n  " + "\n  ".join(bad))
    state = {int(k): v for k, v in json.loads(Path(state_file).read_text(encoding="utf8")).items()} if state_file else {}
    first = {int(k): v for k, v in game.get("first_seen", {}).items()}
    held = owners(game)
    H, W = gmap.ids.shape
    near = game.get("cut", [None, None])                 # where the picture should start, if the default splits the action
    dy, dx = best_cut(gmap.ids, 0, near[1]), best_cut(gmap.ids, 1, near[0])
    roll = lambda a: np.roll(a, (-dy, -dx), (0, 1))
    ids = roll(gmap.ids)
    pad = np.pad(ids, 40, mode="wrap")
    edge = np.zeros(pad.shape, bool)
    for axis in (0, 1):
        differs = pad != np.roll(pad, 1, axis)
        edge |= differs | np.roll(differs, -1, axis)
    far = ndimage.distance_transform_edt(~edge)[40:-40, 40:-40]
    raster = np.dstack([ids, np.minimum(far * 4, 255).astype(np.uint8), np.zeros_like(ids)])
    turns = []
    for t, row in enumerate(game["turns"], 1):
        now = state.get(t, {"seen": list(names), "snow": []})
        seen = {p for p in now["seen"] if first.get(p, 0) <= t} | set(held[t - 1])
        turns.append({**row, "owners": held[t - 1], "seen": sorted(seen), "snow": now["snow"]})
        if t in truth:
            turns[-1]["truth"] = {p: o for p, o in truth[t].items() if p in names}
    data = {k: game[k] for k in ("title", "player", "nations", "thrones", "claimed", "gates", "forts", "tokens",
                                 "provinces", "graphs", "battles", "moments")}
    data |= {"turns": turns, "names": names, "size": [W, H],
             "centres": {p: [(x - dx) % W, (y - dy) % H] for p, (x, y) in gmap.centres.items()}}
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    pic = lambda a: _uri(Image.fromarray(roll(a)), "JPEG", quality=82, optimize=True)
    (out / "assets.js").write_text(_script("ART", {
        "summer": pic(gmap.art), "winter": pic(gmap.winter),
        "ids": _uri(Image.fromarray(raster), "PNG", optimize=True)}), encoding="utf8")
    (out / "data.js").write_text(_script("GAME", data), encoding="utf8")
    page = (TEMPLATE / "index.html").read_text(encoding="utf8")
    for key in ("title", "about", "intro", "notes"):
        value = game[key]
        text = "\n".join(f"<li>{html.escape(x)}</li>" for x in value) if isinstance(value, list) else html.escape(value)
        page = page.replace("{{" + key + "}}", text)
    (out / "index.html").write_text(page, encoding="utf8", newline="\n")
    return out
