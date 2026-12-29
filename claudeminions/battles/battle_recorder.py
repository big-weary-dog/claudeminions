"""Records what the game keeps to itself while Dominions works out a battle: on Windows where every soldier stands, on Linux every blow.

The game never writes this down, but it keeps every unit as a record in its memory while it hosts. This looks at those records, over and over,
and notes each change. It opens the game's process with the rights to read and to ask about it and no others, so it cannot change anything.
It only looks at a process that we started ourselves.

The places in memory belong to one build of the game (BUILD) and one system. With any other there is no recording rather than a wrong one,
and nothing that goes wrong here ever stops the game.

**The blows** are the game's own battle log, which its battle viewer shows with the keys 1 to 4. The game writes it to no file, but it fills
the same table while it hosts. `Blows` holds it, battle after battle, and battle_ledger.py adds it up.
"""
from __future__ import annotations

import ctypes
import gzip
import json
import os
import re
import struct
import sys
import threading
import time
from collections import Counter
from collections.abc import Callable
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from ..dominions.install import find_install

BUILD = "27060954"
UNITS, SIZE = 0x9AC0380, 0x108          # the table of units, and the length of one record
CLOCK = 0x56FF95C                       # ticks since the battle began
FIELDS = {"squad": (0x20, "<i4"), "goes_for": (0x24, "<i4"), "mount": (0x28, "<i4"), "kind": (0x80, "<i2"), "health": (0x82, "<i2"),
          "province": (0x84, "<i2"), "owner": (0xA0, "<i2"), "wait": (0xB0, "<i2"), "tired": (0xB8, "<i2"), "order": (0xCF, "i1"),
          "x": (0xEC, "<i4"), "y": (0xF0, "<i4")}
RECORD = np.dtype({"names": list(FIELDS), "formats": [f for _, f in FIELDS.values()], "offsets": [o for o, _ in FIELDS.values()], "itemsize": SIZE})
WHOLE = 150                             # looks between two at the whole table
GAP = 40                                # units that far apart in the table are read separately
READ, ASK = 0x0010, 0x0400              # PROCESS_VM_READ, PROCESS_QUERY_INFORMATION
MOST = 40_000                           # units looked at
# On Linux: the log's last row, its first row, the length of a row, and the round of the battle
LAST_ROW, ROWS, ROW, ROUND = 0x20FEB24, 0x14585E60, 0xD4, 0x28EEFFE8
FULL, DROPPED = 50_000, 10              # rows there are; when they are full the oldest ten make room
AGAIN = 200                             # rows read once more at each look: the game writes the dice first and then puts the blow above them
WINDOW, KEY = 4000, 8                   # rows looked through for ours when the table is full, and how many of them must be alike
REST = 0.0003                           # seconds between two looks
RESISTED = re.compile(r"Penetration roll .* resisted the effect$")


class RecorderError(RuntimeError):
    pass


@dataclass
class Recording:
    """What was seen, battle after battle. A battle is a list of (tick, units, their records), for each look at which one had moved or was hurt."""
    battles: list = field(default_factory=list)
    looks: int = 0
    longest: float = 0.0                # the longest time between two looks, in seconds
    seconds: float = 0.0
    error: str = ""

    def save(self, file: Path) -> None:
        """One array for every field, a row for every unit that had changed."""
        rows = [(i, t, u, r) for i, b in enumerate(self.battles) for t, u, r in b if len(u)]
        if not rows:
            return
        many = [len(u) for _, _, u, _ in rows]
        cols = {n: np.concatenate([r[n] for *_, r in rows]) for n in FIELDS}
        np.savez_compressed(file, battle=np.array([i for i, *_ in rows]), tick=np.array([t for _, t, *_ in rows]), many=np.array(many),
                            unit=np.concatenate([u for _, _, u, _ in rows]), **cols)

    @classmethod
    def load(cls, file: Path) -> Recording:
        out = cls()
        with np.load(file) as z:
            data = {n: z[n] for n in z.files}
        rows = np.zeros(len(data["unit"]), [(n, f) for n, (_, f) in FIELDS.items()])
        for n in FIELDS:
            rows[n] = data[n]
        ends = np.cumsum(data["many"]).tolist()
        for i, tick, a, b in zip(data["battle"].tolist(), data["tick"].tolist(), [0, *ends], ends):
            while len(out.battles) <= i:
                out.battles.append([])
            out.battles[i].append((tick, data["unit"][a:b], rows[a:b]))
        return out


