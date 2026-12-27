"""Only so many games at once on this computer, no matter which programs start them.

Whoever wants to start one takes a slot first and waits if there is none. A slot is a
locked file: the system lets go of it when a program ends, however it ends, so nothing is left to clean up.
"""
from __future__ import annotations

import os
import random
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from typing import BinaryIO, Iterator

FEW = 3                         # where we cannot tell what the computer has to spare
NEEDS = 0.8                     # gigabytes for a game and the Python that plays it: 12 of them on MapNuke maps took 9.5 at the most. A staged battle takes the same 0.46 for the game itself
CORES, MEMORY = 0.75, 1 / 3     # shares of the computer that games may take; hosting keeps one core busy
FENCED = 0.9                    # and of the memory a control group allows us, which is there for nothing else


def _memory() -> float:
    """Gigabytes that games may take together, by the memory of this computer and by the limit that a control group (version 2) sets for this program. Linux only."""
    room = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") * MEMORY
    group = Path("/sys/fs/cgroup") / Path("/proc/self/cgroup").read_text().rpartition("::")[2].strip().lstrip("/")
    for folder in (group, *group.parents):
        limit = folder / "memory.max"
        if limit.exists() and (most := limit.read_text().strip()) != "max":
            room = min(room, int(most) * FENCED)
    return room / 1e9


def fitting(cores: int, memory: float) -> int:
    """How many games a computer with that many cores and gigabytes for games plays side by side."""
    return max(1, min(int(cores * CORES), int(memory / NEEDS)))


def _slots() -> int:
    if asked := os.environ.get("DOMINIONS_GAMES"):
        return int(asked)
    few = min(FEW, os.cpu_count() or 1)
    if not sys.platform.startswith("linux"):                # nobody has tried more on Windows yet
        return few
    try:
        return fitting(os.process_cpu_count() if hasattr(os, "process_cpu_count") else len(os.sched_getaffinity(0)), _memory())
    except (OSError, ValueError):
        return few


SLOTS = _slots()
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
