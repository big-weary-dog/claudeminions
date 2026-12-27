"""Is the stated chance to win right, easy fights and hard ones alike? Armies picked for their stated chance fight garrisons in the real game.

    pairs = draw(random.Random(1), 4000)                                            # (Army, Garrison), as many in each tenth of stated chance
    army_drills.Range(Path("out/Forge_Test"), book, exact=True).meet(pairs)         # the game fights them
    judge(read(book)).right                                                         # False if it is off anywhere, None with too few fights

Attacks in recorded games cannot tell: the bot only makes those it likes. Here every tenth of stated chance gets as many fights, every sort of
troops as many armies, and every kind of garrison as many visits. Types go by number all the way, from the staged army to the forecast.

The rule looks at every tenth of stated chance, every type of soldier of ours, and every sort of ours against every sort of garrison, because
errors one way and the other cancel in anything broader. A group is off if won and said are more than `ALLOWED` apart even after taking away the
margin of two standard errors. And the typical error of types and of matchups, less what luck alone makes of it, has to be under `TYPICAL`.
Garrisons with a mage or priest are shown apart and have no say.

The book keeps armies and garrisons, not what was said, so a changed forecast can be judged on fights that are already there.
"""
from __future__ import annotations

import json
import math
import random
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path

import numpy as np

from ..battles import matchups, quick_battle, unit_roles
from ..battles.battle_forecast import KNOWN, Forecaster
from ..battles.staged_battles import Squad, same_stage
from ..dominions import game_tables
from .army_drills import Army, Garrison, garrisons
from .part_scores.stats import Cases, average
from .random_battles import NATIONS, soldiers

ALLOWED = 0.10                  # a group is off when it misses by more than this and its margin together
ENOUGH = 100                    # fights without which nothing is said about a tenth
FEW = 20                        # the same for a type and for a matchup
TYPICAL = 0.05                  # the error that types, or matchups, may have on average beyond luck
SOME = 8                        # fights from which a type or matchup counts for that average
TENTHS = 10
SORTS = "heavy infantry", "light infantry", "archers", "riders", "big units"
HEAVY = 11                      # protection from which infantry is called heavy
BIG = 4                         # size from which somebody on foot is called big
LEADERS = 1, 1, 2, 3
CAN_LEAD = 50                   # what a commander of ours leads at least
DRILLED = 80, 12                # so good a leader and so many men stand in a line, as in decisions/formations.py
VARIED = 0.5                    # so many garrisons get other numbers than those met, for few kinds were met more than once
NUMBERS = 0.6, 1.5              # and that is how many times as many of each type
MOST = 150                      # soldiers in an army
TRIES = 40                      # armies tried against a garrison before another of its kind is taken


@dataclass(frozen=True)
class Judged:
    army: Army
    foe: Garrison
    said: float
    won: bool


@dataclass(frozen=True)
class Line:
    group: str
    fights: int
    said: float
    won: float
    margin: float                       # two standard errors of won minus said
    least: int = ENOUGH

    @property
    def gap(self) -> float:
        return self.won - self.said

    @property
    def verdict(self) -> str:
        if self.fights < self.least or not self.margin < 1:
            return "too few"
        return "OFF" if abs(self.gap) > ALLOWED + self.margin else "not proven off"

    def __str__(self) -> str:
        return f"{self.group:<34}{self.fights:6}   said {self.said:4.0%}   won {self.won:4.0%}   {100 * self.gap:+4.0f} ± {100 * self.margin:.0f}"


def sort(kind: int) -> str | None:
    """Which of `SORTS` a type belongs to. None for flyers on foot, of whom there are too few to buy."""
    k = game_tables.kind(kind)
    if unit_roles.role(kind) == "trample" or not k.rides and k.size >= BIG:
        return "big units"
    if k.rides:
        return "riders"
    if matchups.shoots(kind):
        return "archers"
    return None if k.flies else "heavy infantry" if k.cover[0] >= HEAVY else "light infantry"


def casters(foe: Garrison) -> bool:
    return any(k.mage or k.priest for k in map(game_tables.kind, foe.chiefs))


def said(army: Army, foe: Garrison, by: Forecaster = KNOWN) -> float:
    """The chance as our bot asks for it when it knows a garrison to a man."""
    men: Counter = Counter()
    for s in army.squads:
        men[s.kind] += s.count
    theirs = [quick_battle.wild(k, n) for k, n in foe.troops] + [quick_battle.chief(k, n) for k, n in Counter(foe.chiefs).items()]
    return by(quick_battle.drawn(men, Counter(army.leaders)), theirs).win


# whom to stage

