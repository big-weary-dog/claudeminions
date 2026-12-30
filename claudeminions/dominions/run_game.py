"""Drive the real game without a window.

Dominions 6 has a text-only mode. We run it in a throwaway profile (its own
settings, saves, maps and mods folders) with a hard time limit, then read its
debug log. The user's real game folder is only ever read, never written.

Making or hosting a game needs the licence the game stores the first time it is
started from Steam. We never look for or work around it: if the game says the
key is missing, the check reports the stage "licence" and stops there.
"""
from __future__ import annotations

import ctypes
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .game_limit import slot
from .install import Install, find_install, user_dir

HEADLESS = ["--textonly", "--nosteam", "--nopopups", "--nocrashbox", "--nosound"]
STAGES = ("not_installed", "licence", "needs_pretender", "map_not_found", "parse", "setup", "created", "hosted")

# Messages found in the game's own executable (6.40). "no borders for plane" is not here on
# purpose: text mode prints it for every image map, the game's own included.
FAILURES = [
    ("licence", r"CD-key missing|Bad cd-key"),
    ("map_not_found", r"Map specified by --mapfile was not found|mapfile '.*' not found"),
    ("parse", r"failed to load map|parsemapfile error|bad #\w+|missing #mapsize|Bad map\.|Failed to render map tga"
              r"|imagefile not found|has no imagefile|requires a newer version|Dominions version is too old"
              r"|addxplane failed"),
    ("setup", r"Cannot find a legal start pos|No players|exceeding max value for map|king is no god"),
]


@dataclass
class RunResult:
    code: int | None          # None if we had to stop it
    output: str
    log: str
    seconds: float = 0.0

    @property
    def text(self) -> str:
        return self.output if self.output == self.log else self.output + "\n" + self.log


@dataclass
class GameCheck:
    ok: bool
    stage_reached: str
    reason: str
    log: str = ""
    turns: int = 0
    warnings: list[str] = field(default_factory=list)


def make_profile(folder: Path) -> dict[str, str]:
    env = dict(os.environ)
    for key, sub in (("CONF", "."), ("SAVE", "savedgames"), ("LOCALMAPS", "maps"), ("MODS", "mods")):
        (folder / sub).mkdir(parents=True, exist_ok=True)
        env[f"DOM6_{key}"] = str((folder / sub).resolve())
    return env


def linux_libraries(install: Install) -> str:
    """Where Linux finds the game's own libraries, and libGLU in Steam's runtime when the system has none."""
    here = [install.folder / "linux64", *sorted(install.folder.parent.glob("SteamLinuxRuntime*/*/files/lib/x86_64-linux-gnu"))]
    ours = Path(tempfile.gettempdir()) / f"claudeminions-libraries-{os.getuid()}"
    glu = next((f for folder in here[1:] for f in folder.glob("libGLU.so.1.*")), None)
    if glu:                                     # only this one: the runtime's other libraries may be older than the system's
        ours.mkdir(exist_ok=True)
        try:
            (ours / "libGLU.so.1").symlink_to(glu.resolve())
        except FileExistsError:
            pass
    return os.pathsep.join(filter(None, [str(here[0]), str(ours), os.environ.get("LD_LIBRARY_PATH", "")]))


def _dies_with_us() -> Callable[[], None]:
    """For the new process to call before it becomes the game: Linux then kills it as soon as we end, even when we are killed and cannot stop it ourselves.
    Linux looks at the thread that started it, and that one waits for the game."""
    prctl, us = ctypes.CDLL(None).prctl, os.getpid()                    # looked up here, for little is safe to do in the new process
    def ask() -> None:
        prctl(1, signal.SIGKILL)                                        # 1 is PR_SET_PDEATHSIG
        if os.getppid() != us:                                          # we ended before it could ask
            os._exit(1)
    return ask


