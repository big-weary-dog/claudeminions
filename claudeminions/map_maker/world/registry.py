"""Plugin registry.

Everything swappable in the map maker (landforms, start layouts, themes, render
styles, pipeline stages, metrics, realms) is an entry in a named registry. Built-ins
use exactly the same mechanism as user plugins, so anything we ship can be
replaced or extended by dropping a ``.py`` file in a plugin folder.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any, Callable, Iterator


class UnknownEntry(KeyError):
    """Asked for a name that nobody registered."""

    def __str__(self) -> str:
        return self.args[0]


class Registry:
    def __init__(self, kind: str):
        self.kind = kind
        self._items: dict[str, Any] = {}
        self._info: dict[str, dict] = {}

    def add(self, name: str, obj: Any, *, replace: bool = False, **info: Any) -> Any:
        if name in self._items and not replace:
            raise ValueError(f"{self.kind} '{name}' is already registered (pass replace=True to override)")
        self._items[name] = obj
        self._info[name] = {"name": name, "label": name.replace("_", " ").title(), "help": "", **info}
        return obj

    def register(self, name: str, *, replace: bool = False, **info: Any) -> Callable[[Any], Any]:
        """Decorator form of :meth:`add`."""
        return lambda obj: self.add(name, obj, replace=replace, **info)

    def get(self, name: str) -> Any:
        try:
            return self._items[name]
        except KeyError:
            known = ", ".join(sorted(self._items)) or "none"
            raise UnknownEntry(f"unknown {self.kind} '{name}'. Available: {known}") from None

    def info(self, name: str) -> dict:
        self.get(name)
        return dict(self._info[name])

    def names(self) -> list[str]:
        return list(self._items)

    def describe(self) -> list[dict]:
        return [dict(i) for i in self._info.values()]

    def __contains__(self, name: object) -> bool:
        return name in self._items

    def __iter__(self) -> Iterator[str]:
        return iter(self._items)

    def __len__(self) -> int:
        return len(self._items)


landforms = Registry("landform")   # fn(ctx) -> Field of elevation
layouts = Registry("layout")       # fn(ctx) -> (players, 2) array of capital positions
themes = Registry("theme")         # Theme instances
styles = Registry("style")         # render styles
stages = Registry("stage")         # fn(ctx) -> None; info["order"] sorts them
metrics = Registry("metric")       # fn(EvalContext) -> Metric
realms = Registry("realm")         # checked recipes (dicts), see map_maker/generate/realm_recipes.py


def load_plugins(folder: str | Path) -> list[str]:
    """Import every ``*.py`` in *folder* (not starting with ``_``). Returns names.

    A plugin is ordinary Python and runs with full access to this PC: only
    load files you trust.
    """
    folder = Path(folder)
    loaded: list[str] = []
    if not folder.is_dir():
        return loaded
    for path in sorted(folder.glob("*.py")):
        if path.name.startswith("_"):
            continue
        mod_name = f"claudeminions_plugin_{path.stem}"
        if mod_name in sys.modules:
            loaded.append(path.stem)
            continue
        spec = importlib.util.spec_from_file_location(mod_name, path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[mod_name] = module
        try:
            spec.loader.exec_module(module)
        except Exception as exc:
            del sys.modules[mod_name]
            raise RuntimeError(f"plugin {path.name} failed to load: {exc}") from exc
        loaded.append(path.stem)
    return loaded
