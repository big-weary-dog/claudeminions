"""Makes maps with MapNuke's own generator, without its window, ready for scripts/measure_expansion.py.

    python scripts/make_mapnuke_maps.py                                  six maps: nuke_a to nuke_f, 6 players, 24 lands each
    python scripts/make_mapnuke_maps.py --name big --count 12 --seed 50  big_a to big_l
    python scripts/make_mapnuke_maps.py --name dry --dry                 the same without any water, dry_a to dry_f
    python scripts/make_mapnuke_maps.py --provinces 16                   MapNuke's own size for 6 players
    python scripts/make_mapnuke_maps.py --nations 60 80 57 50 52 61      circles that suit these nations, each with a fixed start
    python scripts/make_mapnuke_maps.py --list                           MapNuke's layouts

The same seed and options give the same map. The first run fetches one fixed version of MapNuke (https://github.com/nuke-haus/mapnuke, GPL-3)
and builds it, both in out/mapnuke_program. That needs git, the network and the .NET 8 SDK, which can be had without being root:

    curl -sSL https://dot.net/v1/dotnet-install.sh -o dotnet-install.sh && bash dotnet-install.sh --channel 8.0

MapNuke's own files decide the terrain, borders, starts, thrones, caves, names and places of the lands, and write the .map files. Ours, in
scripts/mapnuke_without_unity, stand in for Unity and paint plain pictures: each point belongs to the nearest land.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OURS = Path(__file__).resolve().parent / "mapnuke_without_unity"
SOURCE = "https://github.com/nuke-haus/mapnuke"
VERSION = "c85334e25036f412305b20c75241924607a25db8"        # 13 September 2024, the newest
WANTED = ["/Assets/Scripts/**/*.cs", *(f"/Assets/{folder}/*.xml" for folder in ("Layouts", "Nations", "NameData", "NameFormats"))]
CUT = ("load_nation_data", "load_name_data", "set_province_names", "generate_cave_name", "generate_custom_name")
ANYBODY = "Generic Plains"                                   # what MapNuke calls a start that any nation may get


def fetched(home: Path) -> Path:
    """MapNuke's Assets folder, without its art."""
    source = home / VERSION
    if not source.exists():
        with tempfile.TemporaryDirectory(dir=home) as place:
            for command in (["init", "-q"], ["remote", "add", "origin", SOURCE], ["sparse-checkout", "set", "--no-cone", *WANTED],
                            ["fetch", "-q", "--depth", "1", "--filter=blob:none", "origin", VERSION], ["checkout", "-q", VERSION]):
                subprocess.run(["git", "-C", place, *command], check=True)
            keep(Path(place), source)
    return source / "Assets"


def keep(made: Path, there: Path) -> None:
    """Puts a finished folder in its place in one step, so that a run that was stopped leaves no half of one behind."""
    with tempfile.TemporaryDirectory(dir=there.parent) as place:
        whole = shutil.copytree(made, Path(place) / "whole")
        try:
            whole.rename(there)
        except OSError:
            if not there.exists():                  # otherwise another run was quicker; then theirs is the one
                raise


def cut_out(text: str, names: tuple[str, ...] = CUT) -> str:
    """These methods of MapNuke's GenerationManager, as they are, in a class of their own. The rest of it is about its window."""
    methods = []
    for name in names:
        found = re.search(rf"^    private [^\n]*\b{name}\([^\n]*\n    {{\n.*?^    }}\n", text, re.M | re.S)
        if not found:
            raise SystemExit(f"MapNuke's GenerationManager.cs has no {name}.")
        methods.append(found[0])
    using = "".join(f"using {n};\n" for n in ("System.Collections.Generic", "System.IO", "System.Linq", "System.Threading", "System.Xml.Serialization", "UnityEngine"))
    return using + "public partial class GenerationManager\n{\n" + "\n".join(methods) + "}\n"


def built(home: Path, assets: Path, dotnet: str) -> Path:
    """The program, built anew when our files or MapNuke's version changed."""
    parts = [*sorted(OURS.iterdir()), Path(__file__)]
    made_of = hashlib.sha256(VERSION.encode() + b"".join(p.read_bytes() for p in parts if p.is_file())).hexdigest()[:12]
    program = home / f"program_{made_of}"
    if not program.exists():
        with tempfile.TemporaryDirectory(dir=home) as place:
            code = Path(place) / "code"
            shutil.copytree(OURS, code)
            manager = (assets / "Scripts" / "Interactive" / "GenerationManager.cs").read_text("utf-8-sig")
            (code / "CutFromGenerationManager.cs").write_text(cut_out(manager.replace("\r\n", "\n")), "utf-8")
            run = subprocess.run([dotnet, "build", str(code / "mapnuke.csproj"), "-c", "Release", "-o", str(Path(place) / "program"), "--nologo",
                                  f"-p:MapNuke={(assets / 'Scripts').resolve()}"], capture_output=True, text=True, env=quiet())
            if run.returncode:
                raise SystemExit("The build failed:\n" + "\n".join(sorted({line for line in run.stdout.splitlines() if "error" in line})[:20]))
            keep(Path(place) / "program", program)
    return program / "mapnuke.dll"


def quiet() -> dict[str, str]:
    return os.environ | {"DOTNET_CLI_TELEMETRY_OPTOUT": "1", "DOTNET_NOLOGO": "1"}


def layouts(assets: Path) -> list[ET.Element]:
    return [one for file in sorted((assets / "Layouts").glob("*.xml")) for one in ET.parse(file).getroot().iter("Layout")]


