"""How likely do we win against whoever scouts let us expect, what does it cost, and is it the scouting or the battle that leaves us in doubt?

    c = chance(ours, scouting.possible(k), men)         # Chance(win=0.71, lost=0.24, scouting=0.03, battle=0.17)
    reckoned(ours, scouting.possible(k), men)            # the same for the bot, as odds and a curve
    another(ours, k, men)                               # what one more month's report would change, before we have it

Two things can go wrong, and they are kept apart. Who stands there is the business of questions/scouting.py, which knows no armies. Who wins once both
sides are known to a man is the business of `KNOWN` in battles/battle_forecast.py, which knows no scouts. The chance is the average of the second over
the first. Its doubt, p * (1 - p), is the sum of two parts, exactly: how far the chances against those who might be there lie apart, which another
look can take away, and what the dice of the battle would still leave if we knew them all, which it cannot.
"""
from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from typing import NamedTuple

from ...battles import learned_fight, quick_battle
from ...battles.battle_forecast import BEATEN, KNOWN, MEN, TAUGHT, Curve, Forecast
from . import scouting


STRONGER, FAR = 0.007, 4        # so many garrisons are far stronger than they look, and so much worse our odds (a logarithm): fitted on 2,382 attacks


class Chance(NamedTuple):
    win: float
    lost: float                 # the share of our gold that dies, on average
    scouting: float             # doubt about who is there: 0 if we know, 0.25 if they are either no match or far too many
    battle: float               # doubt about the dice: 0 if every such fight goes one way, 0.25 if all are toss-ups


class Another(NamedTuple):
    """What one more report would do. The chance to win stays the same on average, but we would know better whether to go."""
    now: Chance
    scouting: float             # the doubt about who is there that would be left, on average
    swing: float                # how far the chance would move, up or down, on average


def chance(ours: quick_battle.Force, lot: Sequence[scouting.Garrison], men: float, by: Forecast = KNOWN) -> Chance:
    """Against garrisons that are all equally likely."""
    odds = [by.odds(ours, g.line()) for g in lot]
    return mixed([(by.curve.chance(o, men=men), by.curve.losses(o, men=men), 1 / len(odds)) for o in odds])


def mixed(lot: Sequence[tuple[float, float, float]]) -> Chance:
    """From the chance, the share lost and the weight of each."""
    win = sum(p * w for p, _, w in lot)
    return Chance(win, sum(x * w for _, x, w in lot), sum((p - win) ** 2 * w for p, _, w in lot), sum(p * (1 - p) * w for p, _, w in lot))


@dataclass(frozen=True)
class Reckoned(Curve):
    """What an attack brings against each of several garrisons, as learned_fight.py says. *at* are the odds that stand for its chance: a careful bot
    asks about lower ones, and then every fight counts as that much harder."""
    at: float = 1.0
    fights: tuple[learned_fight.Said, ...] = ()
    units: float = 0            # how many stand there on average

    def fought(self, odds: float, nation: bool = False) -> list[tuple[float, float]]:
        """The chance against each, and the share that dies if we win."""
        harder = self.at / max(odds * (self.nations if nation else 1), 1e-9)
        return [(1 / (1 + (1 / f.win - 1) * harder ** self.steep), min(BEATEN, f.dead * harder ** self.ease)) for f in self.fights]

    def chance(self, odds: float, nation: bool = False, men: float = MEN) -> float:
        return sum(p for p, _ in self.fought(odds, nation)) / len(self.fights)

    def losses(self, odds: float, nation: bool = False, men: float = MEN) -> float:
        return sum(p * dead + (1 - p) * BEATEN for p, dead in self.fought(odds, nation)) / len(self.fights)

    def toll(self, odds: float) -> float:
        """The dead of a fight we win, where the fights we are likelier to win count for more."""
        each = self.fought(odds)
        return sum(p * dead for p, dead in each) / sum(p for p, _ in each)


