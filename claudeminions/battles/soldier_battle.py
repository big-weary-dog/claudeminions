"""A battle fought out soldier by soldier, many times over, to see how often who wins.

quick_battle.py lets whole groups wear each other down on average. Here everybody has a square, a foe and nerves of their own, so it shows what
an average hides: who stands in whose way, whom a mammoth walks over, when a lone commander loses heart and takes the army along.
It takes some hundredths of a second a battle: good for judging a plan, too slow for weighing thousands of them.

The rules are those of the manual, and where the game's own log told more, what the log told (docs/dominions/battle-rules.md).

    judge([Squad(40, 30, "line", 5)], leaders=1, theirs={18: 20, 17: 25}, chiefs=[34]).win
"""
from __future__ import annotations

import random
from collections import Counter
from collections.abc import Mapping, Sequence
from typing import NamedTuple

import numpy as np

from ..dominions import game_tables, order_codes
from . import battle_lines, garrison_lines, matchups, squad_morale
from .soldier_battle_men import GAME, RULES, Dice, Rules, body
from .soldier_battle_rules import Field

LEFT, RIGHT = 24, 76                # the middle of each side's own ground
ASTRAY, BACK = 10, 10               # a squad of independents starts anywhere within so many squares of its commanders, archers further back
STAY = -19, -12                     # where a commander of ours stands who keeps out of it
LEAD = 5                            # and how far ahead one who fights in front
CAPTAIN = 34
OUR_GROUND, THEIR_GROUND = 1, 0     # what province and dominion give to morale: so it was in the logged fights
EASY = 2                            # squads that a commander leads without strain; every further one makes them all less brave
RANKS = ("line", "double line", "sparse line")   # fliers who are told to attack in these go on foot
TIGHT_REIN = "undisleader"          # whose undisciplined soldiers take orders all the same
LOOSE = ("sparse line", "skirmish")  # these cost some courage too


class Outcome(NamedTuple):
    win: float
    lost: float                     # the share of our gold that died
    rounds: float
    deserted: float                 # how often we lost because nobody was left to lead, with a quarter of the army or more still standing


Plan = list[tuple[tuple, list[tuple[int, int]]]]        # what a Squad is made of, and where its men start


