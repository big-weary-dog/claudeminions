"""A war you can watch: who held what each turn, what happened, and how it went.

``build`` turns a GameLog into this plain dictionary (docs/playing/ai-wars.md has the same table)::

    {version, source, exact, note, players: [{id, nation, colour, start: [plane, province]}],
     turns: [{turn, season, summary,
              owners: [[plane, province, player id]],    # changes only; -1 is nobody
              stats: {player id: {provinces, income, army, forts, gems, research, dominion, throne_points}},
              events: [{kind, plane, province, players, text}],
              mismatch: {player id: difference}}],       # empty when owners add up to the game's own count
     story: [sentences]}

plane and province are 0-based positions in world.planes[plane].provinces. ``exact`` is
true only if every turn's owners were read from the arena's own save and agree with the
game's score page. Every sentence is filled in from the numbers; nothing is invented.
"""
from __future__ import annotations

import tempfile
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from ..dominions.map_writer import export
from ..map_maker.paint.overlay import _font, player_colour
from ..map_maker.world.model import World
from .game_log import GameLog, Turn
from .play import Progress, home_kinds, pick_nations, play_war

NOBODY = -1
WAR_TURNS = 30
SEASONS = [f"{part}{season}" for season in ("Spring", "Summer", "Fall", "Winter") for part in ("Early ", "", "Late ")]


def season(turn: int) -> str:
    return SEASONS[(turn - 1) % 12]


def war(world: World, progress: Progress | None = None, turns: int = WAR_TURNS) -> dict:
    """Play one AI war on *world* and return its replay. The app's "real AI war" button calls this."""
    with tempfile.TemporaryDirectory(prefix="claude-arena-", ignore_cleanup_errors=True) as tmp:
        if progress:
            progress(0.0, "Handing the map to Dominions 6")
        shipped = export(world, tmp, winter=False)
        log = play_war(shipped.folder, pick_nations(home_kinds(world), world.seed), turns, world.seed, progress=progress)
    return build(log, world, shipped.numbers)


def game_numbers(numbers: list[list[int]]) -> dict[tuple[int, int], int]:
    """(plane, province) -> the number the game uses. Map files count from 1 on every plane; the game counts on."""
    out, before = {}, 0
    for plane, row in enumerate(numbers):
        out |= {(plane, i): before + n for i, n in enumerate(row)}
        before += len(row)
    return out


def build(log: GameLog, world: World, numbers: list[list[int]]) -> dict:
    """*numbers* is ExportResult.numbers from the export the game was played on."""
    spot = {n: [pi, i] for (pi, i), n in game_numbers(numbers).items()}
    if [tuple(spot[p]) for p in log.starts] != world.starts():
        raise ValueError("This game was not played on this world: the capitals do not match.")
    ids = {n: i for i, n in enumerate(log.nations)}
    names = [log.names[n] for n in log.nations]
    players = [{"id": i, "nation": names[i], "colour": "#%02x%02x%02x" % player_colour(i), "start": spot[p]}
               for i, p in enumerate(log.starts)]
    out = [{"turn": 1, "season": season(1), "summary": f"{_join(names)} set out, each from a single capital.",
            "owners": [[*spot[p], i] for i, p in enumerate(log.starts)], "stats": {}, "events": [], "mismatch": {}}]
    before = {n: 1 for n in log.nations}
    leader = None
    for t in log.turns:
        now = {n: t.stats[n]["provinces"] for n in log.nations}
        ahead = _leader(now)
        out.append({
            "turn": t.turn, "season": season(t.turn), "summary": _summary(log, t, before, now, leader, ahead),
            "owners": [[*spot[p], ids.get(n, NOBODY)] for p, n in t.changes if p in spot or n in ids],
            "stats": {ids[n]: s for n, s in t.stats.items() if n in ids},
            "events": [{"kind": e.kind, "plane": spot[e.province][0] if e.province in spot else None,
                        "province": spot[e.province][1] if e.province in spot else None,
                        "players": [ids[n] for n in e.nations if n in ids], "text": e.text} for e in t.events],
            "mismatch": {ids[n]: d for n, d in t.mismatch.items() if n in ids}})
        before, leader = now, ahead or leader
    good = log.matched
    if any(who >= 0 and not world.planes[a].provinces[b].passable for t in out for a, b, who in t["owners"]):
        raise ValueError("The game log gives someone solid rock, so it does not fit this world.")
    note = ("Province owners were read from the game each turn and agree with its own score page." if log.exact else
            f"Province owners were pieced together from the game's battle reports. They add up to the game's own "
            f"province counts on {good} of {len(log.turns)} turns.")
    return {"version": 1, "source": "Dominions 6 AI game", "exact": log.exact, "note": note, "players": players,
            "turns": out, "story": story(log)}


