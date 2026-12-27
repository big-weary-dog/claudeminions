"""Read exported maps back from disk and look for mistakes.

Deliberately shares no code or constants with the writer: every number here was
typed a second time, so one misreading cannot hide in both.
"""
from __future__ import annotations

import re
import struct
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

KNOWN = set("""dom2title imagefile mapsize domversion wraparound hwraparound vwraparound nodeepcaves nodeepchoice
maptextcol mapdomcol mapnohide planename description landname terrain neighbour neighbourspec gate start nostart
teamstart specstart pb setland land saildist features nohomelandnames nonamefilter allowedplayer computerplayer
cannotwin victorycondition poptype owner killfeatures feature knownfeature fort temple lab unrest population defence
skybox batmap groundcol rockcol fogcol commander comname bodyguards units xp randomequip additem clearmagic god
dominionstr defaultmapzoom""".split())
NEEDS_INTS = {"terrain": 2, "neighbour": 2, "neighbourspec": 3, "gate": 2, "start": 1, "nostart": 1, "teamstart": 2,
              "specstart": 2, "pb": 4, "mapsize": 2, "domversion": 1, "land": 1, "setland": 1, "knownfeature": 1, "feature": 1, "population": 1, "units": 2,
              "bodyguards": 2, "groundcol": 3, "rockcol": 3, "fogcol": 3}
# Commands that act on whichever province the last #land or #setland chose.
IN_PROVINCE = set("""poptype owner killfeatures feature knownfeature fort temple lab unrest population defence skybox batmap
groundcol rockcol fogcol commander""".split())
ON_COMMANDER = set("comname bodyguards units xp randomequip additem clearmagic".split())


def bit(mask: int, n: int) -> int:
    return mask >> n & 1


@dataclass(frozen=True)
class Problem:
    severity: str        # "error": the game would refuse or misread it. "warning": suspicious.
    code: str
    text: str
    file: str = ""

    def __str__(self) -> str:
        return f"{self.severity.upper()} {self.code} [{self.file}] {self.text}"


@dataclass
class MapFile:
    path: Path
    commands: list[tuple[int, str, str]] = field(default_factory=list)
    ints: dict[str, list[tuple[int, ...]]] = field(default_factory=dict)
    problems: list[Problem] = field(default_factory=list)

    def text(self, cmd: str) -> str | None:
        return next((a for _, c, a in self.commands if c == cmd), None)

    def rows(self, cmd: str) -> list[tuple[int, ...]]:
        return self.ints.get(cmd, [])


def read_map(path: Path) -> MapFile:
    raw = path.read_bytes()
    m = MapFile(path)

    def bad(sev, code, text):
        m.problems.append(Problem(sev, code, text, path.name))

    if raw and not raw.endswith(b"\n"):
        bad("warning", "no-final-newline", "file does not end with a newline")
    if any(b > 126 for b in raw):
        bad("warning", "non-ascii", "file holds characters outside plain ASCII")
    for nr, line in enumerate(raw.decode("latin-1").splitlines(), 1):
        line = line.strip()
        if not line.startswith("#"):
            if line and not line.startswith("--"):
                bad("error", "stray-text", f"line {nr} is neither a command nor a comment")
            continue
        cmd, _, arg = line[1:].partition(" ")
        arg = arg.strip()
        m.commands.append((nr, cmd, arg))
        if cmd not in KNOWN and not cmd.startswith(("mag_", "scale_")):
            bad("error", "unknown-command", f"line {nr}: #{cmd}")
        if arg.count('"') % 2:
            bad("error", "open-quote", f"line {nr}: unbalanced quotes")
        want = NEEDS_INTS.get(cmd)
        if want:
            try:
                vals = tuple(int(v) for v in arg.split())
            except ValueError:
                vals = ()
            if len(vals) != want:
                bad("error", "bad-arguments", f"line {nr}: #{cmd} needs {want} whole numbers, got '{arg}'")
            else:
                m.ints.setdefault(cmd, []).append(vals)
    return m


