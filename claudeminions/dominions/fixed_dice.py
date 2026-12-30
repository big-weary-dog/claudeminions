"""The game's own dice, the same again: for comparing two bots from the same start.

    match.dice = "nuke_a 201"       # hosted_game.py asks `env` for each month; "" leaves the dice to the game

Two games with the same dice and the same orders are the same to the byte. From the first other order on they part, and luck is back.
Linux only, with a C compiler; elsewhere the dice stay free. The game's own folder is not touched: fixed_dice.c is loaded beside it.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import zlib
from functools import lru_cache
from pathlib import Path

SOURCE = Path(__file__).with_name("fixed_dice.c")


@lru_cache(1)
def library() -> Path | None:
    """fixed_dice.c, compiled once for each version of it. None without Linux or a C compiler."""
    compiler = shutil.which("cc") or shutil.which("gcc")
    if not sys.platform.startswith("linux") or not compiler:
        return None
    folder = Path(tempfile.gettempdir()) / f"claudeminions-dice-{os.getuid()}"
    folder.mkdir(mode=0o700, exist_ok=True)
    if folder.stat().st_uid != os.getuid():                     # somebody else's: never load what lies there
        return None
    file = folder / f"{hashlib.sha256(SOURCE.read_bytes()).hexdigest()[:16]}.so"
    if not file.exists():
        new = folder / f"{file.stem}.{os.getpid()}"
        done = subprocess.run([compiler, "-O1", "-shared", "-fPIC", "-o", new, SOURCE, "-ldl"], capture_output=True, text=True)
        if done.returncode:                                     # free dice without a word would pass for a difference between two bots
            raise RuntimeError(f"{compiler} cannot build {SOURCE.name}, so the dice cannot be fixed:\n{done.stderr}")
        new.replace(file)
    return file


def env(dice: str, month: int, tries: int, profile: Path) -> dict[str, str]:
    """What the game's surroundings must say for these dice in this month. A month that the game broke off gets others with the next of its *tries*.
    The game names temporary files at random in a folder that all games share, so with the same dice two at once would take each other's:
    each gets a folder of its own."""
    if not dice or not library():
        return {}
    own = profile / "run"
    own.mkdir(mode=0o700, parents=True, exist_ok=True)
    return {"LD_PRELOAD": str(library()), "DICE": str(zlib.crc32(f"{dice} {month} {tries}".encode())), "XDG_RUNTIME_DIR": str(own.resolve())}