@lru_cache(None)
def captains(nation: int) -> tuple[int, ...]:
    """Its commanders who only lead."""
    n = game_tables.nation(nation)
    return tuple(k.number for k in map(game_tables.kind, dict.fromkeys((*n.commanders, *n.home_commanders)))
                 if not k.mage and not k.priest and k.leads >= CAN_LEAD)


@lru_cache(None)
def _hired(which: str) -> dict[int, tuple[int, ...]]:
    """Nation -> its soldiers of that sort whom ordinary commanders can lead."""
    out = {n: tuple(k for k in soldiers(n) if sort(k) == which and not game_tables.kind(k).undead and not game_tables.kind(k).magical)
           for n in NATIONS if captains(n)}
    return {n: kinds for n, kinds in out.items() if kinds}


def drawn_up(men: dict[int, int], leaders: Sequence[int]) -> Army:
    """The orders of our bot. Each leader has a share of every type, so that nobody has more than they can lead."""
    out = []
    for part, kinds in unit_roles.parts(men).items():
        o = unit_roles.ORDERS[part]
        for kind, n in kinds.items():
            for i, leader in enumerate(leaders):
                share = n // len(leaders) + (i < n % len(leaders))
                line = game_tables.kind(leader).leads >= DRILLED[0] and share >= DRILLED[1]
                out.append(Squad(kind, share, o.formation if line else "box", o.x, o.y, o.order, o.target))
    return Army("", tuple(out), tuple(leaders))


def _army(dice: random.Random, which: str, foe: Garrison, tenth: int) -> Army | None:
    """Somebody's soldiers of that sort, in a number that gives a chance in that tenth. None if no number does."""
    nation, kinds = dice.choice(list(_hired(which).items()))
    kinds = dice.sample(kinds, min(len(kinds), dice.choice((1, 1, 2))))
    share = dice.uniform(0.3, 0.7) if len(kinds) > 1 else 1.0
    leaders = [dice.choice(captains(nation))] * dice.choice(LEADERS)
    most = min(MOST, len(leaders) * (game_tables.kind(leaders[0]).leads - len(kinds)))       # shares are rounded up

    def of(n: int) -> Army:
        first = round(n * share)
        return drawn_up(dict(zip(kinds, (first, n - first))), leaders)
    low, high = tenth / TENTHS, (tenth + 1) / TENTHS
    least = 2 * len(kinds) * len(leaders)                                                   # nobody leads an empty squad
    sizes = sorted({round(least * (most / least) ** (i / 24)) for i in range(25)}) if most > least else []
    fitting = [a for a in map(of, sizes) if all(s.count for s in a.squads) and low <= said(a, foe) < high]
    return dice.choice(fitting) if fitting else None


def main_soldier(foe: Garrison) -> int:
    """What kind of garrison it is: the type that most of its gold went into."""
    return max(foe.troops, key=lambda t: t[1] * game_tables.gold(t[0]))[0]


def varied(dice: random.Random, foe: Garrison) -> Garrison:
    """The same types in other numbers."""
    return replace(foe, troops=tuple((k, max(1, round(n * dice.uniform(*NUMBERS)))) for k, n in foe.troops))


def makeup(foe: Garrison) -> str:
    """What garrisons share that differ only in numbers."""
    return f"{sorted(set(foe.chiefs))} {sorted(k for k, _ in foe.troops)}"


def draw(dice: random.Random, many: int, magic: bool = False, foes: Iterable[Garrison] | None = None) -> list[tuple[Army, Garrison]]:
    """Different pairs, spread evenly over tenths of stated chance, sorts of troops and kinds of garrison. With *magic*, garrisons with casters."""
    lots = defaultdict(list)
    for g in foes or garrisons():
        if casters(g) == magic:
            lots[main_soldier(g)].append(g)
    cells = [(t, s) for t in range(TENTHS) for s in SORTS]
    out, queue, fruitless = {}, [], 0
    while len(out) < many:
        tenth, which = cells[len(out) % len(cells)]
        queue = queue or dice.sample(list(lots), len(lots))
        foe = dice.choice(lots[queue.pop()])
        foe = varied(dice, foe) if dice.random() < VARIED else foe
        army = next((a for _ in range(TRIES) if (a := _army(dice, which, foe, tenth)) and (a.key, foe.key) not in out), None)
        fruitless = 0 if army else fruitless + 1
        if fruitless > 20 * len(lots):
            raise ValueError(f"No army of {which} has a chance of {tenth * 10} to {tenth * 10 + 10}% against anybody.")
        if army:
            out[army.key, foe.key] = army, foe
    lot = list(out.values())
    dice.shuffle(lot)                                       # so that a part of them is as evenly spread as all
    return lot


# what came of it

