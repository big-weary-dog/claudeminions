"""What would a company of mercenaries bring us while its contract lasts, and which can be had?

    hope(129, 40).lands         # the lands that 40 of this type win under their own leader until the contract ends

A company takes the independent lands around us by itself. Its chance to win is that of `questions/good_parties.py`, against garrisons that recorded
games met. Riders count once: their horses and crews fight with them.

What the game does with bids was tried out with 60 of them. The highest offer wins, if it is at least the price asked (now and then a coin
or two less will do). Equal offers are drawn lots for, and losers have their gold back next month. A contract lasts three months. In its last
one anybody may bid, and the employer pays half, stays the employer wherever the company stands, and loses only to more than twice his offer.
Nations who pay a surcharge or less than others are compared by how far they go beyond their own price. While nobody hires a company its price
falls by a tenth each month.
"""
from __future__ import annotations

from functools import lru_cache
from typing import NamedTuple

from . import good_parties, unscouted_lands

LIKELY_FIGHTS = 1.0, 1.0, 0.4   # how likely a company comes to its first, second and third attack, if it won those before: recorded, 2.4 a contract
TIMES = 2                       # battles with each garrison


class Hope(NamedTuple):
    win: float                  # the chance to beat one garrison
    lands: float                # taken by the end of the contract


@lru_cache(None)
def hope(troop: int, men: int) -> Hope:
    p = good_parties.Trials({troop: 0}, men, unscouted_lands.garrisons()).fight({troop: men}, TIMES)
    again = p.win * (1 - p.lost)
    return Hope(p.win, p.win * sum(often * again ** i for i, often in enumerate(LIKELY_FIGHTS)))


def ours(view) -> list:
    """The companies that work for us."""
    return [c for c in view.companies if c.employer == view.orders.nation]


def ending(view) -> list:
    """Those of ours whom we could keep for another three months."""
    return [c for c in ours(view) if c.months <= 1 and _known(view, c)]


def offered(view) -> list:
    """Those we could hire now: nobody pays them, or the contract with somebody else runs out."""
    return [c for c in view.companies if c.employer != view.orders.nation and (c.employer < 0 or c.months <= 1) and _known(view, c)]


def _known(view, c) -> bool:
    return c.troop > 0 and c.men > 0 and c.price > 0 and c.number not in view.orders.bids


def arrival(view) -> int | None:
    """Where a company should appear: in our land with the most free neighbours, at home if that is as good. None if there is nothing to take."""
    near = {n: sum(x not in view.mine and (view.holders.get(x) or 0) <= 4 for x in view.near(n))
            for n in view.mine if view.reports[n].fort_holder == view.orders.nation}
    return max((n for n in near if near[n]), key=lambda n: (near[n], n == view.home, -n), default=None)
