"""Scouting alone: given what we were told about a land, who may stand there, and how likely is each?

    k = told([(40, 50), (60, 50)], ["Militia", "Archer"])       # two months of reports, each with its margin in percent
    sizes(k)                                                    # ((27.2, 0.004), ...) every number that could be true, with its chance
    possible(k)                                                 # some garrisons, all equally likely, that stand for everything it could be

Nothing in here knows about our army or who wins: battles are the business of `KNOWN` in battles/battle_forecast.py, and questions/attack_odds.py puts both together.

What reports tell, checked on 10,883 of them against the garrisons that really stood there (docs/bot/findings.md, "Two doubts"):
- The number is off by anything within the margin, all equally likely, and is then rounded to tens. The errors of two months have nothing to do
  with each other, so every month narrows it down.
- The two most common types are named, the commoner one first. That is the same every month: looking again teaches nothing about the make-up.
  What does is how garrisons with these two names have looked in recorded fights, which is in scouting.json (made by scripts/learn_odds.py).
"""
from __future__ import annotations

import json
import math
from collections import Counter
from collections.abc import Iterable, Sequence
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

from ...battles import quick_battle
from ...dominions import game_tables
from . import garrisons, unit_strength, unscouted_lands

TABLE = Path(__file__).parents[2] / "battles" / "learned" / "scouting.json"
STEPS = 80                      # numbers looked at between the lowest and the highest that could be true
PARTS = 15                      # so many garrisons stand for all. With 3 make-ups in 5 sizes each, half of the doubt was missing
STRIDE = 7                      # the next make-up goes with the size so many further on, so that neither comes in the order of the other
WITHIN = 0.45                   # how far garrisons with the same two names stray from their middle, as a logarithm: a little less than all of them do
ILLUSIONS = 297, 3624           # Illusionists make them anew for every fight. They are no part of a garrison, though records of fights count them
NEXT_DOOR = 50                  # the margin of nearly all reports, in percent
RARE = 0.05                     # types that make up less than this on average are left out of `shares`: forecasts take as long as there are types
FIRST = 0.58                    # of those named, how many are of the first type, where no such garrison was ever met


class Known(NamedTuple):
    """What we were told. No looks at all if nobody has been there."""
    low: float = 0
    high: float = 0
    looks: int = 0
    names: tuple[str, ...] = ()                     # the types named, the commoner one first
    margin: int = NEXT_DOOR                         # of the best look, in percent
    counted: tuple[tuple[int, int], ...] = ()       # to a man, by type, if a battle showed them


class Garrison(NamedTuple):
    chiefs: tuple[tuple[int, float], ...]           # types and numbers
    troops: tuple[tuple[int, float], ...]

    @property
    def units(self) -> float:
        return sum(n for _, n in self.chiefs + self.troops)

    @property
    def names(self) -> tuple[str, ...]:
        """Of the two most common types, as a scout would name them."""
        return tuple(game_tables.kind(k).name for k, _ in sorted(self.troops + self.chiefs, key=lambda x: -x[1])[:2])

    def line(self) -> list[quick_battle.Group]:
        """As `clash` wants them."""
        return [quick_battle.wild(k, n) for k, n in self.troops] + [quick_battle.chief(k, n) for k, n in self.chiefs]


def told(reports: Iterable[tuple[int, int]], names: Sequence[str] = ()) -> Known:
    """From reports in the order they came: number and margin, 0 for a count that is exact."""
    row, margin = None, NEXT_DOOR
    for turn, (units, off) in enumerate(reports):
        row, margin = garrisons.report(row, 0, units, off, turn), min(margin, off)
    return Known(row["low"], row["high"], row["looks"], tuple(names), margin) if row else Known(names=tuple(names))


def hidden() -> tuple[Garrison, ...]:
    """For an independent land that looks empty to its neighbours. Somebody always stands there, so Illusionists hide them."""
    return _met(())


