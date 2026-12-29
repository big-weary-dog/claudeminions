"""How many fights all our soldiers together would win in the months to come, and what one more soldier of some type adds to that.

A soldier has no worth of his own. Whoever dies in his first fight won nothing afterwards, a few dear ones fight on with those we have, and an army
that wins anyhow needs a second army more than more of the same. So the whole force is asked about: it goes out as one army or as several, each
fights month after month, and those who die in a fight are missing in the next. The forecast of the war plan says who wins, and the fight played
through who dies (battles/quick_battle.py).

    lines = foes(view, dials, men, chief)
    lands(men, chief, lines)                    # {type: number} -> lands that these men win
    each(men, {131, 132}, chief, lines, prices)         # -> {131: 0.009, 132: 0.02}: what one more of each adds
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping
from functools import lru_cache

from ...battles import quick_battle, unit_roles
from ...battles.battle_forecast import BEATEN, KNOWN
from ...dominions import game_tables
from . import commander_skills, fight_outcome, good_parties, situation, unit_strength, unscouted_lands

MONTHS = 4                      # so many fights in a row are looked at
MONTH_LATER = 0.85              # what a land a month later is worth against one now, as `Dials.patience`
ARMIES = 4                      # the most armies that the force is divided into
LINES = 3                       # so many garrisons are asked about, the easiest within reach
STEP = 90                       # gold of a type that is added to see what one of them is worth

Men = tuple[tuple[int, float], ...]
Line = tuple[quick_battle.Group, ...]


def force(view) -> Counter:
    """All our soldiers, by type: with a commander, without one, and in the queues."""
    out: Counter = Counter()
    for c in view.orders.commanders:
        out.update(u.kind for u in situation.led(view, c))
    for n in view.mine:
        out.update(u.kind for u in situation.idle_troops(view, n))
        out.update(k for k, _ in view.orders.provinces[n].troops)
    return Counter({k: n for k, n in out.items() if game_tables.kind(k).map_move})


def chief(view) -> int:
    """The sort of captain who leads them: the one who leads most."""
    kinds = [k for c in view.orders.commanders if not (k := game_tables.kind(c.unit.kind)).mage and k.leads >= commander_skills.CAPTAIN
             and c.name != view.gods.get(view.orders.nation)]
    return max(kinds, key=lambda k: (k.leads, k.number)).number if kinds else unit_strength.LEADER


def foes(view, dials, men: Mapping[int, float], head: int) -> tuple[Line, ...]:
    """Those whom we are likely to fight next: the easiest garrisons beside our lands that somebody has looked at, or whoever may stand anywhere."""
    near = {n for m in view.mine for n in view.near(m)} - set(view.mine)
    known = [f for n in sorted(near) if (view.holders.get(n) or 0) <= fight_outcome.INDEPENDENTS
             and (f := fight_outcome.Foe.of(view, n, dials.unknown, dials.glance, dials.mage_fear)).share and f.units]
    lines = [tuple(f.line()) for f in known]
    if not lines:
        some = unscouted_lands.foes(0, False, dials.mage_fear)
        return tuple(tuple(f.line()) for f in some[::max(1, len(some) // LINES)][:LINES])
    ours = quick_battle.drawn(dict(men), {head: 1})
    return tuple(sorted(lines, key=lambda line: -KNOWN.odds(ours, line))[:LINES])


@lru_cache(60_000)
def _fight(men: Men, head: int, line: Line) -> tuple[float, tuple[float, ...]]:
    """The chance that these win, and the share of each type that is alive after it, whoever won."""
    ours = tuple(quick_battle.drawn(dict(men), {head: 1}))
    win = KNOWN.curve.chance(KNOWN.odds(ours, line), men=quick_battle.men(ours))
    dead = quick_battle.outlook(ours, line).dead
    return win, tuple(0.0 if good_parties.single_use(k) else win * (1 - dead.get(k, 0.0)) + (1 - win) * (1 - BEATEN) for k, _ in men)


def _campaign(men: Men, head: int, lines: tuple[Line, ...]) -> float:
    """The lands that one army wins, one fight a month."""
    out, worth = 0.0, 1.0
    for _ in range(MONTHS):
        fights = [_fight(men, head, line) for line in lines]
        out += worth * sum(win for win, _ in fights) / len(fights)
        men = tuple((k, round(n * sum(alive[i] for _, alive in fights) / len(fights), 2)) for i, (k, n) in enumerate(men))
        men = tuple(x for x in men if x[1] > 0.05)
        if not men:
            break
        worth *= MONTH_LATER
    return out


@lru_cache(20_000)
def _divided(men: Men, many: int, head: int, lines: tuple[Line, ...]) -> float:
    """The lands that they win in so many equal armies."""
    return many * _campaign(tuple((k, round(n / many, 2)) for k, n in men), head, lines)


@lru_cache(20_000)
def _lands(men: Men, head: int, lines: tuple[Line, ...]) -> tuple[float, int]:
    best = (0.0, 1)
    for many in range(1, ARMIES + 1):
        won = _divided(men, many, head, lines)
        if won <= best[0]:
            break
        best = won, many
    return best


def _told(men: Mapping[int, float]) -> Men:
    return tuple((k, round(float(n), 2)) for k, n in sorted(men.items()) if n > 0)


def lands(men: Mapping[int, float], head: int, lines: tuple[Line, ...]) -> float:
    """How many lands these win in the next months, in as many armies as win most."""
    return _lands(_told(men), head, lines)[0] if men else 0.0


def armies(men: Mapping[int, float], head: int, lines: tuple[Line, ...]) -> int:
    """In how many armies they win most."""
    return _lands(_told(men), head, lines)[1] if men else 1


def each(men: Mapping[int, float], kinds: Iterable[int], head: int, lines: tuple[Line, ...], prices: Mapping[int, int]) -> dict[int, float]:
    """The lands that one more of each of these types adds to such a force. A few more soldiers make one army more at most."""
    now, many, out = lands(men, head, lines), armies(men, head, lines), {}
    for k in sorted(kinds):
        more = STEP / max(1, prices[k])
        them = _told({**men, k: men.get(k, 0) + more})
        out[k] = (max(_divided(them, n, head, lines) for n in range(many, min(ARMIES, many + 1) + 1)) - now) / more
    return out
