"""User-facing configuration. One flat dataclass, JSON in and out.

Each field carries UI metadata, so the CLI and the web app build their
controls from :func:`schema` and never need to know about new options.
"""
from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field, fields
from typing import Any

from . import registry


MAX_REALMS = 5         # with the surface, the underworld and one spare plane for the arena, the game's 8 are full


class ConfigError(ValueError):
    pass


def opt(default: Any, label: str, help: str = "", *, group: str = "World", **meta: Any) -> Any:
    md = {"label": label, "help": help, "group": group, **meta}
    if isinstance(default, (dict, list)):
        return field(default_factory=lambda: type(default)(default), metadata=md)
    return field(default=default, metadata=md)


@dataclass
class MapConfig:
    # -- game --------------------------------------------------------------
    name: str = opt("", "Map name", "Leave blank to have one invented.", group="Game")
    seed: int = opt(1, "Seed", "Same seed and settings, same map.", group="Game", min=0, max=2**31 - 1)
    players: int = opt(6, "Players", "Total number of capitals.", group="Game", min=2, max=30)
    water_players: int = opt(0, "Water nations", "How many capitals start underwater.", group="Game", min=0, max=8)
    cave_players: int = opt(0, "Cave nations", "How many capitals start in the underworld.", group="Game", min=0, max=8)
    provinces_per_player: int = opt(16, "Provinces per player", "10-12 is a blitz, 15-18 standard, 20+ long.",
                                    group="Game", min=8, max=40)
    thrones: int = opt(0, "Thrones", "0 picks a sensible number.", group="Game", min=0, max=40)
    team_size: int = opt(1, "Team size", "2 or more places allies side by side.", group="Game", min=1, max=6)
    cap_ring: int = opt(5, "Capital neighbours", "Provinces touching each capital.", group="Game", min=4, max=8)

    # -- world -------------------------------------------------------------
    landform: str = opt("continents", "Landform", "The overall shape of the world.", choices="landforms")
    layout: str = opt("even", "Start layout", "How capitals are arranged.", choices="layouts")
    theme: str = opt("classic", "Theme", "Terrain mix, climate, colours and names.", choices="themes")
    water: float = opt(-1.0, "Water share", "Share of provinces that are sea. -1 uses the landform's own.",
                       min=-1.0, max=0.7, step=0.05)
    mountains: float = opt(1.0, "Mountains", "Multiplier on passes and walls.", min=0.0, max=2.5, step=0.1)
    rivers: float = opt(1.0, "Rivers", "Multiplier on river count.", min=0.0, max=2.5, step=0.1)
    roads: float = opt(0.3, "Roads", "Multiplier on roads between regions.", min=0.0, max=2.0, step=0.1)
    wrap: str = opt("both", "Wraparound", "Which map edges connect.", choices=["both", "horizontal", "none"])
    symmetry: str = opt("none", "Symmetry", "'twin' makes both halves of the world identical under a half turn.",
                        choices=["none", "twin"])
    aspect: float = opt(1.6, "Aspect ratio", "Width divided by height.", min=0.5, max=3.0, step=0.1)
    underworld: bool = opt(False, "Underworld", "Add a second plane of caves linked by gates.")
    underworld_size: float = opt(0.35, "Underworld size", "Cave provinces relative to the surface.",
                                 min=0.15, max=0.8, step=0.05)
    realms: list = opt([], "Realms beyond", "Extra planes to fight over, made anew for every map.", choices="realms", group="Realms")
    realm_danger: str = opt("deadly", "Danger", "How strong the guardians are. Uneasy forgives, deadly wrecks a careless army, doomed is for late wars.",
                            choices=["uneasy", "deadly", "doomed"], group="Realms")
    realm_depth: str = opt("rich", "Variety", "Subtle keeps realms plain. Rich gives each a twist. Wild stacks twists and stretches everything.",
                           choices=["subtle", "rich", "wild"], group="Realms")
    realm_recipe: dict = opt({}, "Realm recipe", "Optional: describe a realm of your own as JSON. See docs/map-maker/realms.md.", group="Realms", advanced=True)

    # -- look --------------------------------------------------------------
    style: str = opt("relief", "Art style", "How the map is painted.", group="Look", choices="styles")
    province_px: int = opt(170, "Detail", "Approximate province width in pixels.", group="Look", min=90, max=260)
    winter: bool = opt(True, "Winter image", "Also paint a snowy version.", group="Look")
    borders: bool = opt(True, "Draw borders", "Paint province borders into the image.", group="Look")

    # -- quality -----------------------------------------------------------
    candidates: int = opt(6, "Candidates", "Worlds to forge before keeping the best one.", group="Quality",
                          min=1, max=64)
    fairness: float = opt(1.0, "Fairness", "How hard to push for equal starts. 0 lets nature decide, 1 is as even as it gets.",
                          group="Quality", min=0.0, max=1.0, step=0.1)
    nations: list = opt([], "Nations", "Optional nation ids, one per capital, for tailored starts.", group="Game",
                        advanced=True)
    options: dict = opt({}, "Plugin options", "Free-form settings read by plugins.", group="Quality", advanced=True)

    # ----------------------------------------------------------------------
    def validate(self) -> "MapConfig":
        errs: list[str] = []
        for f in fields(self):
            v, md = getattr(self, f.name), f.metadata
            want = type(f.default) if f.default_factory is _MISSING_FACTORY else f.default_factory().__class__
            if want is float and isinstance(v, int) and not isinstance(v, bool):
                v = float(v)
                setattr(self, f.name, v)
            if not isinstance(v, want) or (want is int and isinstance(v, bool)):
                errs.append(f"{f.name}: expected {want.__name__}, got {type(v).__name__}")
                continue
            if want is float and not math.isfinite(v):
                errs.append(f"{f.name}: must be a finite number")
                continue
            if "min" in md and v < md["min"]:
                errs.append(f"{f.name}: {v} is below the minimum of {md['min']}")
            if "max" in md and v > md["max"]:
                errs.append(f"{f.name}: {v} is above the maximum of {md['max']}")
            choices = md.get("choices")
            if isinstance(choices, list) and v not in choices:
                errs.append(f"{f.name}: '{v}' is not one of {', '.join(choices)}")
            elif isinstance(choices, str):
                reg = getattr(registry, choices)
                errs += [f"{f.name}: '{x}' is not one of {', '.join(sorted(reg))}" for x in (v if isinstance(v, list) else [v])
                         if not isinstance(x, str) or x not in reg]
        if errs:
            raise ConfigError("; ".join(errs))
        if self.water_players + self.cave_players > self.players:
            errs.append("water nations plus cave nations exceed the number of players")
        if self.cave_players >= self.players:
            errs.append("at least one nation has to start on the surface")
        if self.cave_players and not self.underworld:
            errs.append("cave nations need the underworld switched on")
        if self.team_size > 1 and self.players % self.team_size:
            errs.append(f"{self.players} players do not split into teams of {self.team_size}")
        if self.symmetry == "twin" and (self.players % 2 or self.water_players % 2 or self.cave_players % 2):
            errs.append("twin symmetry needs even numbers of players, water nations and cave nations")
        if len(set(self.realms)) + bool(self.realm_recipe) > MAX_REALMS:
            errs.append(f"at most {MAX_REALMS} realms fit on one map")
        if self.realm_recipe:
            from ..generate.realm_recipes import RecipeError, check       # late, because recipes read the registry this module feeds
            try:
                check(self.realm_recipe, "your realm recipe")
            except RecipeError as exc:
                errs.append(str(exc))
        if self.nations and len(self.nations) != self.players:
            errs.append(f"nations lists {len(self.nations)} ids for {self.players} players")
        if errs:
            raise ConfigError("; ".join(errs))
        return self

    def to_dict(self) -> dict:
        return asdict(self)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2)

    @classmethod
    def from_dict(cls, data: dict) -> "MapConfig":
        known = {f.name for f in fields(cls)}
        extra = sorted(set(data) - known)
        if extra:
            raise ConfigError(f"unknown settings: {', '.join(extra)}")
        return cls(**data)

    def replace(self, **changes: Any) -> "MapConfig":
        return MapConfig.from_dict({**self.to_dict(), **changes})


_MISSING_FACTORY = fields(MapConfig)[0].default_factory


def schema() -> list[dict]:
    """Describe every option for a UI, with registry choices expanded."""
    out = []
    for f in fields(MapConfig):
        default = f.default if f.default_factory is _MISSING_FACTORY else f.default_factory()
        item = {"key": f.name, "type": type(default).__name__, "default": default, **f.metadata}
        choices = item.get("choices")
        if isinstance(choices, str):
            item["choices"] = getattr(registry, choices).describe()
        elif isinstance(choices, list):
            item["choices"] = [{"name": c, "label": c.title(), "help": ""} for c in choices]
        out.append(item)
    return out