def _leader(count: dict[int, int]) -> int | None:
    """The nation with most provinces, or None when the lead is shared."""
    top = max(count.values())
    held = [n for n, c in count.items() if c == top]
    return held[0] if len(held) == 1 else None


def _summary(log: GameLog, t: Turn, before: dict[int, int], now: dict[int, int], leader, ahead) -> str:
    name, bits = log.names, []
    ups = sorted((n for n in now if now[n] > before[n]), key=lambda n: before[n] - now[n])
    downs = sorted((n for n in now if now[n] < before[n]), key=lambda n: now[n] - before[n])
    if ups:
        bits.append(_join([f"{name[n]} grew to {now[n]}" if k else f"{name[n]} grew to {_provinces(now[n])}"
                           for k, n in enumerate(ups)]) + ".")
    if downs:
        bits.append(_join([f"{name[n]} fell to {now[n]}" if k else f"{name[n]} fell to {_provinces(now[n])}"
                           for k, n in enumerate(downs)]) + ".")
    if not ups and not downs:
        bits.append("Nobody gained or lost ground.")
    fights = [e for e in t.events if e.kind == "battle" and len(e.nations) == 2]
    if fights:
        bits.append(f"{len(fights)} battle{'s' if len(fights) > 1 else ''} between rivals.")
    bits += [e.text for e in t.events if e.kind != "battle"]
    if ahead and leader and ahead != leader:
        bits.append(f"{name[ahead]} took the lead from {name[leader]}.")
    return " ".join(bits)


