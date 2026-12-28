"""How a party fares against independent garrisons, by battles fought out beforehand.

A chance to win is the mean of two forecasts, the battle soldier by soldier (soldier_battle.py) and the quick one (battle_forecast.py). Each is wrong
in its own way. On 597 staged fights of parties the mean had a log loss of 0.449, against 0.455 and 0.513.
"""
from __future__ import annotations

import math
from collections import Counter
from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, NamedTuple

from ...battles import battle_forecast, quick_battle, soldier_battle, unit_roles
from ...dominions import game_tables

if TYPE_CHECKING:
    from ...battles.staged_battles import Squad

Men = dict[int, int]
Garrison = tuple[Sequence[int], Sequence[tuple[int, int]]]      # the commanders, and (kind, number) of the soldiers

LAND = 500              # gold: what a land is worth: 400 and eight months of a plain land's income, as for the plan of the armies (decisions/choose_attacks.py)
ROW = 4                 # so many fights one after the other are looked at
CHIEF = 34              # the plain commander, who leads in the battles that are tried


class Party(NamedTuple):
    """A party and what to expect of it."""
    men: Men
    leaders: int
    gold: int
    win: float              # the chance to beat one of these garrisons
    lost: float             # the share of its gold that a fight costs
    lands: float            # how many it takes in a row, out of `ROW`
    worth: float            # in gold


def apart(men: Men) -> list[Squad]:
    """Placed and ordered as the bot does it, but every type in a squad of its own."""
    from ...battles.staged_battles import Squad
    return [Squad(k, n, o.formation, o.x, o.y, o.order, o.target) for k, n in men.items() for o in [unit_roles.ORDERS[unit_roles.role(k)]]]


def squads(men: Men, leaders: int = 1) -> tuple[list[Squad], list[int], list[int]]:
    """Placed and ordered as the bot does it: every leader has a share of everybody, and those with the same part to play are one squad.

    For each type under each leader: the soldiers, who leads them, and the number of their squad.
    """
    from ...battles.staged_battles import Squad                      # only now: the stage starts games and so knows the bots, and they ask here
    out = []
    for who in range(leaders):
        share = {k: n // leaders + (who < n % leaders) for k, n in men.items()}
        for i, (part, kinds) in enumerate(unit_roles.parts(share).items()):
            o = unit_roles.ORDERS[part]
            out += [(Squad(k, n, o.formation, o.x, o.y, o.order, o.target), who, who * len(unit_roles.ORDERS) + i) for k, n in kinds.items()]
    drawn, led, joined = zip(*out)
    return list(drawn), list(led), list(joined)


def leaders(men: Men, leads: int, mixed: bool = False) -> int:
    """How many it takes to lead them: each only so many soldiers, and two squads without strain. *mixed*: types may share a squad."""
    parts = sum(map(bool, unit_roles.parts(men).values())) if mixed else len(men)
    return max(1, math.ceil(sum(men.values()) / max(1, leads)), math.ceil(parts / soldier_battle.EASY))


def row(win: float, lost: float) -> tuple[float, float]:
    """Lands taken one after the other until a fight is lost, and how many fights that is. Whoever lost a part of the army is so much weaker."""
    again = win * (1 - lost)
    fights = sum(again ** i for i in range(ROW))
    return win * fights, fights


def single_use(kind: int) -> bool:
    """Gladiators go home after one battle. In 216 recorded games 3,641 of the 4,755 who lived through a won attack were gone the month after,
    but only 4 of the 93 who lived through a lost one."""
    return "singlebattle" in game_tables.kind(kind).abilities


def rated(men: Men, prices: Mapping[int, int], leads: int, win: float, lost: float) -> Party:
    gold = sum(prices[k] * n for k, n in men.items())
    once = sum(prices[k] * n for k, n in men.items() if single_use(k)) / max(1, gold)
    lost = lost + (1 - lost) * once
    lands, fights = row(win, lost)
    return Party(men, leaders(men, leads), gold, win, lost, lands, LAND * lands - gold * min(1.0, lost * fights))


class Trials:
    """The battles fought so far, a few more whenever somebody wants to know better."""

    def __init__(self, prices: Mapping[int, int], leads: int, foes: Sequence[Garrison], rules: soldier_battle.Rules = soldier_battle.RULES):
        self.prices, self.leads, self.foes, self.rules = prices, leads, foes, rules
        self.quick: dict[tuple, float] = {}
        self.fought: dict[tuple, list[tuple[float, float]]] = {}

    def glance(self, men: Men) -> Party:
        """By the quick forecast alone."""
        ours, lost, win = quick_battle.drawn(men, {CHIEF: leaders(men, self.leads)}), 0.0, 0.0
        for chiefs, troops in self.foes:
            there = [quick_battle.wild(k, n) for k, n in troops] + [quick_battle.chief(k, n) for k, n in Counter(chiefs).items()]
            said = battle_forecast.KNOWN(ours, there)
            win, lost = win + said.win / len(self.foes), lost + said.lost / len(self.foes)
        self.quick[_key(men)] = win
        return rated(men, self.prices, self.leads, win, lost)

    def fight(self, men: Men, times: int = 1) -> Party:
        """Fight so many more battles against each garrison, and say what all of them together tell."""
        key = _key(men)
        if key not in self.quick:
            self.glance(men)
        known = self.fought.setdefault(key, [])
        for _ in range(times):
            known += [self.battle(men, i, len(known) + 1 + i) for i in range(len(self.foes))]
        return self.told(men, known)

    def battle(self, men: Men, foe: int, seed: int) -> tuple[float, float]:
        """One battle against one of the garrisons: whether it is won, and the share of our gold that dies."""
        chiefs, troops = self.foes[foe]
        n = leaders(men, self.leads, self.rules.mixed)
        ours, led, joined = squads(men, n) if self.rules.mixed else (apart(men), None, None)
        o = soldier_battle.judge(ours, n, dict(troops), chiefs, 1, seed=seed, rules=self.rules, led=led, joined=joined)
        return o.win, o.lost

    def told(self, men: Men, battles: Sequence[tuple[float, float]]) -> Party:
        """What to expect after these battles and the quick forecast, which has to be there already."""
        win, lost = (sum(x) / len(battles) for x in zip(*battles))
        return rated(men, self.prices, self.leads, (win + self.quick[_key(men)]) / 2, lost)


def _key(men: Men) -> tuple:
    return tuple(sorted(men.items()))