def read_tga(path: Path) -> np.ndarray:
    """Top-down RGB array from an uncompressed or run-length 24/32-bit TGA."""
    b = path.read_bytes()
    if len(b) < 18:
        raise ValueError("too short to be a TGA")
    id_len, cmap, kind = b[0], b[1], b[2]
    w, h, bpp, desc = struct.unpack_from("<HHBB", b, 12)
    if cmap or kind not in (2, 10) or bpp not in (24, 32):
        raise ValueError(f"unsupported TGA (type {kind}, {bpp} bit)")
    n, pos = bpp // 8, 18 + id_len
    try:
        if kind == 2:
            px = np.frombuffer(b, np.uint8, w * h * n, pos).reshape(h, w, n)
        else:
            out, need = bytearray(), w * h * n
            while len(out) < need:
                c, pos = b[pos], pos + 1
                k = (c & 127) + 1
                if c & 128:
                    out += b[pos:pos + n] * k
                    pos += n
                else:
                    out += b[pos:pos + n * k]
                    pos += n * k
            px = np.frombuffer(bytes(out[:need]), np.uint8).reshape(h, w, n)
    except (ValueError, IndexError):
        raise ValueError("the image data is cut short") from None
    px = px[:, :, 2::-1]
    return px if desc & 0x20 else px[::-1]


def lint(path: str | Path) -> list[Problem]:
    """Check a map folder or its main .map file. No errors means we expect the game to load it."""
    path = Path(path)
    main = path / f"{path.name}.map" if path.is_dir() else path
    if not main.exists():
        return [Problem("error", "missing-map", f"{main.name} not found; the map must be named like its folder", main.name)]
    base, folder = main.stem, main.parent
    out: list[Problem] = []
    if folder.name != base:
        out.append(Problem("error", "folder-name", f"folder is '{folder.name}' but the map is '{base}'", main.name))
    if not re.fullmatch(r"[A-Za-z0-9_]+", base):
        out.append(Problem("error", "file-name", "spaces or special characters in the file name", main.name))
    planes = [main]
    while (folder / f"{base}_plane{len(planes) + 1}.map").exists():
        planes.append(folder / f"{base}_plane{len(planes) + 1}.map")
    listed = {p.name for p in planes}
    for f in folder.glob(f"{base}_plane*.map"):
        if f.name not in listed:
            out.append(Problem("error", "plane-gap", "plane files must be numbered 2, 3, ... without gaps", f.name))
    maps = [read_map(p) for p in planes]
    counts, terrains, gates = [], [], {}
    for m in maps:
        n, terrain = _lint_plane(m, out)
        counts.append(n)
        terrains.append(terrain)
        for prov, number in m.rows("gate"):
            gates.setdefault(number, []).append((m.path.name, prov))
        out += m.problems
    for number, ends in sorted(gates.items()):
        if len(ends) < 2:
            out.append(Problem("error", "lonely-gate", f"gate {number} has only one end", ends[0][0]))
    _lint_starts(maps[0], counts, terrains, out)
    return out


def _lint_plane(m: MapFile, out: list[Problem]) -> tuple[int, dict[int, int]]:
    def bad(sev, code, text):
        out.append(Problem(sev, code, text, m.path.name))

    if not m.commands or m.commands[0][1] != "dom2title":
        bad("error", "title-first", "#dom2title must be the first command")
    size, image = m.rows("mapsize"), m.text("imagefile")
    terrain: dict[int, int] = {}
    for prov, mask in m.rows("terrain"):
        if prov in terrain:
            bad("error", "repeated-terrain", f"province {prov} has two #terrain lines")
        terrain[prov] = mask
    if not size:
        bad("error", "no-mapsize", "missing #mapsize")
    if not image:
        bad("error", "no-image", "missing #imagefile")
    if not size or not image:
        return len(terrain), terrain
    w, h = size[0]
    if Path(image).stem != m.path.stem:
        bad("error", "image-name", f"image '{image}' must be named like the map file")
    img_path = m.path.parent / image
    if not img_path.exists():
        bad("error", "image-missing", f"{image} not found")
        return len(terrain), terrain

    count, white = 0, None
    for f in [img_path, *sorted(m.path.parent.glob(f"{m.path.stem}_winter.tga"))]:
        try:
            img = read_tga(f)
        except ValueError as exc:
            bad("error", "bad-image", f"{f.name}: {exc}")
            continue
        if img.shape[:2] != (h, w):
            bad("error", "image-size", f"{f.name} is {img.shape[1]}x{img.shape[0]}, map says {w}x{h}")
            continue
        if min(img.shape[:2]) < 256:
            bad("error", "image-small", f"{f.name} is under 256 pixels on a side")
        r, c = np.nonzero((img == 255).all(-1))
        spots = np.stack([h - 1 - r, c], 1)
        spots = spots[np.lexsort((spots[:, 1], spots[:, 0]))]
        if white is None:
            white, count = spots, len(spots)
        elif not np.array_equal(white, spots):
            bad("warning", "winter-pixels", f"{f.name} marks different province positions")
    if white is None:
        return len(terrain), terrain
    if count == 0:
        bad("error", "no-capitals", "no pure white province pixels")
    if set(terrain) != set(range(1, count + 1)):
        bad("error", "province-count", f"{count} white pixels but #terrain covers {len(terrain)} provinces")
    _lint_area(m, w, h, white, count, bad)
    _lint_terrain(terrain, bad)
    _lint_links(m, terrain, count, bad)
    _lint_orders(m, terrain, count, bad)
    for prov, _ in m.rows("gate"):
        if not 1 <= prov <= count:
            bad("error", "gate-range", f"gate on unknown province {prov}")
        elif bit(terrain.get(prov, 0), 36):
            bad("error", "gate-in-wall", f"gate inside solid rock, province {prov}")
    return count, terrain


