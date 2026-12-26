"""Recorded fights turned back into armies: staged ones, and real attacks with what stood there and what scouts let us expect."""
from __future__ import annotations

from collections import Counter
from functools import lru_cache
from typing import NamedTuple

from ..players import clash, gamedata
from ..players.ask import strength
from ..players.ask.fights import UNSEEN
from ..players.dials import Dials
from ..players.forecast import RAW
from . import drill

FEW = 3                         # a kind of leader that is there more often than this fights as a soldier


def squads(text: str) -> list[drill.Squad]:
    """The other way round from `drill.Army.key`."""
    return drill.squads(text)


def sides(d: dict) -> tuple[list[clash.Group], list[clash.Group]]:
    """Both armies of a staged fight."""
    ours = [clash.Group(s.kind, s.count, s.x, s.order, s.target) for s in squads(d["army"])]
    ours.append(clash.chief(strength.LEADER, 1 + (len(ours) - 1) // 5))
    head, troops = d["foe"].split(": ")
    theirs = [clash.wild(*map(int, t.split("x"))) for t in troops.split()]
    return ours, theirs + [clash.chief(k, n) for k, n in Counter(map(int, head.split("+"))).items()]


def _dismounted(army: dict) -> Counter:
    """The turn file lists horses as units of their own. Everything else here names only the rider."""
    out = Counter({int(k): n for k, n in army.items()})
    out -= Counter({m: n for k, n in list(out.items()) if (m := gamedata.kind(k).value(gamedata.MOUNT)) > 0})
    return out


@lru_cache(None)
def _leaders() -> frozenset[int]:
    lot = [gamedata.nation(n) for n in range(5, 150) if _nation(n)]
    out = {k for n in lot for some in (n.commanders, n.open_commanders, n.coast_commanders, n.home_commanders) for k in some}
    met = drill.garrisons()
    return frozenset(out | {k for g in met for k in g.chiefs} - {k for g in met for k, _ in g.troops})


def _nation(n: int) -> bool:
    try:
        return bool(gamedata.nation(n).name)
    except Exception:                                                                               # noqa: BLE001  not every number is a nation
        return False


@lru_cache(None)
def _by_name() -> dict[str, int]:
    out = {k.name: k.number for k in reversed(gamedata.kinds())}
    return out | {gamedata.kind(k).name: k for g in drill.garrisons() for k, _ in g.troops}


def _heads(army: Counter) -> Counter:
    """Who leads them, as far as their types tell."""
    return Counter({k: n for k, n in army.items() if k in _leaders() and n <= FEW})


class Met(NamedTuple):
    """A real attack as armies: ours, what stood there, and what the scouts let us expect. Empty if nobody wrote it down."""
    ours: list[clash.Group]
    truth: list[clash.Group]
    guess: list[clash.Group]
    named: int                  # how many of those who stood there were of a type that scouts had named


def met(f: dict) -> Met:
    men = _dismounted(f["ours"])
    heads = _heads(men)
    men -= heads
    ours = clash.drawn(dict(men), dict(heads or {strength.LEADER: 1}))
    there = _dismounted(f["theirs"])
    chiefs = Counter(f["chiefs"]) if "chiefs" in f else _heads(there)       # older games did not note them
    there -= chiefs
    truth = [clash.wild(k, n) for k, n in there.items()] + [clash.chief(k, n) for k, n in chiefs.items()] if there else []
    names = {gamedata.kind(int(k)).name: int(k) for k in f["theirs"]}
    kinds = [k for n in f.get("kinds", []) if (k := names.get(n) or _by_name().get(n))]
    plain = [k for k in kinds if not gamedata.kind(k).mage]
    guess, fear = [], Dials().mage_fear if len(plain) < len(kinds) else 1.0
    if plain and f["seen"]:                                                 # as in ask/fights.py
        guess = [clash.wild(k, round(_likely(f) * fear / len(plain), 1)) for k in plain] + [clash.chief(strength.LEADER, 2)]
    return Met(ours, truth, guess, sum(n for k, n in there.items() if gamedata.kind(k).name in f.get("kinds", [])))


def _likely(f: dict) -> float:
    """How many the bot expected. Older games noted only the last report."""
    return (f.get("likely") or f.get("seen", 0)) * UNSEEN


def attack(f: dict) -> dict:
    """A real attack: how many there were, and the two numbers our odds are made of, for what the scouts said and for what stood there."""
    a = met(f)
    return {"men": _men(a.ours), "there": _men(a.truth), "seen": f.get("seen", 0), "likely": f.get("likely") or _likely(f), "won": f["won"], "named": a.named, "armies": a,
            "guess": RAW.parts(a.ours, a.guess) if a.guess else None, "truth": RAW.parts(a.ours, a.truth) if a.truth else None}


def _men(army: list[clash.Group]) -> int:
    return round(sum(g.count for g in army if not g.chief))
