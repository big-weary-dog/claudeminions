"""Recorded fights turned back into armies: staged ones, and real attacks with what stood there and what scouts let us expect."""
from __future__ import annotations

from collections import Counter
from functools import lru_cache
from typing import NamedTuple

from ...battles import matchups, quick_battle
from ...battles.battle_forecast import RAW
from ...bot.bot_settings import Dials
from ...bot.questions import scouting, unit_strength
from ...bot.questions.fight_outcome import INDEPENDENTS, UNSEEN
from ...dominions import game_tables
from .. import army_drills

FEW = 3                         # a kind of leader that is there more often than this fights as a soldier


def squads(text: str) -> list[army_drills.Squad]:
    """The other way round from `army_drills.Army.key`."""
    return list(army_drills.Army.read("", text).squads)


def sides(d: dict) -> tuple[list[quick_battle.Group], list[quick_battle.Group]]:
    """Both armies of a staged fight."""
    ours = [quick_battle.Group(s.kind, s.count, s.x, s.order, s.target) for s in squads(d["army"])]
    led = army_drills.Army.read("", d["army"]).leaders
    ours += [quick_battle.chief(k, n) for k, n in Counter(led).items()] or [quick_battle.chief(unit_strength.LEADER, 1 + (len(ours) - 1) // 5)]
    head, troops = d["foe"].split(": ")
    theirs = [quick_battle.wild(*map(int, t.split("x"))) for t in troops.split()]
    return ours, theirs + [quick_battle.chief(k, n) for k, n in Counter(map(int, head.split("+"))).items()]


def _dismounted(army: dict) -> Counter:
    """The turn file lists horses and crews as units of their own. Everything else here names only the rider."""
    return Counter(matchups.dismounted({int(k): n for k, n in army.items()}))


@lru_cache(None)
def _leaders() -> frozenset[int]:
    lot = [game_tables.nation(n) for n in range(5, 150) if _nation(n)]
    out = {k for n in lot for some in (n.commanders, n.open_commanders, n.coast_commanders, n.home_commanders) for k in some}
    met = army_drills.garrisons()
    return frozenset(out | {k for g in met for k in g.chiefs} - {k for g in met for k, _ in g.troops})


def _nation(n: int) -> bool:
    try:
        return bool(game_tables.nation(n).name)
    except Exception:                                                                               # noqa: BLE001  not every number is a nation
        return False


@lru_cache(None)
def _by_name() -> dict[str, int]:
    out = {k.name: k.number for k in reversed(game_tables.kinds())}
    return out | {game_tables.kind(k).name: k for g in army_drills.garrisons() for k, _ in g.troops}


def _heads(army: Counter) -> Counter:
    """Who leads them, as far as their types tell."""
    return Counter({k: n for k, n in army.items() if k in _leaders() and n <= FEW})


class Met(NamedTuple):
    """A real attack as armies: ours, what stood there, and what the scouts let us expect. Empty if nobody wrote it down."""
    ours: list[quick_battle.Group]
    truth: list[quick_battle.Group]
    guess: list[quick_battle.Group]
    named: int                  # how many of those who stood there were of a type that scouts had named


def met(f: dict) -> Met:
    men = _dismounted(f["ours"])
    heads = _heads(men)
    men -= heads
    ours = quick_battle.drawn(dict(men), dict(heads or {unit_strength.LEADER: 1}))
    there = _dismounted(f["theirs"])
    chiefs = Counter(f["chiefs"]) if "chiefs" in f else _heads(there)       # older games did not note them
    there -= chiefs
    truth = [quick_battle.wild(k, n) for k, n in there.items()] + [quick_battle.chief(k, n) for k, n in chiefs.items()] if there else []
    names = {game_tables.kind(int(k)).name: int(k) for k in f["theirs"]}
    kinds = [k for n in f.get("kinds", []) if (k := names.get(n) or _by_name().get(n))]
    plain = [k for k in kinds if not game_tables.kind(k).mage]
    guess, fear = [], Dials().mage_fear if len(plain) < len(kinds) else 1.0
    if plain and f["seen"]:                                                 # as in questions/fight_outcome.py
        share = scouting.shares(tuple(kinds)) if f["foe"] <= INDEPENDENTS else dict.fromkeys(plain, 1 / len(plain))
        guess = [quick_battle.wild(k, round(_likely(f) * fear * part, 1)) for k, part in share.items()] + [quick_battle.chief(unit_strength.LEADER, 2)]
    return Met(ours, truth, guess, sum(n for k, n in there.items() if game_tables.kind(k).name in f.get("kinds", [])))


def _likely(f: dict) -> float:
    """How many the bot expected. Older games noted only the last report."""
    return (f.get("likely") or f.get("seen", 0)) * UNSEEN


def attack(f: dict) -> dict:
    """A real attack: how many there were, and the two numbers our odds are made of, for what the scouts said and for what stood there."""
    a = met(f)
    return {"men": _men(a.ours), "there": _men(a.truth), "seen": f.get("seen", 0), "likely": f.get("likely") or _likely(f), "won": f["won"], "named": a.named, "armies": a,
            "guess": RAW.parts(a.ours, a.guess) if a.guess else None, "truth": RAW.parts(a.ours, a.truth) if a.truth else None}


def _men(army: list[quick_battle.Group]) -> int:
    return round(sum(g.count for g in army if not g.chief))