def _lint_area(m, w, h, white, count, bad) -> None:
    runs = np.array(m.rows("pb"), np.int64).reshape(-1, 4)
    if not len(runs):
        bad("warning", "no-areas", "no #pb lines, so the game must guess province shapes")
        return
    x, y, n, p = runs.T
    if ((x < 0) | (y < 0) | (n < 1) | (x + n > w) | (y >= h)).any():
        bad("error", "pb-bounds", "a #pb run leaves the image")
        return
    if ((p < 1) | (p > count)).any():
        bad("error", "pb-province", "a #pb run names an unknown province")
        return
    owner_step, cover_step = np.zeros(w * h + 1, np.int64), np.zeros(w * h + 1, np.int64)
    start = y * w + x
    for step, amount in ((owner_step, p), (cover_step, 1)):
        np.add.at(step, start, amount)
        np.add.at(step, start + n, -amount)
    cover = np.cumsum(cover_step)[:-1]
    if (cover > 1).any():
        bad("error", "pb-overlap", f"{int((cover > 1).sum())} pixels belong to several provinces")
        return
    if (cover == 0).any():
        bad("warning", "pb-unowned", f"{int((cover == 0).sum())} pixels belong to no province")
    owner = np.cumsum(owner_step)[:-1].reshape(h, w)
    wrong = [i + 1 for i, (py, px) in enumerate(white) if owner[py, px] != i + 1]
    if wrong:
        bad("error", "numbering", f"{len(wrong)} province pixels lie outside their own area (first: {wrong[:5]})")


def _lint_terrain(terrain, bad) -> None:
    for prov, t in terrain.items():
        sea, wall = bit(t, 2), bit(t, 36)
        if bit(t, 11) and not sea:
            bad("error", "deep-land", f"province {prov} is deep but not sea")
        if sea and bit(t, 3):
            bad("error", "sea-river", f"province {prov} is sea with fresh water")
        if sea and (bit(t, 5) or bit(t, 6) or bit(t, 8)):
            bad("error", "sea-land-mix", f"province {prov} mixes sea with a land terrain")
        if sea and bit(t, 12):
            bad("warning", "sea-cave", f"province {prov} is both sea and cave")
        if bit(t, 12) and not bit(t, 59):
            bad("warning", "cave-look", f"cave province {prov} lacks the underground flag the game itself sets")
        if t & 3 == 3:
            bad("error", "small-large", f"province {prov} is both small and large")
        if bit(t, 30) and bit(t, 31):
            bad("error", "warm-cold", f"province {prov} is both warmer and colder")
        if bit(t, 25) and bit(t, 27):
            bad("error", "throne-conflict", f"province {prov} both wants and refuses a throne")
        if bit(t, 26) and bit(t, 9):
            bad("error", "start-conflict", f"province {prov} is both start and no-start")
        if wall and any(bit(t, b) for b in (2, 4, 5, 6, 7, 8, 11, 12, 23, 25, 26)):
            bad("error", "wall-mix", f"cave wall {prov} carries other terrain")
        if sum(bit(t, b) for b in (4, 5, 6, 7)) > 2:
            bad("warning", "too-rough", f"province {prov} has more than two difficult terrains")


