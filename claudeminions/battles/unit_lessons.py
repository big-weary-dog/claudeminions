"""What recorded fights have taught about types of soldiers, on top of the rules.

    lessons = Lessons.read()                # learned/unit_lessons.json. Nobody writes into it by hand
    lessons(ours, theirs)                   # a logarithm to add to the odds, 0 where we have learned nothing

Each type has a number: how much better, or worse, an army of nothing else does than the rules say. In a mixed army it counts by its share of
the gold. A type with few fights has a number close to 0. How the numbers are learned and judged is in
bot_lab/learn_unit_lessons.py, from recorded attacks, and then bot_lab/learn_staged_fights.py, from staged fights on top of that.
"""
from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path
from typing import NamedTuple

from ..dominions import game_tables
from . import quick_battle

TABLE = Path(__file__).parent / "learned" / "unit_lessons.json"
CROWD = 6                       # so many leaders are a court of its own
OURS, THEIRS, GARRISON = "ours", "theirs", "garrison"


class Trait(NamedTuple):
    side: str                   # OURS, THEIRS or GARRISON
    what: int | str             # a type of soldier, or something about their leaders


class Lesson(NamedTuple):
    worth: float                # a logarithm
    fights: int                 # it was learned from


def traits(ours: quick_battle.Force, theirs: quick_battle.Force) -> dict[Trait, float]:
    """Everything about a fight that something can be learned about, and how much of it there is, from 0 to 1."""
    chiefs = [g for g in theirs if g.chief and g.count > 0]
    out = {Trait(side, k): share for side, army in ((OURS, ours), (THEIRS, theirs)) for k, share in _shares(army).items()}
    if sum(g.count for g in chiefs) >= CROWD:
        out[Trait(GARRISON, f"{CROWD} leaders or more")] = 1.0
    if any(game_tables.kind(g.kind).mage for g in chiefs):
        out[Trait(GARRISON, "spellcasters")] = 1.0
    return out


def _shares(army: quick_battle.Force) -> dict[int, float]:
    gold: dict[int, float] = {}
    for g in army:
        if not g.chief:
            gold[g.kind] = gold.get(g.kind, 0) + g.count * max(1, game_tables.gold(g.kind))
    whole = sum(gold.values())
    return {k: x / whole for k, x in gold.items()} if whole else {}


@dataclass(frozen=True)
class Lessons:
    table: Mapping[Trait, Lesson]
    about: Mapping = field(default_factory=dict)            # the blend and the curve that go with it, and what it was made from

    def __call__(self, ours: quick_battle.Force, theirs: quick_battle.Force) -> float:
        return sum(self._worth.get(t, 0) * share for t, share in traits(ours, theirs).items())

    @cached_property
    def _worth(self) -> dict[Trait, float]:
        return {t: x.worth for t, x in self.table.items()}

    @classmethod
    def read(cls, path: Path = TABLE) -> "Lessons":
        d = json.loads(Path(path).read_text("utf-8"))
        return cls({Trait(r["side"], r["what"]): Lesson(r["worth"], r["fights"]) for r in d.pop("lessons")}, d)

    def write(self, path: Path = TABLE) -> None:
        rows = [json.dumps({"side": t.side, "what": t.what, "name": _name(t), "worth": round(x.worth, 3), "fights": x.fights}) for t, x in self._sorted()]
        head = "".join(f"  {json.dumps(k)}: {json.dumps(v)},\n" for k, v in self.about.items())
        Path(path).write_text("{\n" + head + '  "lessons": [\n    ' + ",\n    ".join(rows) + "\n  ]\n}\n", "utf-8")

    def _sorted(self) -> Iterable[tuple[Trait, Lesson]]:
        return sorted(self.table.items(), key=lambda x: (x[0].side, str(x[0].what).zfill(6)))


def _name(t: Trait) -> str:
    return game_tables.kind(t.what).name if isinstance(t.what, int) else t.what
