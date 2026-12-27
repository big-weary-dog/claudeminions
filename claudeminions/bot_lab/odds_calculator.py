"""Works out a fight under any conditions: how likely we win, what it costs, and whether the scouting or the battle leaves us in doubt.

    ours = army("25 39, 1 34")                                      # numbers of types, or names that fit only one
    foe = enemy("about 50, 70: Militia, Archer")                    # two months of reports, 50% off at most. "about 50 +-10: ..." from a spy
    foe = enemy("40 30, 10 17, 2 34")                               # or everybody, to a man
    foe = enemy("nobody looked")
    for x in grid([ours], [foe], sizes=(10, 20, 30)): print(x)

Armies are written as for bot_lab/army_drills.py. The forecast knows types, numbers, leaders, how far ahead a squad stands, its order and its target. It does
not know the shape of a formation, how far sideways it stands, or the terrain: nobody has measured those, so they change nothing here.
"""
from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from typing import NamedTuple

from ..battles import quick_battle
from ..bot.questions import attack_odds, scouting, unit_strength
from ..dominions import game_tables
from . import army_drills
from .part_scores import table

REPORT = re.compile(r"about ([\d ,]+?)\s*(?:(?:\+-|±)\s*(\d+)%?)?\s*(?::\s*(.+))?$", re.IGNORECASE)
NOBODY = "nobody looked"
ORDERS = ("attack/closest", "hold and attack/closest", "attack/commanders", "attack/archers", "hold and attack/commanders", "fire/closest")


@dataclass(frozen=True)
class Ours:
    name: str
    line: tuple[quick_battle.Group, ...]

    @property
    def men(self) -> float:
        return sum(g.count for g in self.line if not g.chief)

    @property
    def types(self) -> list[int]:
        return list(dict.fromkeys(g.kind for g in self.line))

    def of(self, men: int) -> Ours:
        """The same mixture with so many soldiers."""
        return replace(self, line=tuple(g if g.chief else g._replace(count=g.count * men / self.men) for g in self.line))

    def led(self, chiefs: int) -> Ours:
        first = next(g for g in self.line if g.chief)
        return replace(self, line=tuple(g for g in self.line if not g.chief) + (first._replace(count=chiefs),))

    def told(self, how: str) -> Ours:
        """The first squad with another order."""
        order, target = how.split("/")
        return replace(self, name=f"{self.name} [{how}]", line=(self.line[0]._replace(order=order, target=target), *self.line[1:]))


@dataclass(frozen=True)
class Enemy:
    name: str
    lot: tuple[scouting.Garrison, ...]          # all that could be there, equally likely
    known: scouting.Known | None = None         # what we were told, or None if we know them to a man

    @property
    def types(self) -> list[int]:
        """Of an enemy known to a man. Scouts tell only names."""
        return [] if self.known else [k for k, _ in (*self.lot[0].troops, *self.lot[0].chiefs)]


class Line(NamedTuple):
    ours: Ours
    foe: Enemy
    chance: attack_odds.Chance


def army(text: str, nation: int = 0) -> Ours:
    """Whoever only leads is a leader, and an army without one gets one. With no order written, each squad gets the one that our bot would give it."""
    lot = army_drills.squads(text, army_drills.troops_of(nation) if nation else ())
    heads, _ = apart(lot)
    men = [s for s in lot if s.kind not in heads]
    if not men:
        raise army_drills.DrillError(f'"{text}" has no soldiers.')
    if "/" in text:
        line = [quick_battle.Group(s.kind, s.count, s.x, s.order, s.target) for s in men] + [quick_battle.chief(k, n) for k, n in heads.items()]
    else:
        line = quick_battle.drawn(Counter({k: sum(s.count for s in men if s.kind == k) for k in {s.kind for s in men}}), dict(heads))
    return Ours(text, tuple(line if heads else [*line, quick_battle.chief(unit_strength.LEADER, 1)]))


def enemy(text: str) -> Enemy:
    if text.strip().lower() == NOBODY:
        k = scouting.Known()
        return Enemy(text, scouting.possible(k), k)
    if m := REPORT.match(text.strip()):
        margin = int(m[2]) if m[2] else scouting.NEXT_DOOR
        if not m[3]:
            raise army_drills.DrillError(f'"{text}" names nobody. A scout always names one or two types: "{text.strip()}: Militia, Archer".')
        names = [_reported(part.strip()) for part in m[3].split(",") if part.strip()]
        k = scouting.told([(int(x), margin) for x in re.findall(r"\d+", m[1])], names)
        return Enemy(text, scouting.possible(k), k)
    lot = army_drills.squads(text)
    heads, men = apart(lot)
    return Enemy(text, (scouting.Garrison(tuple(heads.items()) or ((unit_strength.LEADER, 2),), tuple(men.items())),))


def _reported(name: str) -> str:
    """A scout tells a name and not which of the types that share it."""
    fits = [int(name)] if name.isdigit() else army_drills.named(name)
    if not fits:
        raise army_drills.DrillError(f"No troops are called {name}.")
    return game_tables.kind(fits[0]).name


def apart(lot: Iterable[army_drills.Squad]) -> tuple[Counter, Counter]:
    """Leaders and soldiers by type, told apart as in recorded fights."""
    all_of_them = Counter()
    for s in lot:
        all_of_them[s.kind] += s.count
    heads = Counter({g.kind: g.count for g in table.met({"ours": {}, "theirs": all_of_them, "seen": 0}).truth if g.chief})
    return heads, all_of_them - heads


def grid(armies: Iterable[Ours], foes: Sequence[Enemy], sizes: Sequence[int] = (), leaders: Sequence[int] = (),
         orders: Sequence[str] = ()) -> list[Line]:
    """Every army in every size, with every number of leaders and every order, against every enemy. Nothing given: as it is written."""
    lot = [b for a in armies for b in ([a.of(n) for n in sizes] or [a])]
    lot = [b for a in lot for b in ([a.led(n) for n in leaders] or [a])]
    lot = [b for a in lot for b in ([a.told(o) for o in orders] or [a])]
    return [Line(a, foe, attack_odds.chance(a.line, foe.lot, a.men)) for foe in foes for a in lot]


def look(ours: Ours, foe: Enemy) -> attack_odds.Another | None:
    """What one more month of scouting would be worth. None if there is nothing left to learn."""
    if foe.known is None:
        return None
    return attack_odds.another(ours.line, foe.known, ours.men) if foe.known.looks else attack_odds.first(ours.line, ours.men)