@dataclass
class Blows:
    """The game's own log of each battle. A row is [round, who, whom, level, text]: numbers of units, -1 for nobody, and the level of detail
    at which the game's viewer shows it, 1 to 4. Of the dice (4) only spells that were resisted are kept.

    A file has the same as JSON, packed with gzip: {"build": ..., "error": "", "battles": [{"whole": true, "rows": [[2, 4394, 4373, 3, "Archer hit ..."], ...]}, ...]}.
    A battle that is not whole has lost some of its rows. *error* is what stopped the reading, if anything did."""
    battles: list[dict] = field(default_factory=list)
    looks: int = 0
    error: str = ""

    def save(self, file: Path) -> None:
        if self.battles or self.error:
            file.write_bytes(gzip.compress(json.dumps({"build": BUILD, "error": self.error, "battles": self.battles}, ensure_ascii=False, separators=(",", ":")).encode(), 6, mtime=0))

    @classmethod
    def load(cls, file: Path) -> Blows:
        told = json.loads(gzip.decompress(Path(file).read_bytes()))
        return cls(told["battles"], error=told["error"])


def watching(seen: list, blows: list | None = None, films: bool = True) -> Callable[[int], AbstractContextManager]:
    """For run_game(watch=...): puts the recording in *seen* on Windows, unless *films* is off, and the `Blows` in *blows* on Linux.
    Where there can be neither, the game runs without."""
    def watch(pid: int) -> AbstractContextManager:
        install = find_install()
        if not install or install.build != BUILD:
            return nullcontext()
        if sys.platform.startswith("linux") and blows is not None:
            reader = BlowReader(pid, install.exe.name)
            blows[:] = [reader.blows]
            return reader
        if sys.platform != "win32" or not films:
            return nullcontext()
        try:
            r = Recorder(pid)
        except (RecorderError, OSError):
            return nullcontext()
        seen[:] = [r.recording]
        return r
    return watch


