"""Records where every soldier stands while Dominions works out a battle.

The game never writes this down, but it keeps every unit as a record in its memory while it hosts. This looks at those records, over and over,
and notes each change. It opens the game's process with the rights to read and to ask about it and no others, so it cannot change anything.
It only looks at a process that we started ourselves.

The places in memory belong to one build of the game (BUILD). With any other build there is no recording rather than a wrong one.
"""
from __future__ import annotations

import ctypes
import sys
import threading
import time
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


def watching(seen: list) -> Callable[[int], AbstractContextManager]:
    """For game.run_game(watch=...): puts the recording in *seen*. Where there can be none, the game runs without."""
    def watch(pid: int) -> AbstractContextManager:
        install = find_install()
        if sys.platform != "win32" or not install or install.build != BUILD:
            return nullcontext()
        try:
            r = Recorder(pid)
        except (RecorderError, OSError):
            return nullcontext()
        seen[:] = [r.recording]
        return r
    return watch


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
