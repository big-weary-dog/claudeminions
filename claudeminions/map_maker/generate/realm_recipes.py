"""Realm recipes: what a plane beyond the surface may be made of. Pure data, strictly checked.

The realms we ship (``claudeminions/map_maker/data/realms/*.json``), realms in ``plugins/realms/*.json`` and a recipe
typed into the app all share one schema, described in docs/map-maker/realms.md. A recipe lists ingredients;
``generate.realms`` rolls a different realm from them for every map. Words must match exactly, so typing
mistakes are reported. Numbers are pulled into a safe range, so no recipe can break a map.
"""
from __future__ import annotations

import copy
import json
import re
from functools import lru_cache
from pathlib import Path

from ..world import registry
from ..world.model import LAND
from .realm_shapes import SHAPES

DATA = Path(__file__).resolve().parent.parent / "data" / "realms"
ROLES = ("hold", "crossing")
GULFS = ("lava", "stars", "clouds", "mist", "water")
PATTERNS = ("doors", "pairs", "great")
SLOTS = ("outer", "inner", "heart", "recruit")
WORDS = ("realm", "start", "middle", "end", "adjectives", "gate", "heart", "land")
SAFE = {"size": (0.10, 0.60), "wealth": (0.05, 1.5), "guard": (0.4, 1.6)}
MAX_TEXT = 200

# What a twist does to a realm is written in gen.realms; what it is called and where it fits is here.
TWISTS = {
    "great_gate": ("hold", "A single great gate leads in, and it is held like a fortress."),
    "many_doors": ("hold", "Every nation has two doors into it, each lightly watched."),
    "private_pockets": ("hold", "Every nation's door opens on a pocket of its own. They meet only at the middle."),
    "crown": ("hold", "A throne stands at its heart."),
    "hoards": ("hold", "Its treasure is split between several strongholds."),
    "barracks": ("hold", "Its recruiting halls stand just inside the doors."),
    "civil_war": ("both", "Two hosts hold it between them, and neither looks kindly on guests."),
    "long_bridge": ("crossing", "It is one long bridge, with every gate along its length."),
    "shattered": ("crossing", "It is a scatter of islands with thin spans between them."),
    "safe_harbour": ("crossing", "One quiet harbour lies in the middle, with nothing hunting there."),
    "toll_lord": ("crossing", "Something vast sits where the paths meet, and takes its toll."),
    "second_doors": ("crossing", "Every nation has two gates into it, near and far."),
}


class RecipeError(ValueError):
    """A recipe that cannot be used, with every reason in plain words."""


@lru_cache(maxsize=1)
def ingredients() -> dict:
    """{"units": {name: {id, power, hp}}, "sites": {name: {id, use, worth, gives}}}"""
    return json.loads((DATA / "_ingredients.json").read_text(encoding="utf-8"))


def merge(base: dict, extra: dict) -> dict:
    """*extra* over *base*. Only the word lists merge entry by entry; everything else replaces."""
    out = copy.deepcopy(base)
    for k, v in extra.items():
        out[k] = {**out.get(k, {}), **v} if k in ("names", "sites") and isinstance(v, dict) and isinstance(out.get(k, {}), dict) else copy.deepcopy(v)
    return out