def run_game(args: list[str], profile: Path, timeout: float = 120, install: Install | None = None,
             tick: Callable[[], None] | None = None, watch: Callable[[int], AbstractContextManager] | None = None,
             more: dict[str, str] | None = None) -> RunResult:
    """Run the game headless with *profile* as its world, below normal priority.

    Waits first if too many games are running already: see game_limit.py. Stops only the process it started.
    *tick* is called twice a second while the game runs; if it raises, the process is stopped and the exception passes through.
    *watch* is given the process number and is open while it runs. *more* is added to its environment.
    """
    install = install or find_install()
    if install is None:
        raise FileNotFoundError("Dominions 6 is not installed")
    env = make_profile(profile) | (more or {})
    log = profile / "log.txt"
    log.unlink(missing_ok=True)
    kw: dict = {}
    if sys.platform == "win32":
        info = subprocess.STARTUPINFO()
        info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        info.wShowWindow = 0
        kw = {"startupinfo": info, "creationflags": subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS}
    else:
        env["LD_LIBRARY_PATH"] = linux_libraries(install)
        env["DOM6_DATA"] = str(install.folder)
        env.pop("DISPLAY", None)
        env.pop("WAYLAND_DISPLAY", None)
        if sys.platform.startswith("linux"):
            kw = {"preexec_fn": _dies_with_us()}
    with slot():
        began = time.time()
        proc = subprocess.Popen([str(install.exe), *HEADLESS, *args], cwd=profile, env=env, stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **kw)
        out, code = b"", None
        try:
            with watch(proc.pid) if watch else nullcontext():
                while time.time() - began < timeout:
                    try:
                        out, _ = proc.communicate(timeout=0.5 if tick else timeout)
                        code = proc.returncode
                        break
                    except subprocess.TimeoutExpired:
                        if tick:
                            tick()
        finally:
            if proc.poll() is None:
                proc.kill()
                out, _ = proc.communicate()
        took = time.time() - began
    # Windows gets the diary in a file, Linux together with the rest of what the game prints
    return RunResult(code, _text(out), _text(log.read_bytes() if log.exists() else b"" if sys.platform == "win32" else out), took)


def _text(data: bytes) -> str:
    """The game writes names like Götvid one byte per letter; anything else it prints is plain ASCII."""
    lines = []
    for line in data.split(b"\n"):              # a few names are UTF-8, and both kinds can be in one log
        try:
            lines.append(line.decode("utf-8"))
        except UnicodeDecodeError:
            lines.append(line.decode("latin-1"))
    text = "\n".join(lines)
    return text.replace("\r\n", "\n").replace("\r", "\n")


def version(install: Install | None = None) -> str:
    with tempfile.TemporaryDirectory(prefix="claude-", ignore_cleanup_errors=True) as tmp:
        m = re.search(r"version ([\d.]+)", run_game(["--version"], Path(tmp), 20, install).output)
    return m.group(1) if m else ""


def list_nations(install: Install | None = None) -> dict[int, tuple[int, str]]:
    """{nation id: (era, name)} straight from the installed game."""
    with tempfile.TemporaryDirectory(prefix="claude-", ignore_cleanup_errors=True) as tmp:
        out = run_game(["--listnations"], Path(tmp), 20, install).output
    era, found = 0, {}
    for line in out.splitlines():
        if m := re.match(r"-+ Era (\d)", line):
            era = int(m.group(1))
        elif m := re.match(r"\s*(\d+)\s+(.+?),", line):
            found[int(m.group(1))] = (era, m.group(2))
    return found


def diagnose(text: str, created: bool) -> tuple[str, str]:
    """(stage, message) from what the game said. Pure, so it can be tested without the game."""
    for stage, pattern in FAILURES:
        if m := re.search(rf"^.*(?:{pattern}).*$", text, re.M):
            return stage, m.group(0).strip()
    # "Something went wrong!": the game's own fatal-error banner, in Swedish, with the cause below it.
    if m := re.search(r"^N\S{1,4}got gick fel!\s*\n\s*(\S.*)$", text, re.M):
        cause = m.group(1).strip()
        return ("parse" if "can't open" in cause else "setup"), cause
    if created:
        return "created", "The game loaded the map and created a new game on it."
    return "setup", "The game stopped without creating a game and without naming a cause."


def pretender_files() -> list[Path]:
    """Pretenders the user has saved in the game's own menu."""
    folder = user_dir() / "savedgames" / "newlords"
    return sorted(folder.glob("*.2h")) if folder.exists() else []


def economy(log: str) -> list[tuple[int, int, int, int]]:
    """(province, terrain mask, population, resources) for each province the game reported while creating."""
    return [(int(a), int(b) & 0xFFFFFFFF, int(c), int(d)) for a, b, c, d in
            re.findall(r"^land (\d+) \(spec(-?\d+)\) pop (\d+) bres (\d+)", log, re.M)]