def met() -> tuple[Garrison, ...]:
    """Every garrison we know of."""
    return tuple(g for row in _book().values() for g in row["garrisons"]) + anybody()


def remembered(row: dict, kinds: Sequence[int]) -> Known:
    """From what `decisions/remembered_garrisons.py` keeps about a land."""
    many = tuple((int(k), n) for k, n in row.get("kinds", {}).items())
    return Known(row["low"], row["high"], row["looks"], tuple(game_tables.kind(k).name for k in kinds), counted=many)


def says(units: int, there: float, margin: int) -> float:
    """The chance that a scout reports *units* if *there* is the truth."""
    if margin <= 0:
        return float(abs(units - there) < 0.5)
    off, r = there * margin / 100, garrisons.ROUNDED
    return max(0.0, min(units + r, there + off) - max(units - r, there - off)) / (2 * off)


@lru_cache(8192)
def sizes(k: Known) -> tuple[tuple[float, float], ...]:
    """Every number that could be true, horses not counted, and the chance of each.

    Close to the lowest and the highest only a lucky rounding would have given the reports we got. Leaving that out, as `garrisons.between` does,
    puts the middle too low, and the more so the more reports there are."""
    middle, spread = usual(k.names) if k.names or k.looks else garrisons.USUAL, WITHIN if k.names else garrisons.SPREAD
    if k.looks and k.high - k.low < 0.5:
        return (((k.low + k.high) / 2, 1.0),)
    low, high = (k.low, k.high) if k.looks else (middle * math.exp(-3 * spread), middle * math.exp(3 * spread))
    up, down = (2 * garrisons.ROUNDED / (1 + s * k.margin / 100) for s in (1, -1))
    out = []
    for i in range(STEPS):
        x = low + (high - low) * (i + 0.5) / STEPS
        edge = min(1, (x - low) / up) * min(1, (high - x) / down) if k.looks and k.margin else 1
        out.append((x, x ** -(k.looks + 1) * math.exp(-(math.log(x / middle) / spread) ** 2 / 2) * edge))
    whole = sum(w for _, w in out)
    return tuple((x, w / whole) for x, w in out)


def few(lot: Sequence[tuple[float, float]], parts: int = PARTS) -> tuple[float, ...]:
    """So many numbers, all equally likely, that stand for all: the middle of the lowest part, of the next, and so on."""
    out, want, so_far = [], [(i + 0.5) / parts for i in range(parts)], 0.0
    for x, w in lot:
        so_far += w
        while len(out) < parts and so_far >= want[len(out)] - 1e-9:
            out.append(x)
    return tuple(out)


def _row(names: tuple[str, ...]) -> dict | None:
    return _book().get(names) or _book().get(names[::-1])


def _met(names: tuple[str, ...]) -> tuple[Garrison, ...]:
    """Garrisons with these two names as recorded fights met them. Empty if none was."""
    row = _row(names)
    return row["garrisons"] if row else ()


def usual(names: tuple[str, ...]) -> float:
    """How many there are in the middle one of such garrisons, before anybody counts."""
    row = _row(names)
    return row["size"] if row else garrisons.USUAL


def makeups(names: tuple[str, ...]) -> tuple[Garrison, ...]:
    """Garrisons with these two names as recorded fights met them, all equally likely. Those of whom a scout could name nobody are few and small."""
    if met := _met(names):
        return met
    if not names:
        return anybody()
    kinds = [k for n in names if (k := _numbers().get(n))]
    return (Garrison(((unit_strength.LEADER, 2),), tuple(zip(kinds, (FIRST, 1 - FIRST) if len(kinds) > 1 else (1.0,)))),)


def standing(lot: Iterable[tuple[int, float]]) -> tuple[tuple[int, float], ...]:
    """Without those who are conjured anew for every fight."""
    return tuple((k, n) for k, n in lot if k not in ILLUSIONS)