class BlowReader:
    """``with BlowReader(pid, "dom6_amd64") as r: ...`` and then ``r.blows``. The process must be a child of ours: Linux lets nobody else read it."""

    def __init__(self, pid: int, program: str):
        self.pid, self.program, self.blows = pid, program, Blows()
        self.rows: list[list] = []                              # of the battle now going on: [round, who, whom, level, text]
        self.whole, self.last, self.quiet = True, -1, 0         # *last* is the place of our last row in the game's table
        self._stop, self._thread = threading.Event(), threading.Thread(target=self._run, daemon=True)

    def __enter__(self) -> BlowReader:
        self._thread.start()
        return self

    def __exit__(self, *_) -> None:
        self._stop.set()
        self._thread.join(10)

    def _run(self) -> None:
        try:
            base = self._base()
            file = os.open(f"/proc/{self.pid}/mem", os.O_RDONLY)
            try:
                while not self._stop.is_set() and self.look(lambda at, size: os.pread(file, size, base + at)):
                    self._stop.wait(REST)
            finally:
                os.close(file)
        except Exception as e:                                  # the game goes on without us
            self.blows.error, self.whole = str(e) or repr(e), False
        self._next()

    def _base(self) -> int:
        """Where Linux has put the program this time."""
        while not self._stop.wait(0.002):
            for line in Path(f"/proc/{self.pid}/maps").read_text().splitlines():
                where, _, offset, *_, name = line.split(maxsplit=5)
                if name.endswith(f"/{self.program}"):
                    return int(where.split("-")[0], 16) - int(offset, 16)
        raise RecorderError("The game's program was not found in its process.")

    def look(self, read: Callable[[int, int], bytes]) -> bool:
        """Take in what is new, with *read* (place, size) to look into the game. False when the game is gone."""
        data = read(LAST_ROW, 4)
        if len(data) < 4:
            return False
        last = struct.unpack("<i", data)[0]
        self.blows.looks += 1
        if not 0 <= last < FULL:
            return True
        if last >= FULL - DROPPED:
            self._take_full(read, last)
        elif last < self.last:
            if self.last >= FULL - DROPPED:                     # what the new battle has not written over yet
                self._take_full(read, self.last)
            else:
                self._take(read, max(last + 1, self.last - AGAIN), self.last, same=True)
            self._next()
            self._take(read, 0, last)
        elif last > self.last or self.quiet < 3:                # after the last blow come its dice, so look at it a few times more
            self.quiet = 0 if last > self.last else self.quiet + 1
            self._take(read, max(0, self.last - AGAIN), last)
        return True

    def _take(self, read: Callable, first: int, last: int, same: bool = False) -> None:
        """Rows *first* to *last* of the game's table, over those we have. *same*: they are known to be of the same battle."""
        if last < first:
            return
        new = self._rows(read, first, last)
        if not same and new and self._another(self.rows[first:], new):
            self._next()                                        # another battle, already longer than the one before
            if first:
                new = self._rows(read, 0, last)
                first = 0
        for old, row in zip(self.rows[first:], new):
            row[0] = old[0]
        self.rows[first:] = new
        self.last = last

    @staticmethod
    def _another(old: list[list], new: list[list]) -> bool:
        """Whether *new* is of another battle. Two in the same province begin alike, but then hardly any other row of the old one is left."""
        if not old or old[0][1:] != new[0][1:]:
            return bool(old)
        rest = Counter(tuple(r[1:]) for r in old[1:])
        return 2 * (rest & Counter(tuple(r[1:]) for r in new[1:])).total() < rest.total()

    def _take_full(self, read: Callable, last: int) -> None:
        """The table is full and moves up by ten rows again and again: find ours in it by what they say."""
        new = self._rows(read, last - WINDOW, last)
        at = max(0, len(self.rows) - AGAIN - KEY)
        key = [r[1:] for r in self.rows[at:at + KEY]]
        here = next((i for i in range(len(new) - len(key), -1, -1) if new[i][1:] == key[0] and [r[1:] for r in new[i:i + len(key)]] == key), None) if key else None
        if here is None:
            self.whole = False
            at, here = len(self.rows), 0
        for old, row in zip(self.rows[at:], new[here:]):
            row[0] = old[0]
        self.rows[at:] = new[here:]
        self.last = last

    @staticmethod
    def _rows(read: Callable, first: int, last: int) -> list[list]:
        data, now = read(ROWS + first * ROW, (last + 1 - first) * ROW), read(ROUND, 4)
        now = struct.unpack("<i", now)[0] if len(now) == 4 else 0
        return [[now, *struct.unpack_from("<iib", data, i), data[i + 10:i + ROW].split(b"\0", 1)[0].decode("latin-1")] for i in range(0, len(data) - ROW + 1, ROW)]

    def _next(self) -> None:
        """The battle is over. A row was seen in its round or later, so no row is of a later round than those after it."""
        for row, after in zip(self.rows[-2::-1], self.rows[:0:-1]):
            row[0] = min(row[0], after[0])
        if self.rows and any(r[4] for r in self.rows):
            self.blows.battles.append({"whole": self.whole and self.rows[0][4].startswith("Battle starting"),
                                       "rows": [r for r in self.rows if r[3] < 4 or RESISTED.search(r[4])]})
        self.rows, self.whole, self.last, self.quiet = [], True, -1, 0