def read(book: Path, by: Forecaster = KNOWN) -> list[Judged]:
    out, rows = [], [json.loads(line) for line in book.read_text("utf-8").splitlines()]
    same_stage(rows)
    for d in rows:
        army, foe = Army.read("", d["army"]), Garrison.read(d["foe"])
        out.append(Judged(army, foe, said(army, foe, by), d["won"]))
    return out


def lines(lot: Sequence[Judged], group) -> list[Line]:
    """Won against said for each group that *group* puts the fights into, in order."""
    c = Cases(makeup(j.foe) for j in lot)
    names, p, y = np.array([group(j) for j in lot]), np.array([j.said for j in lot]), np.array([float(j.won) for j in lot])
    out = []
    for name in sorted(set(names), key=lambda n: (SORTS.index(n) if n in SORTS else 0, n)):
        of = names == name
        margin = c.row("", "", average(y - p), among=of).unsure
        out.append(Line(str(name), int(of.sum()), float(p[of].mean()), float(y[of].mean()), margin))
    return out


@lru_cache(None)
def _met() -> frozenset[str]:
    return frozenset(g.key for g in garrisons())


def origin(j: Judged) -> str:
    return "garrison met" if j.foe.key in _met() else "other numbers"


def tenth(j: Judged) -> str:
    t = min(TENTHS - 1, int(j.said * TENTHS))
    return f"{t * 10:2} to {t * 10 + 10}%"


def _groups(lot: Sequence[Judged], group, least: int) -> dict[str, list[Judged]]:
    out = defaultdict(list)
    for j in lot:
        out[group(j)].append(j)
    return {name: q for name, q in out.items() if len(q) >= least}


def _luck(q: Sequence[Judged]) -> float:
    """The variance that dice alone give to won minus said, if what was said is right."""
    return sum(j.said * (1 - j.said) for j in q) / len(q) ** 2


def _gap(q: Sequence[Judged]) -> float:
    return sum(j.won - j.said for j in q) / len(q)


def soldier(j: Judged) -> str:
    """The type that most of our gold went into."""
    gold: Counter = Counter()
    for s in j.army.squads:
        gold[s.kind] += s.count * max(1, game_tables.gold(s.kind))
    kind = max(gold, key=gold.get)
    return f"{kind} {game_tables.kind(kind).name}"


def matchup(j: Judged) -> str:
    return f"{sort(j.army.squads[0].kind)} on {sort(main_soldier(j.foe)) or 'flyers'}"


def finer(lot: Sequence[Judged], group) -> list[Line]:
    """Types or matchups with enough fights, those furthest off first. The margin is that of the dice."""
    out = [Line(name, len(q), sum(j.said for j in q) / len(q), sum(j.won for j in q) / len(q), 2 * math.sqrt(_luck(q)), FEW)
           for name, q in _groups(lot, group, FEW).items()]
    return sorted(out, key=lambda x: -abs(x.gap))


def typical(lot: Sequence[Judged], group) -> float:
    """How far off a group usually is, less what luck alone would show. Below 0 if they are closer than luck lets one expect."""
    lots = _groups(lot, group, SOME).values()
    if not lots:
        return math.nan
    beyond = sum(_gap(q) ** 2 - _luck(q) for q in lots) / len(lots)
    return math.copysign(math.sqrt(abs(beyond)), beyond)


def skill(lot: Sequence[Judged]) -> float:
    """1 foretells every fight, 0 is no better than saying the same of all. Luck allows far less than 1."""
    won = sum(j.won for j in lot) / len(lot)
    return 1 - sum((j.said - j.won) ** 2 for j in lot) / max(1e-9, len(lot) * won * (1 - won))


@dataclass(frozen=True)
class Verdict:
    tenths: list[Line]
    types: list[Line]
    matchups: list[Line]
    by_type: float                      # the typical error beyond luck
    by_matchup: float

    @property
    def off(self) -> list[str]:
        out = [x.group.strip() for x in self.tenths + self.types + self.matchups if x.verdict == "OFF"]
        return out + [f"typical error by {name}" for name, x in (("type", self.by_type), ("matchup", self.by_matchup)) if x >= TYPICAL]

    @property
    def right(self) -> bool | None:
        """Whether the forecast passes. None while there are too few fights to say."""
        if len(self.tenths) < TENTHS or not self.types or not self.matchups or any(x.verdict == "too few" for x in self.tenths):
            return None
        return not self.off


def judge(lot: Sequence[Judged]) -> Verdict:
    """Without garrisons that have casters."""
    plain = [j for j in lot if not casters(j.foe)]
    return Verdict(lines(plain, tenth) if plain else [], finer(plain, soldier), finer(plain, matchup), typical(plain, soldier), typical(plain, matchup))
