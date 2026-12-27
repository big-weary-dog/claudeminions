"""Colours. A style brings a base palette, the theme's mood recolours it, and a
theme may override single entries with ``"palette": {"colours": {"grass": "88aa44"}}``.
"""
from __future__ import annotations

from ..world import registry

BASE = {
    # land
    "grass": "8fa552", "grass2": "a7b463", "farm": ["cdb35a", "b9a447", "9dab4c", "c79d53", "86993f", "d8c477"],
    "hedge": "56693a", "forest": "4f6b35", "leaf": ["47702f", "578136", "3c6330", "6a8c3b"],
    "needle": ["2f5640", "386248", "2a4c3b"], "palm": ["6d9139", "5a8238"],
    "highland": "a08f5e", "highland2": "7f7a50", "swamp": "56603c", "swamp2": "6d6f3f", "pool": "2b4a45",
    "reed": "8c9150", "waste": "c9a56a", "waste2": "a97c4c", "sand": "dcc894",
    "rock": "8d8071", "rock2": "655c55", "snow": "eef2f6", "ice": "b9d3df",
    # water
    "sea0": "6fb8b0", "sea1": "3f8aa0", "sea2": "24587d", "deep": "15304f", "foam": "e6f1ea",
    "kelp": "2f6f55", "kelpleaf": ["3f8a55", "57a05a", "2f7350"], "gorge": "3e6480", "river": "4c91a8",
    # works
    "ash": "8d877e", "ash2": "6f6b68", "road": "d9bf8a", "border": "2a2116", "borderline": "d8cfae", "seaborder": "cfe8ea", "pass": "f1d9a0", "roof": "a83a2c", "gold": "f2c14a",
    "stone": "cfc6b4",
    # underworld
    "wall": "262129", "wall2": "3b323b", "cave": "80715f", "cave2": "665a50", "cave_forest": "3f5a50",
    "cave_highland": "85796d", "cave_swamp": "3f5560", "cave_waste": "6a4a44", "fungus": ["57e0c0", "7be08a", "c07be8"],
    "crystal": ["ff8a4a", "ffb35c", "ff6a5a"], "drip": "5fc6e6", "cavelight": "ffca85",
}