def split_pretender(name: str) -> tuple[int, str]:
    """'mid_ulm_0.2h' -> (2, 'mid_ulm.2h'): the era, and the name the game expects in a save folder."""
    era = {"early": 1, "mid": 2, "late": 3}.get(name.split("_")[0], 2)
    return era, re.sub(r"(_\d+)?\.2h$", ".2h", name)


def rivals(era: int, own_file: str, count: int, table: dict[int, tuple[int, str]]) -> list[int]:
    """Nations for the computer to play: ordinary land nations of the same era."""
    from ..map_maker.world.land_value import nations

    own = re.sub(r"[^a-z]", "", own_file.split("_", 1)[-1].removesuffix(".2h"))
    ours = nations()
    pool = [i for i, (e, name) in table.items()
            if e == era and re.sub(r"[^a-z]", "", name.lower()) != own and ours.get(i, {}).get("home", "land") == "land"]
    return pool[:count]


def start_lands(text: str) -> list[int]:
    """The lands where nations begin, in the order of the map file. A map may name a land in #start, in #specstart or in both."""
    return list(dict.fromkeys(int(n) for n in re.findall(r"^#(?:start|specstart \d+) (\d+)", text, re.M)))


def check_in_game(map_dir: str | Path, *, turns: int = 0, players: int | None = None, timeout: float = 180,
                  profile: str | Path | None = None, pretender: str | Path | None = None) -> GameCheck:
    """Have the real game create a game on this map, then optionally host *turns* turns against its AI.

    The human seat uses a copy of a pretender the user made; its nation simply stales each turn.
    """
    src = Path(map_dir)
    if find_install() is None:
        return GameCheck(False, "not_installed", "Dominions 6 was not found on this PC.")
    if profile is None:
        with tempfile.TemporaryDirectory(prefix="claude-", ignore_cleanup_errors=True) as tmp:
            return check_in_game(src, turns=turns, players=players, timeout=timeout, profile=tmp, pretender=pretender)
    gods = [Path(pretender)] if pretender else pretender_files()
    if not gods:
        return GameCheck(False, "needs_pretender",
                         "Make and save one pretender in the game's own menu, then run this check again.")
    profile = Path(profile)
    make_profile(profile)
    shutil.copytree(src, profile / "maps" / src.name, dirs_exist_ok=True)
    era, seat = split_pretender(gods[0].name)
    save = profile / "savedgames" / "claudecheck"
    if save.exists():
        shutil.rmtree(save)
    save.mkdir(parents=True)
    shutil.copy2(gods[0], save / seat)
    main = (src / f"{src.name}.map").read_text("latin-1")
    players = players or max(2, len(start_lands(main)))
    ai = [a for i in rivals(era, seat, players - 1, list_nations()) for a in ("--normai", str(i))]
    run = run_game(["-d", "-d", "--nomods", "--noundercaves", "--era", str(era), "--mapfile", f"{src.name}.map", *ai,
                    "--newgame", "claudecheck"], profile, timeout)
    state = save / "ftherlnd"
    stage, reason = diagnose(run.text, state.exists())
    if stage == "licence":
        reason = "The game has no licence key yet. Start Dominions 6 once from Steam, then run this check again."
    if run.code not in (0, 1, None) and stage != "created":
        stage, reason = "parse", f"The game crashed while loading the map (exit {run.code:#x}). {reason}"
    if run.code is None:
        reason = f"Stopped after {timeout:.0f} seconds. {reason}"
    result = GameCheck(stage == "created", stage, reason, run.text,
                       warnings=sorted(set(re.findall(r"^Warning: .*$", run.text, re.M))))
    for turn in range(turns if result.ok else 0):
        before = state.read_bytes()
        run = run_game(["-d", "--nomods", "--host", "claudecheck"], profile, timeout)
        result.log = run.text
        if run.code != 0 or state.read_bytes() == before:
            result.ok = False
            result.reason = f"Turn {turn + 2} could not be hosted (exit {run.code})."
            return result
        result.turns = turn + 1
        result.stage_reached = "hosted"
        result.reason = f"The game created a game on this map and hosted {turn + 1} turn(s) with {len(ai) // 2} AI nations."
    return result
