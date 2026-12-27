"""Only so many games at once on this computer, no matter which programs start them.

A running game needs almost half a gigabyte. Whoever wants to start one takes a slot first and waits if there is none. A slot is a
locked file: the system lets go of it when a program ends, however it ends, so nothing is left to clean up.
"""
from __future__ import annotations

import os
import random
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from typing import BinaryIO, Iterator

SLOTS = int(os.environ.get("DOMINIONS_GAMES", 3))
FOLDER = Path(tempfile.gettempdir()) / "claudeminions-games"

try:
    import msvcrt

    def _lock(file: BinaryIO) -> None:
        file.seek(0)
        msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
except ImportError:
    import fcntl

    def _lock(file: BinaryIO) -> None:
        fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)


def _free(slots: int, folder: Path) -> BinaryIO | None:
    """An open file that holds a slot until it is closed, or None if all are taken."""
    for n in range(slots):
        file = open(folder / f"{n}.lock", "ab")
        try:
            _lock(file)
            return file
        except OSError:
            file.close()
    return None


@contextmanager
def slot(slots: int = SLOTS, folder: Path = FOLDER) -> Iterator[None]:
    """Wait for a slot, and keep it as long as the block runs."""
    folder.mkdir(parents=True, exist_ok=True)
    while (file := _free(slots, folder)) is None:
        time.sleep(random.uniform(0.1, 0.3))
    with file:
        yield