class Recorder:
    """``with Recorder(pid) as r: ...`` and then ``r.recording``."""

    def __init__(self, pid: int):
        if sys.platform != "win32":
            raise RecorderError("Recording works on Windows only.")
        self.k = ctypes.WinDLL("kernel32", use_last_error=True)
        self.k.OpenProcess.restype = ctypes.c_void_p
        self.k.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
        self.k.ReadProcessMemory.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
        self.k.CloseHandle.argtypes = [ctypes.c_void_p]
        self.handle = self.k.OpenProcess(READ | ASK, 0, pid)
        if not self.handle:
            raise RecorderError(f"The game's process could not be opened for reading (error {ctypes.get_last_error()}).")
        self.recording, self._stop = Recording(), threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def __enter__(self) -> Recorder:
        self._thread.start()
        return self

    def __exit__(self, *_) -> None:
        self._stop.set()
        self._thread.join(10)
        self.k.CloseHandle(self.handle)

    def _base(self) -> int:
        """Where Windows has put the program this time."""
        ps = ctypes.WinDLL("psapi", use_last_error=True)
        ps.EnumProcessModules.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong, ctypes.c_void_p]
        first, need = ctypes.c_void_p(), ctypes.c_ulong()
        for _ in range(400):
            if ps.EnumProcessModules(self.handle, ctypes.byref(first), ctypes.sizeof(first), ctypes.byref(need)) and first.value:
                return first.value
            if self._stop.wait(0.005):
                break
        raise RecorderError("The game's program was not found in its process.")

    def _run(self) -> None:
        began, r = time.perf_counter(), self.recording
        self.k.GetCurrentThread.restype = ctypes.c_void_p
        self.k.SetThreadPriority.argtypes = [ctypes.c_void_p, ctypes.c_int]
        self.k.SetThreadPriority(self.k.GetCurrentThread(), 2)          # ours, so that nothing gets in between two looks
        try:
            self._watch(self._base())
        except Exception as e:                                  # the game goes on without us
            r.error = str(e)
        r.seconds = time.perf_counter() - began

    def _watch(self, base: int) -> None:
        """Read the whole table now and then, to learn who is on the field, and between that only their records, as fast as it goes."""
        r, tick = self.recording, ctypes.c_int()
        whole = (ctypes.c_char * (MOST * SIZE))()
        words = np.frombuffer(whole, "<i4").reshape(MOST, SIZE // 4)
        was, waits = np.full((MOST, 4), -9, np.int32), np.zeros(MOST, np.int16)
        records = np.frombuffer(whole, RECORD)
        read, handle, start, clock = self.k.ReadProcessMemory, self.handle, ctypes.addressof(whole), ctypes.addressof(tick)
        then, look, due, top, notes, last = -1, [], 0, MOST, None, time.perf_counter()
        while not self._stop.is_set():
            if not read(handle, base + CLOCK, clock, 4, None):
                if r.looks:
                    return                                      # the game is done
                time.sleep(0.002)
                continue
            now = tick.value
            if now < then or notes is None:
                notes = []
                r.battles.append(notes)
                was[:] = -9
                due, top = 0, MOST
            elif then == 0 < now:
                due, top = 0, MOST                              # everybody is on the field now
            then = now
            if due <= 0:
                if not read(handle, base + UNITS, start, top * SIZE, None):
                    return
                used = np.flatnonzero(words[:top, 32] & 0xFFFF)
                top = min(MOST, (int(used[-1]) if len(used) else 0) + 500)
                here = used[words[used, 59] >= 0]
                cuts = np.flatnonzero(np.diff(here) > GAP)
                runs = [(int(a), int(b) + 1) for a, b in zip(here[np.r_[0, cuts + 1]], here[np.r_[cuts, -1]])] if len(here) else []
                look = [(a, b, base + UNITS + a * SIZE, start + a * SIZE, (b - a) * SIZE, words[a:b, 59:61], words[a:b, 32:34],
                         was[a:b, :2], was[a:b, 2:], records["wait"][a:b], waits[a:b]) for a, b in runs or [(0, 1)]]
                due = WHOLE if now else 5
            else:
                for run in look:
                    if not read(handle, run[2], run[3], run[4], None):
                        return
                due -= 1
            r.looks += 1
            at = time.perf_counter()
            if now and at - last > r.longest:
                r.longest = at - last
            last = at
            for a, _, _, _, _, place, state, place_was, state_was, wait, wait_was in look:
                acted = wait > wait_was                         # it only ever counts down, until its unit does something
                if acted.any() or (place != place_was).any() or (state != state_was).any():
                    changed = np.flatnonzero(acted | (place != place_was).any(1) | (state != state_was).any(1))
                    notes.append((now, changed + a, records[changed + a].copy()))
                    place_was[changed], state_was[changed] = place[changed], state[changed]
                wait_was[:] = wait
