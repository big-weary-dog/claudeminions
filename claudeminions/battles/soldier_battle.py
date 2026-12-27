"""A battle fought out soldier by soldier, many times over, to see how often who wins.

quick_battle.py lets whole groups wear each other down on average. Here everybody has a square, a foe and nerves of their own, so it shows what
an average hides: who stands in whose way, whom a mammoth walks over, when a lone commander loses heart and takes the army along.
It takes some hundredths of a second a battle: good for judging a plan, too slow for weighing thousands of them.

The rules are those of the manual, and where the game's own log told more, what the log told (docs/dominions/battle-rules.md).

    judge([Squad(40, 30, "line", 5)], leaders=1, theirs={18: 20, 17: 25}, chiefs=[34]).win
"""
from __future__ import annotations

import random
from collections.abc import Mapping, Sequence
from typing import NamedTuple

import numpy as np

from ..dominions import game_tables, order_codes
from . import battle_lines, matchups
from .soldier_battle_men import RULES, Dice, Rules, body
from .soldier_battle_rules import Field

LEFT, RIGHT = 24, 76                # the middle of each side's own ground
ASTRAY, BACK = 10, 10               # a squad of independents starts anywhere within so many squares of its commanders, archers further back
STAY = -19, -12                     # where a commander of ours stands who keeps out of it
CAPTAIN = 34
EASY = 2                            # squads that a commander leads without strain; every further one makes them all less brave
RANKS = ("line", "double line", "sparse line")   # fliers who are told to attack in these go on foot
LOOSE = ("sparse line", "skirmish")  # these cost some courage too


class Outcome(NamedTuple):
    win: float
    lost: float                     # the share of our gold that died
    rounds: float
    deserted: float                 # how often we lost because nobody was left to lead, with a quarter of the army or more still standing


Plan = list[tuple[tuple, list[tuple[int, int]]]]        # what a Squad is made of, and where its men start


def drawn_up(ours: Sequence, leaders: int, theirs: Mapping[int, int], chiefs: Sequence[int], rules: Rules, led: Sequence[int],
             dice: random.Random) -> Plan:
    """Who stands where. The independents' squads stand somewhere else in every battle, as 150 recorded ones showed."""
    squads, stands, middle = [], [], battle_lines.WIDE // 2

    def add(kind: int, n: int, side: int, x: float, y: float, form: str, order: str, target: str, chief: bool, nerve: float = 0) -> None:
        soars = body(kind).flies and not (order == "attack" and form in RANKS)
        squads.append(((body(kind), side, order, target, chief, nerve, soars), n))
        stands.append({"x": x, "y": y, "chief": chief, "formation": order_codes.FORMATIONS[form], "side": -1 if side else 1})

    for s, by in zip(ours, led):
        loose = s.formation in LOOSE or body(s.kind).rough
        add(s.kind, s.count, 0, LEFT + s.x, middle + s.y, s.formation, s.order, s.target, False, -max(0, led.count(by) - EASY) - loose)
    for _ in range(leaders):
        add(CAPTAIN, 1, 0, LEFT + STAY[0], middle + STAY[1], "box", "stay behind troops", "closest", True)
    for kind, n in sorted(theirs.items()):
        bows, nerve = matchups.shoots(kind), rules.home - max(0, len(theirs) - EASY) + rules.rough * body(kind).rough
        x, y = RIGHT + BACK * bows + dice.randint(-ASTRAY, ASTRAY), middle + dice.randint(-ASTRAY, ASTRAY)
        add(kind, n, 1, x, y, "box", "fire" if bows else "attack", "closest", False, nerve)
    for kind in chiefs:
        add(kind, 1, 1, RIGHT, middle, "box", "stay behind troops", "closest", True)
    ends = np.cumsum([n for _, n in squads])
    members = [np.arange(e - n, e) for e, (_, n) in zip(ends, squads)]
    sizes = np.concatenate([np.full(n, float(min(s[0].size, battle_lines.ROOM))) for s, n in squads])
    here = battle_lines.deploy(stands, members, sizes).astype(int)
    return [(s, [tuple(at) for at in here[men].tolist()]) for (s, _), men in zip(squads, members)]


def judge(ours: Sequence, leaders: int, theirs: Mapping[int, int], chiefs: Sequence[int], times: int = 20, seed: int = 1,
          rules: Rules = RULES, led: Sequence[int] | None = None) -> Outcome:
    """Fight it *times* over. *ours* are the squads of staged_battles.py; *theirs* are independents, who stand as the game puts them.

    *led* says which commander leads each squad; otherwise they are shared out.
    """
    dice, led = Dice(seed), led or [i % leaders for i in range(len(ours))]
    gold = max(1, sum(s.count * game_tables.gold(s.kind) for s in ours))
    wins = lost = rounds = deserted = 0.0
    for _ in range(times):
        field = Field(drawn_up(ours, leaders, theirs, chiefs or [CAPTAIN], rules, led, dice.random), dice, rules)
        won, n, alone = field.run()
        wins, lost, rounds, deserted = wins + won, lost + field.dead / gold, rounds + n, deserted + alone
    return Outcome(wins / times, lost / times, rounds / times, deserted / times)