def size(layout: ET.Element) -> tuple[int, int, int]:
    """Players, thrones and lands for each player."""
    kinds = [s.findtext("SpawnType") for s in layout.iter("Spawn")]
    players = kinds.count("PLAYER")
    return players, kinds.count("THRONE"), round(int(layout.findtext("XSize")) * int(layout.findtext("YSize")) / players)


def lattice(players: int) -> ET.Element | None:
    """MapNuke's own layout for 24 players, cut down to fewer: 24 lands and a throne for each, in blocks of 6 by 4 whose start and throne
    swap places from row to row. With an even number of rows this fits around the edges, so that all starts have the same surroundings."""
    shapes = [(players // rows, rows) for rows in range(2, players + 1, 2) if players % rows == 0]
    if not shapes:
        return None
    wide, high = min(shapes, key=lambda s: abs(s[0] * 6 * 2.56 - s[1] * 4 * 1.6))
    layout = ET.Element("Layout")
    for tag, value in (("Name", "MapNuke's layout for 24 players, cut down"), ("XSize", wide * 6), ("YSize", high * 4)):
        ET.SubElement(layout, tag).text = str(value)
    for row in range(high):
        for column in range(wide):
            for kind, x in (("PLAYER", 5 if row % 2 else 2), ("THRONE", 2 if row % 2 else 5)):
                spot = ET.SubElement(layout, "Spawn")
                for tag, value in (("X", column * 6 + x), ("Y", row * 4 + 2), ("SpawnType", kind)):
                    ET.SubElement(spot, tag).text = str(value)
    return layout


def chosen(known: list[ET.Element], players: int, provinces: int, name: str = "") -> ET.Element:
    """MapNuke's first layout that fits, or ours for 24 lands each, where it has none."""
    fitting = [one for one in known if size(one)[0] == players and (name or size(one)[2] == provinces) and name in ("", one.findtext("Name"))]
    ours = lattice(players) if provinces == 24 and not name else None
    if not fitting and ours is None:
        offers = ", ".join(sorted({f"{size(one)[2]} ({one.findtext('Name')})" for one in known if size(one)[0] == players})) or "nothing"
        raise SystemExit(f"No such layout. For {players} players MapNuke offers this many lands for each: {offers}. Even numbers of players can also have 24.")
    return fitting[0] if fitting else ours


def names(first: str, count: int) -> list[str]:
    if count > 26:
        raise SystemExit("26 maps at most under one name.")
    return [f"{first}_{chr(ord('a') + i)}" for i in range(count)]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--players", type=int, default=6)
    ap.add_argument("--provinces", type=int, default=24, help="lands for each player; the caves below come on top")
    ap.add_argument("--layout", default="", help="one of MapNuke's layouts by its name, whatever its size")
    ap.add_argument("--nations", nargs="+", default=[], help="numbers, or MapNuke's names like '(MA) Abysia (Cave)'; without it any nation may start anywhere")
    ap.add_argument("--seed", type=int, default=1, help="of the first map; the next ones count up")
    ap.add_argument("--count", type=int, default=6)
    ap.add_argument("--name", default="nuke")
    ap.add_argument("--out", type=Path, default=ROOT / "out" / "mapnuke")
    ap.add_argument("--dry", action="store_true", help="no lakes, neither above nor in the caves; not for nations that live in the sea")
    ap.add_argument("--list", action="store_true", help="show MapNuke's layouts")
    args = ap.parse_args()
    if not re.fullmatch(r"\w+", args.name):
        raise SystemExit("A name has only letters, digits and _.")
    home = ROOT / "out" / "mapnuke_program"
    home.mkdir(parents=True, exist_ok=True)
    assets = fetched(home)
    known = layouts(assets)
    if args.list:
        for one in sorted(known, key=size):
            print("{:3} players, {:2} thrones, {:2} lands each: ".format(*size(one)) + one.findtext("Name"))
        return
    nations = args.nations or [ANYBODY] * args.players
    if len(nations) != args.players or args.nations and len(set(nations)) != args.players:
        raise SystemExit(f"Name {args.players} different nations.")
    layout, maps = chosen(known, args.players, args.provinces, args.layout), names(args.name, args.count)
    if there := [n for n in maps if (args.out / n).exists()]:
        raise SystemExit(f"Already in {args.out}: {', '.join(there)}. Remove them or choose another --name.")
    dotnet = shutil.which("dotnet") or str(Path.home() / ".dotnet" / "dotnet")
    if not Path(dotnet).exists():
        raise SystemExit("The .NET 8 SDK is missing. See the top of this file for how to get it.")
    program = built(home, assets, dotnet)
    args.out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=home) as place:
        plan = Path(place) / "layout.xml"
        collection = ET.Element("NodeLayoutCollection")
        collection.append(layout)
        ET.ElementTree(collection).write(plan)
        jobs = [str(x) for i, n in enumerate(maps) for x in (n, args.seed + i)]
        if subprocess.run([dotnet, str(program), str(assets), place, str(plan), "|".join(nations), "dry" if args.dry else "wet", *jobs], env=quiet()).returncode:
            raise SystemExit("MapNuke stopped, see above.")
        for n in maps:
            shutil.move(Path(place) / "Export" / n, args.out / n)
    print("{} maps in {}: {} players, {} thrones, {} lands each, {}.".format(len(maps), args.out, *size(layout), layout.findtext("Name")))


if __name__ == "__main__":
    main()