def drawn_up(ours: Sequence, leaders: int | Sequence[int], theirs: Mapping[int, int], chiefs: Sequence[int], rules: Rules, led: Sequence[int],
             dice: random.Random, joined: Sequence[int] | None = None, front: int = 0) -> Plan:
    """Who stands where. The independents' squads stand somewhere else in every battle, as 150 recorded ones showed."""
    squads, stands, middle = [], [], battle_lines.WIDE // 2
    joined = rules.mixed and joined or range(len(ours))
    captains = [CAPTAIN] * leaders if isinstance(leaders, int) else leaders
    rough = {j for s, j in zip(ours, joined) if s.formation in LOOSE or body(s.kind).rough}     # one undisciplined soldier is enough

    wild = {j for s, by, j in zip(ours, led, joined) if rules.wild and body(s.kind).rough and TIGHT_REIN not in game_tables.kind(captains[by]).abilities}

    def add(kind: int, n: int, side: int, x: float, y: float, form: str, order: str, target: str, chief: bool, nerve: float = 0,
            mate: int | None = None) -> None:
        soars = body(kind).flies and not (order == "attack" and form in RANKS)
        squads.append(((body(kind), side, order, target, chief, nerve, soars, mate), n))
        stands.append({"x": x, "y": y, "chief": chief, "formation": order_codes.FORMATIONS[form], "side": -1 if side else 1})

    for i, (s, by, j) in enumerate(zip(ours, led, joined)):
        strain = max(0, len({k for k, who in zip(joined, led) if who == by}) - EASY)
        first = joined.index(j)
        nerve = -strain - (j in rough)
        if rules.hearts:
            men = Counter()
            for other, k in zip(ours, joined):
                men[other.kind] += other.count * (k == j)
            has = squad_morale.morale(+men, captains[by], len({k for k, who in zip(joined, led) if who == by}), ours[first].formation, ground=OUR_GROUND)
            nerve = has - sum(body(k).morale * n for k, n in men.items()) / men.total()
        form, order, target = s.formation, s.order, s.target
        if j in wild:
            form, order, target = "skirmish", order if order.startswith("fire") else "attack", "closest"
        add(s.kind, s.count, 0, LEFT + s.x, middle + s.y, form, order, target, False, nerve, first if first < i else None)
    for i, kind in enumerate(captains):
        if i >= len(captains) - front:
            add(kind, 1, 0, LEFT + LEAD, middle, "box", "attack", "closest", True, OUR_GROUND * rules.hearts)
        else:
            add(kind, 1, 0, LEFT + STAY[0], middle + STAY[1], "box", "stay behind troops", "closest", True, OUR_GROUND * rules.hearts)
    if rules.lined:
        for chief, own in garrison_lines.shared_out(chiefs, theirs.items(), dice):
            y = middle + dice.randint(-garrison_lines.ACROSS, garrison_lines.ACROSS)
            posts = [garrison_lines.post(kind, n, chief) for kind, n in own]
            for (kind, n), p in zip(own, posts):
                nerve = squad_morale.morale({kind: n}, chief, len(own), garrison=True, ground=THEIR_GROUND) - body(kind).morale
                add(kind, n, 1, RIGHT - p.squad, y, p.formation, p.order if p.order != "none" else "fire" if body(kind).bows else "attack", "closest", False, nerve)
            add(chief, 1, 1, RIGHT - (posts[0].chief if posts else 0), y, "box", "stay behind troops", "closest", True, THEIR_GROUND)
        theirs, chiefs = {}, ()
    for i, (kind, n) in enumerate(sorted(theirs.items())):
        bows, nerve = matchups.shoots(kind), rules.home - max(0, len(theirs) - EASY) + rules.rough * body(kind).rough
        if rules.hearts:                                            # the chiefs share the squads out in turn
            own = i % len(chiefs)
            has = squad_morale.morale({kind: n}, chiefs[own], len(range(own, len(theirs), len(chiefs))), garrison=True, ground=THEIR_GROUND)
            nerve = has - body(kind).morale
        x, y = RIGHT + BACK * bows + dice.randint(-ASTRAY, ASTRAY), middle + dice.randint(-ASTRAY, ASTRAY)
        form = "skirmish" if rules.wild and body(kind).rough else "box"
        add(kind, n, 1, x, y, form, "fire" if bows or rules.ordered and body(kind).bows else "attack", "closest", False, nerve)
    for kind in chiefs:
        add(kind, 1, 1, RIGHT, middle, "box", "stay behind troops", "closest", True, THEIR_GROUND * rules.hearts)
    ends = np.cumsum([n for _, n in squads])
    members = [np.arange(e - n, e) for e, (_, n) in zip(ends, squads)]
    sizes = np.concatenate([np.full(n, float(min(s[0].size, battle_lines.ROOM))) for s, n in squads])
    for i, (s, _) in enumerate(squads):                             # a mixed squad is drawn up as one
        if s[-1] is not None:
            members[s[-1]], members[i] = np.concatenate([members[s[-1]], members[i]]), members[i][:0]
    here = battle_lines.deploy(stands, members, sizes).astype(int)
    return [(s, [tuple(at) for at in here[e - n:e].tolist()]) for e, (s, n) in zip(ends, squads)]


def judge(ours: Sequence, leaders: int | Sequence[int], theirs: Mapping[int, int], chiefs: Sequence[int], times: int = 20, seed: int = 1,
          rules: Rules = RULES, led: Sequence[int] | None = None, joined: Sequence[int] | None = None, front: int = 0) -> Outcome:
    """Fight it *times* over. *ours* are the squads of staged_battles.py; *theirs* are independents, who stand as the game puts them.

    *leaders* are how many of ours lead, or their types; so many of them, the last ones, fight in *front*. *led* says which commander leads each of them; otherwise they are shared out. *joined* gives the number of the squad in which each stands:
    several types with the same number are, by `Rules.mixed`, one squad, with the place and orders of the first. Otherwise each is a squad of its own.
    *rules* are those the forecasts were fitted with, or `GAME` for those the logs settled later.
    """
    many = leaders if isinstance(leaders, int) else len(leaders)
    dice, led = Dice(seed), led or [i % many for i in range(len(ours))]
    gold = max(1, sum(s.count * game_tables.gold(s.kind) for s in ours))
    wins = lost = rounds = deserted = 0.0
    for _ in range(times):
        field = Field(drawn_up(ours, leaders, theirs, chiefs or [CAPTAIN], rules, led, dice.random, joined, front), dice, rules)
        won, n, alone = field.run()
        wins, lost, rounds, deserted = wins + won, lost + field.dead / gold, rounds + n, deserted + alone
    return Outcome(wins / times, lost / times, rounds / times, deserted / times)
