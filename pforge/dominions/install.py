"""Find the Steam copy of Dominions 6 and put maps where it looks for them."""
from __future__ import annotations

import os
import re
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

APP_ID = "2511500"
SIGNATURE = "-- Forged by Pantokrator Forge"


class InstallError(RuntimeError):
    pass


@dataclass(frozen=True)
class Install:
    folder: Path
    exe: Path
    build: str = ""


def steam_roots() -> list[Path]:
    roots: list[Path] = []
    if sys.platform == "win32":
        import winreg
        for hive, key, value in ((winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
                                 (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath")):
            try:
                with winreg.OpenKey(hive, key) as k:
                    roots.append(Path(winreg.QueryValueEx(k, value)[0]))
            except OSError:
                pass
        roots.append(Path(r"C:\Program Files (x86)\Steam"))
    else:
        roots += [Path.home() / ".steam/steam", Path.home() / ".local/share/Steam"]
    return list(dict.fromkeys(r.resolve() for r in roots if r.exists()))


def libraries(root: Path) -> list[Path]:
    found = [root]
    vdf = root / "steamapps" / "libraryfolders.vdf"
    if vdf.exists():
        for m in re.finditer(r'"path"\s+"([^"]+)"', vdf.read_text("utf-8", "replace")):
            found.append(Path(m.group(1).replace("\\\\", "\\")))
    return found


def find_install(roots: list[Path] | None = None) -> Install | None:
    """The installed game, or None. DOM6_EXE overrides the search."""
    override = os.environ.get("DOM6_EXE")
    if override and Path(override).exists():
        return Install(Path(override).parent, Path(override))
    names = ("Dominions6.exe",) if sys.platform == "win32" else ("dom6_amd64", "dom6.sh")
    for root in steam_roots() if roots is None else roots:
        for lib in libraries(root):
            manifest = lib / "steamapps" / f"appmanifest_{APP_ID}.acf"
            text = manifest.read_text("utf-8", "replace") if manifest.exists() else ""
            m = re.search(r'"installdir"\s+"([^"]+)"', text)
            build = re.search(r'"buildid"\s+"(\d+)"', text)
            folder = lib / "steamapps" / "common" / (m.group(1) if m else "Dominions6")
            for n in names:
                if (folder / n).exists():
                    return Install(folder, folder / n, build.group(1) if build else "")
    return None


def user_dir() -> Path:
    """The game's own data folder. Exists only after the game has been started once."""
    if os.environ.get("DOM6_CONF"):
        return Path(os.environ["DOM6_CONF"])
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA", Path.home() / "AppData/Roaming")) / "Dominions6"
    return Path.home() / ".dominions6"


def maps_dir() -> Path:
    if os.environ.get("DOM6_LOCALMAPS"):
        return Path(os.environ["DOM6_LOCALMAPS"])
    return user_dir() / "maps"


def is_ours(folder: Path) -> bool:
    main = folder / f"{folder.name}.map"
    return main.exists() and main.read_text("latin-1")[:200].startswith(SIGNATURE)


def install_map(map_folder: str | Path, target: Path | None = None) -> Path:
    """Copy an exported map into the game's maps folder and return where it went."""
    src = Path(map_folder)
    if not (src / f"{src.name}.map").exists():
        raise InstallError(f"{src} is not an exported map folder")
    if target is None:
        if not user_dir().exists():
            raise InstallError("Dominions 6 has not made its data folder yet. Start the game once, then try again.")
        target = maps_dir()
    dest = Path(target) / src.name
    if dest.resolve() == src.resolve():
        return dest
    if dest.exists() and any(dest.iterdir()):
        if not is_ours(dest):
            raise InstallError(f"a different map called '{src.name}' is already installed; rename yours")
        for f in dest.iterdir():
            if f.is_file() and re.fullmatch(rf"{re.escape(src.name)}(_plane\d+)?(_winter)?\.(map|tga)", f.name):
                f.unlink()
    dest.mkdir(parents=True, exist_ok=True)
    for f in src.iterdir():
        if f.is_file():
            shutil.copy2(f, dest / f.name)
    return dest
