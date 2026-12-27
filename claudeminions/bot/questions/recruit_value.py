"""Which of several lots of soldiers serves us best, when the dead have to be bought again?

    wisest([{9: 50}, {8: 15}], stand={7: 20}, prices={9: 9, 8: 14})       # the lot that is worth most, the first unless another is clearly better

Each lot is sent out together with those who stand there, against the garrisons that recorded games met (`unscouted_lands.garrisons`). It is worth
the lands taken in the fights to come, less the gold and iron of the dead (`good_parties.row`, `good_parties.LAND`). Gold that a lot leaves over is
still ours, and so are the soldiers who live: neither counts against it.

Every lot meets the same garrisons with the same dice, a few at first and the rest only if it may still be chosen. On 1,480 recorded
questions this chose as all the battles would have in 98 of 100. A question takes .6 seconds, a big one 2.

The dead and the chance to win are the mean of two forecasts, the quick one (battle_forecast.py) and the battle soldier by soldier (soldier_battle.py).
Checked against 2,259 recorded attacks on independents by 18 nations: 122 gold died a fight, 124 and 108 were foretold. The share of the army
that died goes with the quick forecast by 0.64, with the battle by 0.60 and with their mean by 0.71; from nation to nation by 0.42, 0.68 and
0.85. On average the mean is off by 64 gold in a single fight and by 18 for a nation. Crowds of cheap men still die more than it says.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from functools import lru_cache

from ...dominions import game_tables
from .. import recruiting_plan
from ..best_party import Men
from . import good_parties, unscouted_lands

IRON = 1.0              # gold: what a resource of a dead soldier counts. On 48 first turns 0, 1 and 3 chose the same lot in 45
THIN = 200              # gold: where less than this stands, a lot is judged as so many months (`recruiting_plan.MONTHS`) of itself
CLOSER = 3              # lots besides the first that are fought out after a quick look at all of them
HEATS = 10, 2, 8, 5     # after battles with these garrisons, a hard one and three middling ones, the hopeless lots are dropped,
BEHIND = 150            # gold: those which are so far from being taken
CROWD = 400             # soldiers in all the lots together: with more of them there are fewer battles, but never less than these; with
                        # twice as many at the start fewer lots are looked at closely


def wisest(lots: Sequence[Men], stand: Mapping[int, int], prices: Mapping[int, int], leads: int = 50) -> Men:
    """The first of *lots* is what we would buy otherwise: another has to be `good_parties.CLEARLY` better, because the forecasts err."""
    ways = tuple(dict.fromkeys(_key(lot) for lot in lots if lot))
    if len(ways) < 2:
        return dict(ways[0]) if ways else {}
    return dict(_judged(ways, _key({k: n for k, n in stand.items() if game_tables.kind(k).map_move}), _key(prices), leads))


@lru_cache(256)
def _judged(lots: tuple, stand: tuple, prices: tuple, leads: int) -> tuple:
    cost = {k: game_tables.gold(k) for k, _ in stand} | dict(prices)
    thin = sum(cost[k] * n for k, n in stand) < THIN
    t = good_parties.Trials(cost, leads, unscouted_lands.garrisons())

    def army(lot: tuple) -> Men:
        return dict(Counter(dict(stand)) + Counter({k: n * (recruiting_plan.MONTHS if thin else 1) for k, n in lot}))

    quick = {lot: t.glance(army(lot)) for lot in lots}
    closer = max(1, min(CLOSER, 2 * CROWD // sum(quick[lots[0]].men.values()) - 1))
    ahead = sorted(lots[1:], key=lambda lot: -worth(quick[lot]))[:closer]
    battles: dict[tuple, list] = {lot: [] for lot in (lots[0], *ahead)}
    foes = list(dict.fromkeys((*HEATS, *range(len(t.foes)))))

    def lead(until: int) -> dict[tuple, float]:
        """By how much each lot is worth more than the first, once all have met so many garrisons."""
        said = {}
        for lot, known in battles.items():
            men = army(lot)
            known += [t.battle(men, i, i + 1) for i in foes[len(known):until]]
            real = t.told(men, known)
            said[lot] = worth(real._replace(lost=(real.lost + quick[lot].lost) / 2))
        return {lot: x - said[lots[0]] for lot, x in said.items() if lot != lots[0]}

    now = lead(len(HEATS))
    for lot, x in now.items():
        if x < max(good_parties.CLEARLY, max(now.values())) - BEHIND:
            del battles[lot]
    if len(battles) < 2:
        return lots[0]
    crowd = sum(p.men[k] for lot in battles for p in [quick[lot]] for k in p.men)
    now = lead(max(len(HEATS), min(len(foes), len(foes) * CROWD // crowd)))
    top = max(now, key=now.__getitem__)
    return top if now[top] > good_parties.CLEARLY else lots[0]


def worth(p: good_parties.Party) -> float:
    """In gold: the lands that such an army takes, less its dead."""
    lands, fights = good_parties.row(p.win, p.lost)
    whole = p.gold + IRON * sum(game_tables.kind(k).arms * n for k, n in p.men.items())
    return good_parties.LAND * lands - whole * min(1.0, p.lost * fights)


def _key(men: Mapping[int, int]) -> tuple:
    return tuple(sorted(men.items()))