@lru_cache(None)
def anybody() -> tuple[Garrison, ...]:
    """Those of questions/unscouted_lands.py, for a land where nobody has looked."""
    return tuple(Garrison(tuple((k, chiefs.count(k)) for k in sorted(set(chiefs))), standing(troops)) for chiefs, troops in unscouted_lands.garrisons())


@lru_cache(None)
def shares(kinds: tuple[int, ...]) -> dict[int, float]:
    """What part of the soldiers of independents each type makes if a scout names *kinds*: the average of the garrisons met with these names,
    those with these very types if there are any, for three sorts of militia share one name.

    A report tells less than it seems to. It leaves out every third type, it names one of two types with the same name (barbarians with great
    swords and with mauls always stand together), and where there is only one name, it gives the two or three chiefs as the second."""
    plain = [k for k in kinds if not game_tables.kind(k).mage]
    if not plain:
        return {}
    lot = _met(tuple(game_tables.kind(k).name for k in kinds))
    fit = [sum(k in dict(g.troops + g.chiefs) for k in kinds) for g in lot]
    armies = [Counter({k: n for k, n in g.troops if not game_tables.kind(k).mage}) for g, fits in zip(lot, fit) if fits == max(fit)]
    armies = [a for a in armies if a] or [Counter(plain)]
    out = Counter()
    for a in armies:
        out.update({k: n / a.total() / len(armies) for k, n in a.items()})
    often = {k: part for k, part in out.items() if part >= RARE}
    return {k: part / sum(often.values()) for k, part in often.items()}


def sized(g: Garrison, units: float) -> Garrison:
    """The same garrison with so many in all. It keeps its leaders, and has more or fewer soldiers."""
    led, men = sum(n for _, n in g.chiefs), sum(n for _, n in g.troops)
    led = min(1.0, units / 2 / max(led, 1)) * led                           # a handful is not all leaders
    share = led / max(1, sum(n for _, n in g.chiefs))
    return Garrison(tuple((k, n * share) for k, n in g.chiefs), tuple((k, round(n / men * (units - led), 1)) for k, n in g.troops))


@lru_cache(8192)
def possible(k: Known, parts: int = PARTS) -> tuple[Garrison, ...]:
    """Garrisons, all equally likely, that stand for everything that could be there."""
    if k.counted:
        heads = {c for g in makeups(k.names) for c, _ in g.chiefs}
        chiefs = tuple(x for x in k.counted if (x[0] in heads or game_tables.kind(x[0]).mage) and x[1] <= 6)     # more than six of a type are troops
        return (Garrison(chiefs, tuple(x for x in k.counted if x not in chiefs) or k.counted),)
    if not k.looks and not k.names:
        return anybody()                                                    # they stand for all as they are
    many, looks = few(sizes(k), parts), makeups(k.names)
    return tuple(sized(looks[i * len(looks) // parts], many[(i * STRIDE + 3) % parts]) for i in range(parts))


@lru_cache(None)
def _numbers() -> dict[str, int]:
    """The first type of each name."""
    out: dict[str, int] = {}
    for k in game_tables.kinds():
        out.setdefault(k.name, k.number)
    return out


@lru_cache(None)
def _book() -> dict[tuple[str, ...], dict]:
    return book(json.loads(TABLE.read_text("utf-8"))["named"]) if TABLE.exists() else {}


def use(rows: list[dict]) -> None:
    """Another table in this process, to judge it with fights that it was not made from."""
    global _book
    table = book(rows)
    _book = lambda: table                                                   # noqa: E731
    sizes.cache_clear()
    shares.cache_clear()
    possible.cache_clear()


def book(rows: list[dict]) -> dict[tuple[str, ...], dict]:
    return {tuple(r["names"]): {"size": r["size"], "garrisons": tuple(Garrison(standing(g["chiefs"]), standing(g["troops"])) for g in r["garrisons"])}
            for r in rows}
