"""Background work: one thing at a time, with progress and a cancel button."""
from __future__ import annotations

import itertools
import threading
import time
import traceback
from typing import Any, Callable


class Cancelled(Exception):
    pass


class Job:
    def __init__(self, id: str, kind: str):
        self.id, self.kind = id, kind
        self.state = "running"            # running | done | failed | cancelled
        self.progress, self.message = 0.0, "Waking the forge"
        self.result: Any = None
        self.error = ""
        self.started = time.monotonic()
        self.ended: float | None = None
        self._stop = threading.Event()
        self.finished = threading.Event()

    def tick(self, fraction: float, message: str = "") -> None:
        """Progress callback handed to the worker. Raises when the user pressed stop."""
        if self._stop.is_set():
            raise Cancelled
        self.progress = max(self.progress, min(1.0, float(fraction)))
        if message:
            self.message = str(message)

    def cancel(self) -> None:
        self._stop.set()
        if self.state == "running":
            self.message = "Stopping"

    def to_dict(self) -> dict:
        return {"id": self.id, "kind": self.kind, "state": self.state, "progress": round(self.progress, 3),
                "message": self.message, "result": self.result, "error": self.error,
                "seconds": round((self.ended or time.monotonic()) - self.started, 1)}


class Busy(RuntimeError):
    pass


class Runner:
    KEEP = 40

    def __init__(self):
        self._jobs: dict[str, Job] = {}
        self._ids = itertools.count(1)
        self._lock = threading.Lock()

    def current(self) -> Job | None:
        return next((j for j in self._jobs.values() if j.state == "running"), None)

    def get(self, id: str) -> Job | None:
        return self._jobs.get(id)

    def start(self, kind: str, work: Callable[[Job], Any], expected: tuple[type[Exception], ...] = ()) -> Job:
        with self._lock:
            if self.current():
                raise Busy("The forge is already working. Stop that first, or wait for it to finish.")
            job = Job(str(next(self._ids)), kind)
            self._jobs[job.id] = job
            for old in [k for k, j in self._jobs.items() if j.state != "running"][: max(0, len(self._jobs) - self.KEEP)]:
                del self._jobs[old]

        def run() -> None:
            try:
                job.result = work(job)
                job.progress, state = 1.0, "done"
            except Cancelled:
                state = "cancelled"
            except expected as exc:
                job.error, state = str(exc), "failed"
            except Exception as exc:
                traceback.print_exc()
                job.error, state = f"Something broke while working: {type(exc).__name__}: {exc}", "failed"
            job.ended = time.monotonic()
            job.state = state
            job.finished.set()

        threading.Thread(target=run, daemon=True, name=f"forge-{job.id}").start()
        return job
