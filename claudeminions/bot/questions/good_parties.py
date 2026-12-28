"""What is a good party to take the independent lands around us, for this nation with these means?

    best({131: 10, 419: 120}, gold=400, have=Means(195, 525, 1)).men        # so many of each, over two months

Whole parties are made and fought out against the garrisons that recorded games met (`unscouted_lands.garrisons`), and the one worth most is
taken. No kind of soldier has a rule of its own: whether militia, archers or mammoths belong together is what the battles say.

A chance to win is the mean of two forecasts, the battle soldier by soldier (soldier_battle.py) and the quick one (battle_forecast.py). Each is wrong
in its own way, and a search finds what a single one is wrong about. On 597 staged fights of parties the mean had a log loss of 0.449,
against 0.455 and 0.513. A battle takes some 20 milliseconds and a question some 900 of them, so ask once and keep the answer.
"""
from __future__ import annotations

import math
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from typing import TYPE_CHECKING, NamedTuple

from ...battles import battle_forecast, quick_battle, soldier_battle, unit_roles
from ...dominions import game_tables
from . import unscouted_lands
from .land_production import Means

if TYPE_CHECKING:
    from ...battles.staged_battles import Squad

Men = dict[int, int]
Garrison = tuple[Sequence[int], Sequence[tuple[int, int]]]      # the commanders, and (kind, number) of the soldiers

LAND = 500              # gold: what a land is worth: 400 and eight months of a plain land's income, as for the plan of the armies (decisions/choose_attacks.py)
ROW = 4                 # so many fights one after the other are looked at
CAPTAINS = 2            # no more than so many lead a party
CHIEF = 34              # the plain commander, who leads in the battles that are tried
SPLITS = 1 / 3, 2 / 3   # how much of the first kind a mixed party has, against what the means would allow
PAIRED, MIXED = 5, 10   # how many kinds are tried together, and how many parties each round of mixing fights out
CLEARLY = 100           # gold: by so much another party has to be worth more than what somebody else would buy: the forecasts err by more
FINAL, AGAIN = 5, 4     # how many parties are looked at more closely, and how many further battles with each garrison they get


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
    """Gladiators go home after one battle, won or lost. In recorded games 34 were hired, 34 were there the month after, and none after that."""
    return "singlebattle" in game_tables.kind(kind).abilities


def used(men: Men, prices: Mapping[int, int], gold: float, have: Means) -> dict[str, float]:
    """The share of each limit that a purchase uses up."""
    kinds = [(game_tables.kind(k), n) for k, n in men.items()]
    return {"gold": sum(prices[k.number] * n for k, n in kinds) / max(1, gold),
            "resources": sum(k.arms * n for k, n in kinds) / max(1, have.arms),
            "points": sum(k.points * n for k, n in kinds) / max(1, have.points),
            "holy": sum(k.holy * n for k, n in kinds) / max(1, have.holy)}


def filled(men: Men, kind: int, prices: Mapping[int, int], gold: float, have: Means) -> Men:
    """As many more of this kind as the limits allow."""
    k, men = game_tables.kind(kind), dict(men)
    kinds = [(game_tables.kind(x), n) for x, n in men.items()]
    room = [(gold - sum(prices[x.number] * n for x, n in kinds), prices[kind]), (have.arms - sum(x.arms * n for x, n in kinds), k.arms),
            (have.points - sum(x.points * n for x, n in kinds), k.points), (have.holy - sum(x.holy * n for x, n in kinds), k.holy)]
    more = min([int(left // each) for left, each in room if each] or [0])
    if limit := k.value(game_tables.LIMIT):
        more = min(more, limit - men.get(kind, 0)) if limit > 0 else more
    if more > 0:
        men[kind] = men.get(kind, 0) + more
    return men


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


def filler(prices: Mapping[int, int], gold: float, have: Means, most: int) -> Callable[..., Men]:
    """A function that adds as many of a kind as gold, resources, points and leaders allow, or only a share of that."""
    def fill(kind: int, share: float = 1.0, to: Men | None = None) -> Men:
        to = to or {}
        n = filled(to, kind, dict(prices), gold, have).get(kind, 0) - to.get(kind, 0)
        n = int(min(n, most - sum(to.values())) * share)
        return to | {kind: to.get(kind, 0) + n} if n > 0 else dict(to)
    return fill


def willing(prices: Mapping[int, int]) -> list[int]:
    """Who can be sent anywhere without harm to the others."""
    return [k for k in prices if game_tables.kind(k).map_move and "poisoncloud" not in game_tables.kind(k).abilities]


def best(prices: Mapping[int, int], gold: float, have: Means, leads: int = 50, foes: Sequence[Garrison] | None = None,
         months: int = 2, also: Sequence[Men] = ()) -> Party | None:
    """The party worth most among those that these means, month after month for so many *months*, pay for. None if they pay for nobody.

    *prices* is {type: gold}, *gold* and *have* are those of one month, *leads* is how many men one captain leads, and *also* are
    a month's purchases that somebody else would make: one of them is taken unless another party is `CLEARLY` better.
    The party is every month's purchase together.

    First every kind alone, as many as can be had. Then the best few of them two by two and in smaller numbers, and the best
    so far with a part of it given up for others. The best of all are fought out some more, because the luckiest of many looks better than it is.
    """
    t = Trials(prices, leads, foes or unscouted_lands.garrisons())
    fill = filler(prices, gold, have, leads * CAPTAINS // months)
    can = willing(prices)

    def whole(lots: list[Men]) -> list[Men]:
        """What they come to over the months, those left out that were tried already."""
        new = {_key(men): men for lot in lots if (men := {k: n * months for k, n in lot.items() if n})}
        return [men for key, men in new.items() if key not in t.fought]

    def tried(lots: list[Men], most: int) -> list[Party]:
        return [t.fight(p.men) for p in sorted(map(t.glance, whole(lots)), key=lambda p: -p.worth)[:most]]

    def top() -> Party:
        return max(seen, key=lambda p: p.worth)

    seen = tried([fill(k) for k in can] + list(also), len(can) + len(also))
    if not seen:
        return None
    ahead = list(dict.fromkeys(k for p in sorted(seen, key=lambda p: -p.worth) for k in p.men))[:PAIRED]
    seen += tried([fill(b, to=fill(a, share)) if a != b else fill(a, share) for a in ahead for b in ahead for share in SPLITS], MIXED)
    lot = {k: n // months for k, n in top().men.items()}
    seen += tried([fill(b, to=lot | {a: int(lot[a] * share)}) for a in lot for b in can if a != b for share in (0, *SPLITS)], MIXED)
    theirs = {_key({k: n * months for k, n in lot.items() if n}) for lot in also}
    last = sorted(seen, key=lambda p: -p.worth)
    last = last[:FINAL] + [p for p in last[FINAL:] if _key(p.men) in theirs]
    return max((t.fight(p.men, AGAIN) for p in last), key=lambda p: p.worth + CLEARLY * (_key(p.men) in theirs))