def reckoned(ours: quick_battle.Force, lot: Sequence[scouting.Garrison], men: float, ground: quick_battle.Ground = quick_battle.GROUND,
             defeats: Sequence[float] = ()) -> tuple[float, Reckoned]:
    """The odds that `TAUGHT` would have to give for the same chance, so that every dial means what it did, and the curve that goes with them.
    *defeats* are the chances we gave ourselves when we lost to these before."""
    fights, like = learned_fight.LEARNED.fights(ours, [g.line() for g in lot], ground), TAUGHT.curve
    if defeats:
        fear = suspicion(defeats)
        fights = [f._replace(win=(1 - fear) * f.win + fear * _if_stronger(f.win)) for f in fights]
    win = sum(f.win for f in fights) / len(fights)
    at = like.even / (max(men, 1) / MEN) ** like.few * (win / (1 - win)) ** (1 / like.steep)
    return at, Reckoned(**asdict(like), at=at, fights=tuple(fights), units=sum(g.units for g in lot) / len(lot))


def suspicion(defeats: Sequence[float]) -> float:
    """How likely this garrison is far stronger than we reckon, when these chances were promised in turn and each of those attacks was lost."""
    fear = STRONGER
    for i, promised in enumerate(defeats):
        win = _undoubted(promised, fear) if i else promised             # from the second on, the promise already held our doubt
        if_so, if_not = fear * (1 - _if_stronger(win)), (1 - fear) * (1 - win)
        fear = if_so / (if_so + if_not)
    return fear


def _undoubted(promised: float, fear: float) -> float:
    """The chance that became *promised* when `reckoned` mixed this fear into it."""
    k = math.exp(FAR)
    a, b = (1 - fear) * (k - 1), (1 - fear) * k + fear + promised * (k - 1)
    return 2 * promised * k / (b + math.sqrt(b * b - 4 * a * promised * k))


def _if_stronger(win: float) -> float:
    return 1 / (1 + (1 / win - 1) * math.exp(FAR))


def another(ours: quick_battle.Force, k: scouting.Known, men: float, by: Forecast = KNOWN) -> Another:
    """Every report that could come next month, how likely each is, and how the chance would stand after it."""
    if len(scouting.sizes(k)) == 1:                                         # the number is exact
        now = chance(ours, scouting.possible(k), men, by)
        return Another(now, now.scouting, 0.0)
    lot = scouting.sizes(k)
    at = scouting.few(lot, 9)
    known = [chance(ours, [scouting.sized(g, n) for g in scouting.makeups(k.names)], men, by) for n in at]
    each = [_between(at, known, n) for n, _ in lot]                         # the chance hardly bends between two sizes, so nine will do
    now = mixed([(c.win, c.lost, w) for c, (_, w) in zip(each, lot)])
    left = moved = whole = 0.0
    for units in range(0, 10 * round(lot[-1][0] * (1 + k.margin / 100) / 10) + 11, 10):
        fits = [w * scouting.says(units, n, k.margin) for n, w in lot]
        part = sum(fits)
        if part <= 0:
            continue
        win = sum(c.win * w for c, w in zip(each, fits)) / part
        left += sum((c.win - win) ** 2 * w for c, w in zip(each, fits))
        moved += abs(win - now.win) * part
        whole += part
    makeup = sum(c.scouting * w for c, (_, w) in zip(each, lot))            # nobody learns more about that by looking again
    return Another(now._replace(scouting=now.scouting + makeup, battle=now.battle - makeup), left / whole + makeup, moved / whole)


def first(ours: quick_battle.Force, men: float, margin: int = scouting.NEXT_DOOR, by: Forecast = KNOWN) -> Another:
    """The same for a land where nobody has looked. The first report also names the two most common types, so each garrison that could be there is
    taken for the true one, with a low, a middling and a high report about it."""
    lot = scouting.possible(scouting.Known())
    now, after = chance(ours, lot, men, by), []
    for g in lot:
        for off in (-0.6, 0, 0.6):                                          # of the margin: so three reports stand for all, which are equally likely
            units = 10 * round(g.units * (1 + off * margin / 100) / 10)
            after.append(chance(ours, scouting.possible(scouting.told([(units, margin)], g.names)), men, by))
    return Another(now, sum(c.scouting for c in after) / len(after), sum(abs(c.win - now.win) for c in after) / len(after))


def _between(at: Sequence[float], known: Sequence[Chance], n: float) -> Chance:
    """The chance against *n*, on a straight line between the two nearest numbers that were worked out."""
    i = next((i for i in range(1, len(at)) if at[i] >= n), len(at) - 1)
    if len(at) < 2 or at[i] == at[i - 1]:
        return known[i]
    part = min(1.0, max(0.0, (n - at[i - 1]) / (at[i] - at[i - 1])))
    return Chance(*(a + part * (b - a) for a, b in zip(known[i - 1], known[i])))
