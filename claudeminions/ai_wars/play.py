"""Play a whole AI-against-AI game on one of our maps with the real Dominions 6, windowless.

The game refuses to host turns without a human seat ("Game Over!"). So each game has
one: a pretender the user made, copied, whose nation stales every turn. We park it
alone on an extra plane with no way in or out, where it cannot touch the others, and leave
it out of the results. The plane has spare provinces for its dominion to spread to: one
random event can wipe out the dominion in a province, and a god with none left anywhere dies,
which ends the game for everyone.

Everything happens in a throwaway profile. The user's own saves are only read.
"""
from __future__ import annotations

import hashlib
import random
import re
import shutil
import tempfile
import time
from pathlib import Path
from typing import Callable, Sequence

import numpy as np

from ..dominions import run_game
from ..dominions.constants import BAD_THRONE, MAX_PLANES
from ..dominions.install import find_install
from ..dominions.map_writer import write_tga
from ..map_maker.world import land_value
from ..map_maker.world.model import World
from .game_log import GameLog, Tracker, read_scores
from .save_file import SaveError, read_save

Progress = Callable[[float, str], None]
SAVE = "claudearena"
SEAT_NATION = {"ulm": 60}                    # nation id of the pretender file we can seat, by file name
AI_LEVELS = {"easy": "easyai", "normal": "normai", "difficult": "diffai", "mighty": "mightyai",
             "master": "masterai", "impossible": "impai"}
ODD = {"ermor", "asphodel", "lemuria"}       # nations that kill the land they stand on; a poor yardstick for it
PARK = 256                                   # smallest picture the game accepts
ROOMS = 5                                    # provinces in the waiting room: the seat's home, then spares all around it


def ready() -> str:
    """Why the arena cannot run on this PC, or an empty string if it can."""
    if find_install() is None:
        return "Dominions 6 was not found on this PC."
    if _seat() is None:
        return "Make and save one Middle Age Ulm pretender in the game's own menu first: every game needs a human seat."
    return ""


def _seat() -> tuple[Path, int, str, int] | None:
    for f in run_game.pretender_files():
        era, name = run_game.split_pretender(f.name)
        nation = SEAT_NATION.get(name.split("_", 1)[-1].removesuffix(".2h"))
        if nation and era == 2:
            return f, era, name, nation
    return None


def available(home: str = "land") -> list[int]:
    """Nations the arena can use for a given kind of start."""
    seat = _seat()
    era, own = (seat[1], seat[3]) if seat else (2, 60)
    return sorted(i for i, n in land_value.nations().items() if n.get("era") == era and i != own
                  and n.get("home", "land") == home and n["name"].lower() not in ODD)


def home_kinds(world: World) -> list[str]:
    kinds = []
    for plane, p in world.starts():
        prov = world.planes[plane].provinces[p]
        kinds.append("water" if prov.is_water else "cave" if world.planes[plane].is_cave else "land")
    return kinds


def pick_nations(kinds: Sequence[str], seed: int = 0) -> list[int]:
    """A random nation for each start, at home in the kind of land it gets where the era has enough."""
    rng, taken = random.Random(seed), []
    for kind in kinds:
        pool = [n for n in available(kind) if n not in taken] or [n for n in available() if n not in taken]
        if not pool:
            raise ValueError(f"There are not enough nations for {len(kinds)} players.")
        taken.append(rng.choice(pool))
    return taken


def read_links(planes: Sequence[str]) -> tuple[int, dict[int, str], dict[int, list[int]]]:
    """From the text of every plane's map file: (provinces, names, neighbours in the game's own order)."""
    total, places, links, gates = 0, {}, {}, {}
    for content in planes:
        numbers = [int(x) for x in re.findall(r"^#terrain (\d+)", content, re.M)]
        places |= {total + int(i): label for i, label in re.findall(r'^#landname (\d+) "(.*)"', content, re.M)}
        for a, b in re.findall(r"^#neighbour (\d+) (\d+)", content, re.M):
            links.setdefault(total + int(a), set()).add(total + int(b))
            links.setdefault(total + int(b), set()).add(total + int(a))
        for a, gate in re.findall(r"^#gate (\d+) (\d+)", content, re.M):
            gates.setdefault(gate, []).append(total + int(a))
        total += max(numbers)
    order = {n: sorted(near) for n, near in links.items()}
    for ends in gates.values():
        for n in ends:
            order[n] += [other for other in ends if other != n]
    return total, places, order


