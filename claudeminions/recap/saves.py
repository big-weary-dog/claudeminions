"""Read a recap's map history from the saves of your own single-player game.

The game overwrites its save every turn, so run watch() while playing: it keeps a copy of
each turn. Afterwards history() gives who owned what, on every turn, for every nation.
"""
import shutil
import time
from pathlib import Path

from ..ai_wars.play import plane_files, read_links
from ..ai_wars.save_file import SaveError, read_save, turn_of
from ..map_maker.world import land_value


def keep(save, out):
    """Copy the save if its turn has not been kept yet. Returns the turn, or None."""
    save, out = Path(save), Path(out)
    turn = turn_of(save / "ftherlnd")
    target = out / f"turn{turn:03d}"
    if target.exists():
        return None
    half = out / f"turn{turn:03d}.part"
    shutil.rmtree(half, ignore_errors=True)
    shutil.copytree(save, half)
    if turn_of(half / "ftherlnd") != turn:      # the game wrote the next turn meanwhile
        shutil.rmtree(half)
        return None
    half.rename(target)
    return turn


def watch(save, out, every=2.0, minutes=None):
    """Keep every turn of a game until stopped. The game folder is only read."""
    end = time.time() + minutes * 60 if minutes else None
    last = None
    while end is None or time.time() < end:
        try:
            mark = (Path(save) / "ftherlnd").stat().st_mtime
            if mark == last and (turn := keep(save, out)) is not None:   # unchanged since the last look: fully written
                print(f"kept turn {turn}", flush=True)
            last = mark
        except (OSError, SaveError):
            pass                                # being written right now; look again
        time.sleep(every)


def history(kept, map_folder, game, nations):
    """{turn: {province: nation name}} from kept saves. Nobody's land is left out."""
    table = land_value.nations()
    ids = {}
    for name in nations:
        fits = [n for n, row in table.items() if row["name"] == name and row.get("era") == nations[name]]
        if len(fits) != 1:
            raise ValueError(f"There is no single {name} in the {nations[name]} era.")
        ids[fits[0]] = name
    links = read_links([f.read_text("latin-1") for f in plane_files(map_folder)])[2]
    out = {}
    for folder in sorted(Path(kept).glob("turn*/")):
        got = read_save(folder / "ftherlnd", links, set(ids), game)
        out[got.turn] = {p: ids[n] for p, n in got.owners.items() if n}
    return out