def check(raw: dict, key: str = "recipe") -> dict:
    """A complete, safe recipe, or RecipeError naming everything wrong with it."""
    if not isinstance(raw, dict):
        raise RecipeError(f"{key}: a recipe is a JSON object, like {{\"based_on\": \"hell\", \"label\": \"My Hell\"}}")
    raw = dict(raw)
    parent = raw.pop("based_on", None)
    if parent is not None:
        if parent not in registry.realms:
            raise RecipeError(f"{key}: based_on names '{parent}'; known realms are {', '.join(registry.realms.names())}")
        raw = merge(registry.realms.get(parent), raw)
        raw["key"] = key                   # so it can share a map with the realm it is based on
    errs: list[str] = []
    known = ("key", "label", "help", "role", "size", "gulf", "shapes", "terrain", "wealth", "guard", "gates", "twists", "rosters", "sites",
             "names", "palettes", "story")
    errs += [f"unknown entry '{k}' (known: {', '.join(known[1:])})" for k in raw if k not in known]
    errs += [f"'{k}' is missing" for k in known[1:] if k not in raw]
    if errs:
        raise RecipeError(f"{key}: " + "; ".join(errs))
    pool, out = ingredients(), {"key": raw.get("key") or key}

    def text(v, where, limit=MAX_TEXT) -> str:
        if not isinstance(v, str) or not v.strip() or not v.isascii() or '"' in v or "\n" in v:
            errs.append(f"{where} needs one line of plain ASCII text without double quotes")
            return "?"
        if len(v) > limit:
            errs.append(f"{where} is longer than {limit} characters")
        return v.strip()

    def number(v, where, lo, hi) -> float:
        if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v:
            errs.append(f"{where} needs a number")
            return lo
        return float(min(max(v, lo), hi))

    def span(v, where, lo, hi) -> list[float]:
        pair = v if isinstance(v, list) and len(v) == 2 else [v, v]
        a, b = (number(x, where, lo, hi) for x in pair)
        return [min(a, b), max(a, b)]

    def weights(v, where, allowed, spans=False) -> dict:
        if not isinstance(v, dict) or not v:
            errs.append(f"{where} needs names with weights, such as {{\"{next(iter(allowed))}\": 1}}")
            return {}
        bad = [k for k in v if k not in allowed]
        if bad:
            errs.append(f"{where}: {', '.join(map(repr, bad))} not known (choose from {', '.join(allowed)})")
        got = {k: span(x, f"{where} {k}", 0, 20) if spans else number(x, f"{where} {k}", 0, 20) for k, x in v.items() if k in allowed}
        if got and not any(x[1] if spans else x for x in got.values()):
            errs.append(f"{where}: at least one weight must be above 0")
        return got

    def words(v, where, least=1, limit=60) -> list[str]:
        if not isinstance(v, list) or len(v) < least:
            errs.append(f"{where} needs a list of at least {least} text(s)")
            return ["?"]
        return [text(x, where, limit) for x in v[:80]]

    def picks(v, where, table, least=1) -> list[str]:
        plain = lambda s: s.lower().removeprefix("the ")
        loose = {plain(k): k for k in table}                    # "doom cloud" is close enough to "The Doom Cloud"
        got = [n if n in table else loose.get(plain(n), n) for n in words(v, where, least)]
        for n in got:
            if n != "?" and n not in table:
                near = [k for k in table if n.lower() in k.lower() or k.lower() in n.lower()][:3]
                errs.append(f"{where}: '{n}' is not in the ingredient list" + (f" (did you mean {', '.join(near)}?)" if near else ""))
        return list(dict.fromkeys(n for n in got if n in table))

    def templates(v, where, slots) -> list[str]:
        got = words(v, where, 1, MAX_TEXT)
        for t in got:
            extra = set(re.findall(r"\{([^{}]*)\}", t)) - set(slots)
            if extra or re.sub(r"\{\w+\}", "", t).strip("{} ") != re.sub(r"\{\w+\}", "", t).strip():
                errs.append(f"{where}: '{t}' may only use {', '.join('{' + s + '}' for s in slots)}")
        return got

    out["label"], out["help"] = text(raw["label"], "label", 40), text(raw["help"], "help")
    for k, allowed in (("role", ROLES), ("gulf", GULFS)):
        if raw[k] not in allowed:
            errs.append(f"{k} must be one of {', '.join(allowed)}")
        out[k] = raw[k]
    for k, (lo, hi) in SAFE.items():
        out[k] = span(raw[k], k, lo, hi)
    out["shapes"] = weights(raw["shapes"], "shapes", SHAPES)
    out["terrain"] = weights(raw["terrain"], "terrain", [t.value for t in LAND], spans=True)
    out["gates"] = weights(raw["gates"], "gates", PATTERNS)
    fits = [k for k, (role, _) in TWISTS.items() if role in (raw["role"], "both")]
    out["twists"] = weights(raw["twists"], "twists", fits) if raw["twists"] else {}
    out["rosters"] = []
    if not isinstance(raw["rosters"], list) or not raw["rosters"]:
        errs.append("rosters needs at least one host of guardians")
    else:
        for n, r in enumerate(raw["rosters"], 1):
            if not isinstance(r, dict) or not {"name", "units", "leaders"} <= set(r) <= {"name", "units", "leaders", "weight"}:
                errs.append(f"roster {n} needs name, units and leaders (weight is optional)")
                continue
            by = lambda x: pool["units"][x]["power"]
            out["rosters"].append({
                "name": text(r["name"], f"roster {n} name", 40), "weight": number(r.get("weight", 1), f"roster {n} weight", 0.1, 20),
                "units": sorted(picks(r["units"], f"roster {n} units", pool["units"]), key=by),
                "leaders": sorted(picks(r["leaders"], f"roster {n} leaders", pool["units"]), key=by)})
    out["sites"] = {}
    if not isinstance(raw["sites"], dict) or set(raw["sites"]) - set(SLOTS):
        errs.append(f"sites may have the lists {', '.join(SLOTS)}")
    else:
        out["sites"] = {k: picks(raw["sites"].get(k, []), f"sites {k}", pool["sites"], 0) for k in SLOTS}
    out["names"] = {}
    if not isinstance(raw["names"], dict) or set(raw["names"]) != set(WORDS):
        errs.append(f"names needs exactly these lists: {', '.join(WORDS)}")
    else:
        out["names"] = {k: words(v, f"names {k}", 4 if k in ("start", "end", "adjectives", "land") else 1, 24)
                        for k, v in raw["names"].items() if k != "realm"}
        out["names"]["realm"] = templates(raw["names"]["realm"], "names realm", ("root", "adj"))
    out["palettes"] = []
    if not isinstance(raw["palettes"], list) or not raw["palettes"]:
        errs.append("palettes needs at least one set of colours")
    else:
        shape = {"ground": 2, "ridge": 0, "growth": 0, "gulf": 3, "glow": 0, "light": 0}
        for n, p in enumerate(raw["palettes"], 1):
            if not isinstance(p, dict) or set(p) - {"name", "weight", "waste", "farm"} != set(shape):
                errs.append(f"palette {n} needs {', '.join(shape)}")
                continue
            for k, count in {**shape, **{k: 0 for k in ("waste", "farm") if k in p}}.items():
                cols = p[k] if count else [p[k]]
                if not isinstance(cols, list) or len(cols) != (count or 1) or not all(isinstance(c, str) and re.fullmatch(r"[0-9a-fA-F]{6}", c) for c in cols):
                    errs.append(f"palette {n} {k} needs {count or 'one'} colour(s) like 'ff8040'")
            out["palettes"].append({**p, "name": text(p.get("name", f"palette {n}"), f"palette {n} name", 40),
                                    "weight": number(p.get("weight", 1), f"palette {n} weight", 0.1, 20)})
    out["story"] = templates(raw["story"], "story", ("name", "host", "Host"))
    if errs:
        raise RecipeError(f"{key}: " + "; ".join(errs))
    return out


def load_realms(folder: Path, *, replace: bool = False) -> list[str]:
    """Register every recipe in *folder*. The file name becomes the realm's id."""
    names = []
    for path in sorted(folder.glob("*.json"), key=lambda p: (p.stem != "hell", p.stem != "void", p.stem)):
        if path.name.startswith("_"):
            continue
        try:
            spec = check({**json.loads(path.read_text(encoding="utf-8"))}, path.stem)
        except ValueError as exc:
            raise RuntimeError(f"realm {path.name} is not valid: {exc}") from exc
        registry.realms.add(path.stem, spec, replace=replace, label=spec["label"], help=spec["help"], role=spec["role"])
        names.append(path.stem)
    return names


__all__ = ["RecipeError", "TWISTS", "check", "ingredients", "load_realms"]