def plane_files(folder: Path) -> list[Path]:
    """A map's files, surface first, then its planes in number order."""
    folder = Path(folder)
    extra = sorted(folder.glob(f"{folder.name}_plane*.map"), key=lambda f: int(re.search(r"(\d+)\.map$", f.name)[1]))
    return [folder / f"{folder.name}.map", *extra]


def prepare_map(source: Path, folder: Path, nations: Sequence[int], seat: int
                ) -> tuple[list[int], dict[int, str], dict[int, list[int]]]:
    """Copy a map, fix who starts where and add the waiting room. Returns (starts, place names, neighbours)."""
    name = source.name
    target = folder / name
    shutil.copytree(source, target)
    text = (target / f"{name}.map").read_text("latin-1")
    starts = [int(x) for x in re.findall(r"^#start (\d+)", text, re.M)]
    if len(starts) != len(nations):
        raise ValueError(f"The map has {len(starts)} starts but {len(nations)} nations were given.")
    if len(set(nations)) < len(nations) or seat in nations:
        raise ValueError(f"Each nation can play once, and nation {seat} is taken by the parked human seat.")
    planes = sorted(target.glob(f"{name}_plane*.map"), key=lambda f: int(re.search(r"(\d+)\.map$", f.name)[1]))
    if len(planes) + 2 > MAX_PLANES:
        raise ValueError(f"The map already uses {len(planes) + 1} planes, so there is no room for the waiting room.")
    total, places, order = read_links([text, *(f.read_text("latin-1") for f in planes)])
    text = re.sub(r"^#(specstart|allowedplayer|computerplayer|teamstart)\b.*\n", "", text, flags=re.M)
    fixed = "".join(f"#specstart {n} {p}\n" for n, p in zip([*nations, seat], [*starts, total + 1]))
    (target / f"{name}.map").write_text(f"{text}\n-- Arena copy: starts fixed, human seat parked\n{fixed}", "latin-1")
    room = f"{name}_plane{len(planes) + 2}"
    pixels = np.full((PARK, PARK, 3), 90, np.uint8)
    wide = PARK // ROOMS
    strips = [(n, k * wide, wide if k < ROOMS - 1 else PARK - k * wide) for k, n in enumerate([2, 3, 1, 4, 5])]
    for _, x, w in strips:
        pixels[PARK // 2, x + w // 2] = 255
    write_tga(target / f"{room}.tga", pixels)
    (target / f"{room}.map").write_text(
        f'#dom2title {name}\n#imagefile {room}.tga\n#mapsize {PARK} {PARK}\n#domversion 600\n#planename "Waiting Room"\n'
        + "".join(f'#landname {n} "Waiting Room {n}"\n#terrain {n} {BAD_THRONE}\n' for n in range(1, ROOMS + 1))
        + "".join(f"#neighbour 1 {n}\n" for n in range(2, ROOMS + 1))
        + "".join(f"#pb {x} {y} {w} {n}\n" for y in range(PARK) for n, x, w in strips), "latin-1")
    return starts, places, order


def map_mark(folder: Path) -> str:
    """A short fingerprint of a map's text files, so games on different maps are never pooled."""
    text = b"".join(f.read_bytes() for f in sorted(Path(folder).glob("*.map")))
    return hashlib.sha256(text).hexdigest()[:12]


def last_words(run: run_game.RunResult) -> str:
    """What the game said before it gave up, for people and for us."""
    if run.code is None:
        return "it took too long."
    if m := re.search(r"^N\S{1,4}got gick fel!\s*\n\s*(\S.*)$", run.text, re.M):      # "something went wrong"
        return m.group(1).strip()
    lines = [line.strip() for line in run.text.splitlines() if line.strip()]
    return f"exit {run.code & 0xFFFFFFFF:#x}, last line: {lines[-1][:160] if lines else 'nothing'}"


def before_the_end(text: str) -> str:
    """The game's last lines before "Game Over!". It gives no reason, so pass on what there is."""
    lines = [line.strip() for line in text.split("Game Over!")[0].splitlines() if line.strip()]
    return " / ".join(line[:100] for line in lines[-3:]) or "it gave no reason."


def play_war(map_dir: str | Path, nations: Sequence[int] | None = None, turns: int = 25, seed: int = 0, *,
             level: str = "normal", progress: Progress | None = None, turn_timeout: float = 120,
             keep: str | Path | None = None) -> GameLog:
    """Host *turns* turns. *nations* go to the map's starts in #start order; random ones if omitted.

    *seed* only picks nations. The game rolls its own dice and has no switch for them, so the
    same call gives a different war each time. *keep* saves each turn's raw files for study.
    """
    if why := ready():
        raise RuntimeError(why)
    if level not in AI_LEVELS:
        raise ValueError(f"AI level must be one of {', '.join(AI_LEVELS)}.")
    say = progress or (lambda f, text="": None)
    source = Path(map_dir)
    file, era, seat_file, seat = _seat()
    if nations is None:
        main = (source / f"{source.name}.map").read_text("latin-1")
        nations = pick_nations(["land"] * len(re.findall(r"^#start ", main, re.M)), seed)
    nations = list(nations)
    began = time.time()
    with tempfile.TemporaryDirectory(prefix="claude-arena-", ignore_cleanup_errors=True) as tmp:
        profile = Path(tmp)
        run_game.make_profile(profile)
        starts, places, links = prepare_map(source, profile / "maps", nations, seat)
        table = land_value.nations()
        names = {n: table[n]["name"] for n in nations}
        ids = {label: n for n, label in names.items()}
        save = profile / "savedgames" / SAVE
        save.mkdir()
        shutil.copy2(file, save / seat_file)
        new = run_game.run_game(["-d", "-d", "--nomods", "--era", str(era), "--mapfile", f"{source.name}.map",
                             *[a for n in nations for a in (f"--{AI_LEVELS[level]}", str(n))],
                             "--conqall", "--noundercaves", "--eventrarity", "2", "--nonewai", "--newgame", SAVE],
                            profile, turn_timeout, tick=lambda: say(0.0, "Setting up the game"))
        stage, reason = run_game.diagnose(new.text, (save / "ftherlnd").exists())
        if stage != "created":
            raise RuntimeError(f"The game could not start on this map: {reason}")
        placed = {int(a): int(b) for a, b in re.findall(r"^start pos .+? \((\d+)\) = (\d+)", new.log, re.M)}
        if any(placed.get(n) != p for n, p in zip(nations, starts)):
            raise RuntimeError(f"The game did not put the nations where the arena asked: {placed}")
        log = GameLog(source.name, nations, starts, names, seed=seed,
                      settings={"turns": turns, "level": level, "events": "rare", "thrones_win": False,
                                "map": map_mark(source)})
        track = Tracker(dict(zip(starts, nations)), names, places)

        def store(number: int, text: str) -> None:
            if keep:
                folder = Path(keep) / f"turn{number:03}"
                folder.mkdir(parents=True, exist_ok=True)
                (folder / "log.txt").write_text(text, "utf-8")
                for f in save.iterdir():
                    if not f.name.startswith("__"):
                        shutil.copy2(f, folder / f.name)

        store(1, new.log)
        for k in range(turns):
            text = f"Turn {k + 1} of {turns}"
            if log.turns:
                best = max(log.turns[-1].stats.items(), key=lambda kv: kv[1]["provinces"])
                text += f": {names[best[0]]} leads with {best[1]['provinces']} provinces"
            say(k / turns, text)
            run = run_game.run_game(["-d", "--nomods", "--scoredump", "--nonewai", "--host", SAVE], profile, turn_timeout,
                                tick=lambda: say(k / turns, text))
            page = save / "scores.html"
            if "Game Over!" in run.log:
                log.stopped = f"The game declared itself over while hosting turn {k + 1}: {before_the_end(run.log)}"
                store(k + 2, run.log)
                break
            if run.code != 0 or not page.exists():
                log.stopped = f"The game stopped while hosting turn {k + 1}: {last_words(run)}"
                store(k + 2, run.log + "\n--- output\n" + run.output)
                break
            number, stats = read_scores(page.read_text("utf-8", "replace"), ids)
            if log.turns and number <= log.turns[-1].turn:
                log.stopped = "The game stopped advancing."
                break
            try:
                saved = read_save(save / "ftherlnd", links, {*nations, seat}).owners
            except SaveError as exc:                # the battles in the log still tell most of it
                saved, log.settings["save_unread"] = None, str(exc)
            turn = track.read(run.log, number, stats, saved)
            turn.seconds = round(run.seconds, 2)
            log.turns.append(turn)
            store(number, run.log)
        if not log.turns:
            raise RuntimeError(log.stopped or "The game hosted no turns.")
        log.seconds = round(time.time() - began, 1)
        say(1.0, "The war is over")
        return log
