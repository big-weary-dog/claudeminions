"""Load every built-in and every plugin. Safe to call as often as you like."""
from __future__ import annotations

import importlib
import importlib.util
import json
from pathlib import Path
from typing import Iterable

from .world import registry
from .world.model import Theme

PACKAGE = Path(__file__).resolve().parent
REPO = PACKAGE.parents[1]
THEME_DIR = PACKAGE / "data" / "themes"
PLUGIN_DIR = REPO / "plugins"

BUILTINS = ("landforms", "invented_worlds", "capital_layouts", "player_slots", "provinces", "climate", "even_starts", "terrain", "borders",
            "underworld", "thrones", "realms", "names")
OPTIONAL = ("paint", "judge")
_done = False


def load_themes(folder: Path, *, replace: bool = False) -> list[str]:
    names = []
    for path in sorted(folder.glob("*.json")):
        try:
            theme = Theme.from_dict({"name": path.stem, **json.loads(path.read_text(encoding="utf-8"))})
        except (TypeError, ValueError) as exc:
            raise RuntimeError(f"theme {path.name} is not valid: {exc}") from exc
        registry.themes.add(theme.name, theme, replace=replace, label=theme.label, help=theme.help,
                            landform_hint=theme.landform_hint, mood=theme.palette.get("mood", ""))
        names.append(theme.name)
    return names


def recipes():
    return importlib.import_module(f"{__package__}.generate.realm_recipes")


def bootstrap(plugin_dirs: Iterable[str | Path] | None = None) -> None:
    global _done
    if not _done:
        for name in BUILTINS:
            importlib.import_module(f"{__package__}.generate.{name}")
        load_themes(THEME_DIR)
        recipes().load_realms(recipes().DATA)
        for name in OPTIONAL:
            full = f"{__package__}.{name}"
            if importlib.util.find_spec(full) is not None:
                importlib.import_module(full)
        if "relief" not in registry.styles:      # logic-only use, without the painter installed
            registry.styles.add("relief", None, label="Relief")
        _done = True
    for folder in ([PLUGIN_DIR] if plugin_dirs is None else plugin_dirs):
        folder = Path(folder)
        registry.load_plugins(folder)
        fresh = [p for p in (folder / "themes").glob("*.json") if p.stem not in registry.themes] \
            if (folder / "themes").is_dir() else []
        if fresh:
            load_themes(folder / "themes", replace=True)
        if any(p.stem not in registry.realms for p in (folder / "realms").glob("*.json")):
            recipes().load_realms(folder / "realms", replace=True)
