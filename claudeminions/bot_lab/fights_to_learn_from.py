"""New fights for `learn_staged_fights.py`: armies and garrisons from recorded games that never met there.

    met, _ = real_armies.pool(files, maps)              # the recorded attacks that they come from
    lot = draw(random.Random(1), met, 1400, REPORT)     # spread evenly over what `TAUGHT` says of the scout's report
    rows = fight(lot, stage)                            # as `learn_staged_fights.read` reads them

An army meets the garrison of another game, from at most two months apart, and its numbers are scaled until the chance is about the one wanted.
So close fights are as common as clear ones. Drawn evenly by the true garrison (`GARRISON`) they teach `KNOWN`; `TAUGHT` needs its own, drawn by the report.
"""
from __future__ import annotations

import random
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace

from ..battles import quick_battle
from ..battles.battle_forecast import KNOWN, TAUGHT
from ..battles.staged_battles import LEFT, Result, Stage
from ..dominions import game_tables
from .army_drills import Army, Garrison
from .real_armies import Attack, by_the_bot

GARRISON, REPORT = "garrison", "report"
SIZES = (.15, .2, .26, .33, .42, .5, .6, .72, .85, 1, 1.2, 1.45, 1.7, 2.1, 2.6, 3.2)        # an army is tried at so many times its numbers
LEAST, MOST = 5, 150            # soldiers
LOW, HIGH, NEAR = 0.1, 0.95, 0.04       # the chances wanted, and how near one must come
MONTHS = 2                      # army and garrison are at most so far apart
TRIES = 200                     # pairs looked at for one fight
JOTUNHEIM = 80                  # the nation we want to know best
SHARES = {"any": 5, "flyers": 1, "riders": 1, "Jotunheim": 1}       # so many fights in eight are of each lot


@dataclass(frozen=True)
class Meeting:
    army: str                   # as in `Army.key`, drawn up by the bot against what it had been told
    foe: str                    # as in `Garrison.key`
    told: Sequence              # (type, number, whether a leader)
    nation: int
    drawn_by: str


def third(men: Iterable[tuple[int, int]], test: Callable[[game_tables.Kind], bool]) -> bool:
    """Whether a third of them or more are like that."""
    men = list(men)
    return 3 * sum(n for k, n in men if test(game_tables.kind(k))) >= sum(n for _, n in men)


def draw(dice: random.Random, met: list[Attack], many: int, drawn_by: str, kinds: Callable[[Attack], Sequence[int]]) -> list[Meeting]:
    """*kinds* gives the types that a scout had named before an attack. Fewer than *many* come if for some no pair was near enough."""
    before, by_nation, by_month = {(a.army, a.foe) for a in met}, defaultdict(list), defaultdict(list)
    for a in met:
        by_nation[a.nation].append(a)
        by_month[a.month].append(a)
    flyers = [a for a in met if third(((s.kind, s.count) for s in Army.read("", a.army).squads), lambda k: k.flies)]
    ridden = {a.foe for a in met if third(Garrison.read(a.foe).troops, lambda k: k.rides is not None)}
    lots = [name for name, n in SHARES.items() for _ in range(n)]
    out = []
    for i in range(many):
        want, lot = LOW + (HIGH - LOW) * (i // len(lots) + dice.random()) / (many // len(lots) + 1), lots[i % len(lots)]
        some = flyers if lot == "flyers" else by_nation[JOTUNHEIM] if lot == "Jotunheim" else None
        for _ in range(TRIES if some is None or some else 0):
            a = dice.choice(some or by_nation[dice.choice(sorted(by_nation))])
            b = dice.choice([x for m in range(a.month - MONTHS, a.month + MONTHS + 1) for x in by_month[m]])
            if a.game == b.game or (a.army, b.foe) in before or lot == "riders" and b.foe not in ridden:
                continue
            army, chance = min(((s, abs(says(s, b, drawn_by) - want)) for s in scaled(Army.read("", a.army))), key=lambda x: x[1], default=(None, 1))
            if chance > NEAR:
                continue
            try:
                drawn_up = by_the_bot(replace(a, army=army.key), kinds(b))
            except ValueError:                                          # nobody can lead so many
                continue
            before.add((a.army, b.foe))
            out.append(Meeting(drawn_up.army, b.foe, b.told, a.nation, drawn_by))
            break
    dice.shuffle(out)
    return out


def scaled(army: Army) -> list[Army]:
    out = [replace(army, squads=tuple(replace(s, count=max(1, round(s.count * part))) for s in army.squads)) for part in SIZES]
    return [a for a in out if LEAST <= sum(s.count for s in a.squads) <= MOST]


def says(army: Army, against: Attack, drawn_by: str) -> float:
    ours = quick_battle.drawn(sum((Counter({s.kind: s.count}) for s in army.squads), Counter()), Counter(army.leaders))
    if drawn_by == REPORT:
        return TAUGHT(ours, [(quick_battle.chief if head else quick_battle.wild)(k, n) for k, n, head in against.told]).win
    foe = Garrison.read(against.foe)
    return KNOWN(ours, [*(quick_battle.wild(k, n) for k, n in foe.troops), *(quick_battle.chief(k, n) for k, n in Counter(foe.chiefs).items())]).win


def fight(lot: list[Meeting], stage: Stage) -> list[dict]:
    """The game fights them all. Those that did not come about are left out."""
    fights, out = [Army.read("", x.army).against(Garrison.read(x.foe)) for x in lot], []
    for month in stage.months(fights):
        out += [row(lot[i], r) for i, r in month if r]
    return out


def row(x: Meeting, r: Result) -> dict:
    men, fell = Counter(), r.battle.fallen()
    for s in Army.read("", x.army).squads:
        men[s.kind] += s.count
    lost = sum(min(n, fell[game_tables.kind(k).name, "attacker"]) * game_tables.gold(k) for k, n in men.items())
    return {"army": x.army, "foe": x.foe, "told": [list(t) for t in x.told], "nation": x.nation, "won": r.battle.winner == LEFT,
            "lost": round(lost / max(1, sum(n * game_tables.gold(k) for k, n in men.items())), 4), "drawn by": x.drawn_by}