MOODS: dict[str, dict] = {
    "temperate": {},
    "autumn": {"grass": "b09a4a", "grass2": "c4a95a", "forest": "7a5a2c", "leaf": ["c4622a", "d98a2f", "a8402a", "e0ac3c", "8f7a30"],
               "farm": ["d9b04c", "c08d3e", "a98a3f", "cf9a4a", "8f8238", "e2c06a"], "hedge": "7a5530",
               "highland": "a5804c", "highland2": "84683f", "swamp": "665a36", "reed": "b08c46"},
    "blighted": {"grass": "8f8a62", "grass2": "a19970", "forest": "4d4a3c", "leaf": ["5c5a45", "6d6348", "4b4c40", "7d6a4a"],
                 "farm": ["a89a64", "948a58", "87855a", "a08860", "77754e", "b5a875"], "swamp": "4d5140", "pool": "3f4a2c",
                 "waste": "8e8478", "waste2": "6a5f58", "sand": "b0a88e", "sea0": "7d9a8c", "sea1": "56756f", "sea2": "39525a",
                 "deep": "202e38", "rock": "746e6a", "rock2": "504a4a", "river": "5f7f78", "highland": "857c60", "highland2": "69634f"},
    "desert": {"grass": "c2a75c", "grass2": "d3b96c", "forest": "8b8d45", "leaf": ["78893a", "8a9640", "667a35"],
               "highland": "b5814c", "highland2": "94623c", "waste": "e2b468", "waste2": "c78848", "sand": "f0d79c",
               "rock": "a8785a", "rock2": "7a5140", "farm": ["d8bd58", "a9b04c", "8fa045", "caa550", "e0c874", "7d9440"],
               "sea0": "5cc4b8", "sea1": "2f97a8", "sea2": "1b6285", "swamp": "6e7040"},
    "volcanic": {"grass": "7b7752", "grass2": "8d855c", "forest": "46503a", "leaf": ["4a5c36", "5a6638", "3d4c35", "6b5c36"],
                 "waste": "5a4a48", "waste2": "3a3032", "rock": "5d5150", "rock2": "38302f", "sand": "8a8078", "highland": "75654f",
                 "highland2": "574a40", "swamp": "4a4c38", "sea0": "6a9c9c", "sea1": "3f6f7f", "sea2": "274a60", "deep": "141f30",
                 "ember": "ff6a24", "snow": "d8d2ce"},
    "drowned": {"grass": "7f9e5e", "grass2": "93ad6b", "forest": "3f6644", "swamp": "4c6048", "pool": "2d5a5a", "sea0": "85c9b8",
                "sea1": "4a9a9e", "sea2": "2a6a84", "deep": "173a55", "sand": "d2cba0", "waste": "b3a57c", "waste2": "8c8060"},
    "verdant": {"grass": "7da048", "grass2": "95b255", "forest": "35572c", "leaf": ["2f6428", "3f7a2d", "275728", "558a34"],
                "highland": "7f8a4c", "highland2": "647244", "swamp": "46602f", "farm": ["b9b050", "9aa945", "84a040", "ab9f48", "74913a", "c8c065"]},
    "frozen": {"grass": "a3ad94", "grass2": "b7bfa8", "forest": "5b7268", "leaf": ["5a7a62", "6b8a6c", "4c6b5a"], "waste": "ccd2d2",
               "waste2": "a5b0b6", "highland": "9d9a88", "highland2": "7f8078", "rock": "8a9099", "rock2": "5c636f", "sand": "c9c8b8",
               "swamp": "69756a", "pool": "48656c", "sea0": "86bcc6", "sea1": "4d86a2", "sea2": "2c557c", "deep": "182f50",
               "farm": ["bdb786", "aab07f", "9ba878", "b5a878", "8b996e", "c9c498"], "river": "78aabf"},
    "golden": {"grass": "9fb04c", "grass2": "bcc260", "farm": ["e6c653", "d6b142", "b3bb4c", "dca94c", "99ab40", "f0d878"],
               "forest": "567832", "sand": "ecd8a0", "highland": "b39a5c", "sea0": "68c6bc", "sea1": "3494ac", "sea2": "1f6390"},
    "highland": {"grass": "84995a", "grass2": "9aab6a", "highland": "93875e", "highland2": "706c50", "rock": "8b8580", "rock2": "5d5a5c",
                 "forest": "46633c", "leaf": ["3f6639", "4d7640", "365936"]},
    "savannah": {"grass": "c0a850", "grass2": "d2bb62", "forest": "87893c", "leaf": ["7d8a34", "929a3c", "6a7a30"],
                 "highland": "b08d50", "highland2": "8f7042", "waste": "d49e5c", "waste2": "b0743f", "sand": "ead09a"},
    "gloom": {"grass": "6f7a56", "grass2": "808a62", "forest": "39473a", "leaf": ["3b5240", "4a5f42", "324638", "565c44"],
              "swamp": "3f4a3c", "swamp2": "545a44", "pool": "24383a", "highland": "716c5a", "highland2": "575548",
              "waste": "8b7f6a", "waste2": "675c50", "sea0": "5f8f8c", "sea1": "3c6674", "sea2": "26475c", "deep": "14263a",
              "farm": ["a39a5c", "8f8a50", "7f8850", "998a56", "70774a", "b0a86e"], "rock": "6e6a6c", "rock2": "484650"},
}


def merged(style_colours: dict, theme) -> dict:
    """Base, then style, then the theme's mood, then its own explicit colours."""
    if theme is None:
        return {**BASE, **style_colours}
    extra = theme.palette.get("colours", {})
    parents = theme.palette.get("blend")
    mood = blend(parents) if isinstance(parents, (list, tuple)) else MOODS.get(theme.palette.get("mood", ""), {})
    return {**BASE, **mood, **style_colours, **extra}


def blend(theme_names) -> dict:
    """Mix the colours of several themes, the first counting most. Unknown names are skipped."""
    sets = []
    for n in theme_names:
        if n in registry.themes:
            sets.append({**BASE, **MOODS.get(registry.themes.get(n).palette.get("mood", ""), {})})
    if not sets:
        return {}
    w = [1 / (k + 1.4) for k in range(len(sets))]
    total = sum(w)

    def avg(cols):
        v = [sum(k * int(c[i:i + 2], 16) for k, c in zip(w, cols)) / total for i in (0, 2, 4)]
        return "".join(f"{round(x):02x}" for x in v)

    out = {}
    for key, first in sets[0].items():
        vals = [s.get(key, first) for s in sets]
        if isinstance(first, list):          # keep every theme's trees and crops side by side
            out[key] = [c for v in vals for c in v]
        else:
            out[key] = avg(vals)
    return out