def _lint_orders(m, terrain, count, bad) -> None:
    """Guardians, sites and people: each must belong to a province armies can stand in."""
    here, led, seen = 0, False, set()
    for nr, cmd, arg in m.commands:
        n = [int(a) for a in arg.split()] if re.fullmatch(r"\d+( \d+)*", arg) else []
        if cmd in ("land", "setland"):
            here, led = n[0] if n else 0, False
            if not 1 <= here <= count:
                bad("error", "land-range", f"line {nr}: #{cmd} on unknown province {here}")
            elif bit(terrain.get(here, 0), 36):
                bad("error", "land-in-wall", f"line {nr}: #{cmd} inside solid rock, province {here}")
            if here in seen:
                bad("warning", "land-twice", f"line {nr}: province {here} is set up twice")
            seen.add(here)
        elif cmd in IN_PROVINCE and not here:
            bad("error", "no-land", f"line {nr}: #{cmd} comes before any #land")
        elif cmd in ON_COMMANDER and not led:
            bad("error", "no-commander", f"line {nr}: #{cmd} comes before its #commander")
        if cmd == "commander":
            led = True
        elif cmd == "comname" and len(arg.strip().strip('"')) > 35:
            bad("warning", "long-name", f"line {nr}: the game keeps only 35 letters of {arg.strip()}")
        elif cmd in ("units", "bodyguards") and n and not 1 <= n[0] <= 500:
            bad("error", "squad-size", f"line {nr}: a squad of {n[0]}")
        elif cmd == "population" and n and not 0 <= n[0] <= 50000:
            bad("error", "population-range", f"line {nr}: {n[0]} people")
        elif cmd in ("groundcol", "rockcol", "fogcol") and n and max(n) > 255:
            bad("error", "colour-range", f"line {nr}: #{cmd} goes to 255")


def _lint_links(m, terrain, count, bad) -> None:
    links = set()
    for a, b in m.rows("neighbour"):
        k = (min(a, b), max(a, b))
        if a == b or k[0] < 1 or k[1] > count:
            bad("error", "bad-link", f"#neighbour {a} {b}")
        elif k in links:
            bad("warning", "repeated-link", f"#neighbour {a} {b} appears twice")
        links.add(k)
    blocked = set()
    for a, b, s in m.rows("neighbourspec"):
        k = (min(a, b), max(a, b))
        if k not in links:
            bad("error", "spec-without-link", f"#neighbourspec {a} {b} has no #neighbour")
        if s not in (0, 1, 2, 4, 8, 16, 33, 36):
            bad("warning", "border-code", f"border value {s} on {a}-{b} is not one the game writes")
        if s & 4:
            blocked.add(k)
    adj: dict[int, set[int]] = {i: set() for i in range(1, count + 1)}
    solid = {i for i, t in terrain.items() if bit(t, 36)}
    for a, b in links - blocked:
        if a in adj and b in adj:
            adj[a].add(b)
            adj[b].add(a)
        if (a in solid) != (b in solid):
            bad("error", "open-wall", f"border {a}-{b} leads into solid rock")
    todo = set(adj) - solid
    stuck = [i for i in todo if not adj[i]]
    if stuck and count > 1:
        bad("error", "sealed-province", f"no way in or out of {stuck[:5]}")
    if todo:
        seen, stack = set(), [min(todo)]
        while stack:
            i = stack.pop()
            if i not in seen:
                seen.add(i)
                stack += adj[i] - seen
        if todo - seen:
            bad("error", "split-plane", f"{len(todo - seen)} provinces cannot be reached from province {min(todo)}")


def _lint_starts(main: MapFile, counts, terrains, out) -> None:
    def bad(sev, code, text):
        out.append(Problem(sev, code, text, main.path.name))

    def look_up(number):
        for n, t in zip(counts, terrains):
            if number <= n:
                return t.get(number)
            number -= n
        return None

    starts = [s for s, in main.rows("start")]
    if len(starts) < 2:
        bad("warning", "few-starts", f"only {len(starts)} #start lines")
    if len(set(starts)) != len(starts):
        bad("error", "shared-start", "two starts in one province")
    for cmd, nrs in (("start", starts), ("specstart", [p for _, p in main.rows("specstart")]),
                     ("teamstart", [p for p, _ in main.rows("teamstart")])):
        for s in nrs:
            t = look_up(s) if s > 0 else None
            if t is None:
                bad("error", "start-range", f"#{cmd} on unknown province {s}")
            elif bit(t, 9) or bit(t, 36):
                bad("error", "start-blocked", f"#{cmd} on forbidden province {s}")
    dead = {int(a) for _, c, a in main.commands if c == "land" and a.isdigit()} & set(starts)
    if dead:
        bad("error", "land-on-start", f"#land wipes out the nation starting in {sorted(dead)}; use #setland")