def story(log: GameLog) -> list[str]:
    """The closing war story, a short paragraph as separate sentences."""
    if not log.turns:
        return []
    name, last = log.names, log.turns[-1]
    counts = [{n: t.stats[n]["provinces"] for n in log.nations} for t in log.turns]
    final = counts[-1]
    order = sorted(log.nations, key=lambda n: -final[n])
    early = _leader(counts[min(len(counts) - 1, len(counts) // 3)])
    top = _leader(final)
    out = []
    if early and early != top:
        out.append(f"{name[early]} was out in front early on.")
    battles = [(t.turn, e) for t in log.turns for e in t.events if e.kind == "battle"]
    rivals = Counter(tuple(sorted(e.nations)) for _, e in battles if len(e.nations) == 2)
    if rivals:
        first = next((turn, e) for turn, e in battles if len(e.nations) == 2)
        out.append(f"Rivals first clashed by turn {first[0]}, when {_lower_first(first[1].text, log)}")
        (a, b), n = rivals.most_common(1)[0]
        if n > 1:
            out.append(f"The bitterest feud was {name[a]} against {name[b]}, with {n} battles.")
    contested = Counter(e.province for _, e in battles if e.changed_hands)
    if contested and contested.most_common(1)[0][1] >= 3:
        p, n = contested.most_common(1)[0]
        place = next(e.place for _, e in battles if e.province == p) or "One province"
        out.append(f"{place} changed hands {n} times.")
    claims = Counter(e.nations[0] for t in log.turns for e in t.events if e.kind == "throne" and e.nations)
    if claims:
        out.append("Thrones claimed: " + ", ".join(f"{name[n]} {c}" for n, c in claims.most_common()) + ".")
    for t in log.turns:
        out += [f"By turn {t.turn}, {e.text}" for e in t.events if e.kind == "eliminated"]
    if top:
        since = next((log.turns[k + 1].turn for k in range(len(counts) - 2, -1, -1) if _leader(counts[k]) != top),
                     log.turns[0].turn)
        rest = _join([f"{name[n]} {final[n]}" for n in order if n != top])
        out.append(f"On turn {last.turn} {name[top]} held the most land, {_provinces(final[top])}, ahead since turn "
                   f"{since}. The others: {rest}.")
    else:
        out.append(f"On turn {last.turn} the lead was shared: " + _join([f"{name[n]} {final[n]}" for n in order]) + ".")
    if log.stopped:
        out.append(log.stopped)
    return out


def _lower_first(text: str, log: GameLog) -> str:
    """Sentences start with a nation's name or "Independents"; only the latter loses its capital."""
    return text[0].lower() + text[1:] if text.startswith("Independents") else text


def _provinces(n: int) -> str:
    return f"{n} province{'' if n == 1 else 's'}"


def _join(parts: list[str]) -> str:
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


# -- the moving picture ---------------------------------------------------------
def save_gif(replay: dict, world: World, path: str | Path, art: list[np.ndarray] | None = None, width: int = 720,
             frame_ms: int = 700) -> Path:
    """The war as an animated GIF over the painted map, one frame per turn, planes stacked.

    *art* is one RGB picture per plane; without it the map maker paints them at this width.
    """
    from ..map_maker.paint import render
    from ..map_maker.paint.scene import full_labels

    ground, labels = [], []
    for pi, plane in enumerate(world.planes):
        img = art[pi] if art else render(world, pi, width=width)
        height = max(1, round(width * img.shape[0] / img.shape[1]))
        ground.append(np.asarray(Image.fromarray(img).resize((width, height), Image.LANCZOS), np.float32))
        labels.append(full_labels(plane.partition, height, width))
    colours = np.array([[0, 0, 0], *[_rgb(p["colour"]) for p in replay["players"]]], np.float32)
    held = [np.zeros(len(plane.provinces), int) for plane in world.planes]      # 0 nobody, else player + 1
    bar, big, small = 64, _font(17), _font(12)
    tops = np.cumsum([0, *[g.shape[0] for g in ground]])
    frames = []
    for t in replay["turns"]:
        for plane, prov, who in t["owners"]:
            held[plane][prov] = who + 1
        img = Image.new("RGB", (width, int(tops[-1]) + bar), (24, 22, 28))
        for pi, base in enumerate(ground):
            owner = held[pi][labels[pi]]
            edge = np.zeros(owner.shape, bool)
            for axis in (0, 1):
                step = owner != np.roll(owner, 1, axis)
                edge |= step | np.roll(step, -1, axis)
            tint = np.where(edge, 0.95, 0.42) * (owner > 0)
            mixed = base * (1 - tint[..., None]) + colours[owner] * tint[..., None]
            img.paste(Image.fromarray(mixed.astype(np.uint8)), (0, int(tops[pi])))
        draw = ImageDraw.Draw(img)
        for p in replay["players"]:
            _mark(draw, world, ground, tops, *p["start"], "capital", p["colour"])
        for e in t["events"]:
            if e["province"] is not None and (e["kind"] == "throne" or e["kind"] == "battle" and len(e["players"]) > 1):
                _mark(draw, world, ground, tops, e["plane"], e["province"], e["kind"])
        _caption(draw, replay, t, held, width, int(tops[-1]), big, small)
        frames.append(img)
    shared = frames[len(frames) // 2].quantize(255, method=Image.Quantize.MEDIANCUT)
    frames = [f.quantize(palette=shared, dither=Image.Dither.NONE) for f in frames]
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    frames[0].save(path, save_all=True, append_images=frames[1:], loop=0, optimize=False,
                   duration=[frame_ms] * (len(frames) - 1) + [4000])
    return path


def _rgb(colour: str) -> tuple[int, int, int]:
    return tuple(int(colour[i:i + 2], 16) for i in (1, 3, 5))


def _mark(draw, world: World, ground, tops, plane: int, prov: int, kind: str, colour: str = "#ffffff") -> None:
    part, p = world.planes[plane].partition, world.planes[plane].provinces[prov]
    h, w = ground[plane].shape[:2]
    x, y = p.x / part.aspect * w, p.y * h + int(tops[plane])
    if kind == "battle":
        for ink, thick in (("#1a1014", 5), ("#fff4d6", 2)):
            draw.line((x - 6, y - 6, x + 6, y + 6), ink, thick)
            draw.line((x - 6, y + 6, x + 6, y - 6), ink, thick)
    elif kind == "throne":
        draw.polygon([(x, y - 11), (x + 9, y), (x, y + 11), (x - 9, y)], "#ffd257", "#1a1014")
    else:
        draw.rectangle((x - 5, y - 5, x + 5, y + 5), colour, "#1a1014", 2)


def _caption(draw, replay: dict, t: dict, held, width: int, top: int, big, small) -> None:
    draw.text((10, top + 5), f"Turn {t['turn']}", "#fff4d6", big)
    draw.text((10, top + 27), t["season"], "#b9b0a4", small)
    label = "AI game, owners read from the game" if replay["exact"] else "AI game, owners reconstructed"
    draw.text((10, top + 44), label, "#8f877d", small)
    slot = (width - 240) // max(1, len(replay["players"]))
    for k, p in enumerate(replay["players"]):
        count = sum(int((h == k + 1).sum()) for h in held)
        x = 235 + k * slot
        draw.rectangle((x, top + 11, x + 10, top + 21), p["colour"])
        name = p["nation"]
        while len(name) > 3 and draw.textlength(name, small) > slot - 20:
            name = name[:-1]
        draw.text((x + 15, top + 8), name, "#e9e2d6", small)
        draw.text((x + 15, top + 25), str(count), "#fff4d6", big)
