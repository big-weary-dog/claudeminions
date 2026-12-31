"""What our god's life is worth, and what an attack stakes of it.

    life(m, god)                      # gold: what he would still win us in the months ahead, by himself or beside our men
    mourning(m, team, land, win)      # the part of that which we lose on average if this team attacks there

He would fight about once a month. So his life is worth, for each of the months that a land's income is counted, the average over the lands on our
border of its worth times what he does for our chance to win it: his chance alone, or what he adds to the army that he helps most. One who can do
little alone may still turn a hopeless attack of a small army into an even one.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Sequence

from ...dominions import game_tables
from ...dominions.order_file import Commander
from ..questions import commander_skills, fight_outcome, fighting_god, unit_strength
from . import land_worth, win_chances
from .month import Month


def border(m: Month) -> list[int]:
    """The lands of independents next to ours."""
    v = m.view
    return sorted(n for n in {n for own in v.mine for n in v.near(own)} if win_chances.open_to_us(m, n) and (v.holders.get(n) or 0) <= fight_outcome.INDEPENDENTS)


def alone(m: Month, god: Commander, land: int, men: bool = False) -> tuple[win_chances.Target, float]:
    """How he would fare there without anybody, and his chance to win. As he stands behind *men* he does not cast on himself."""
    known, him = m.__dict__.setdefault("god alone", {}), fighting_god.stands(m.view, god, men=men)      # a month asks about the same land for many teams
    if (him, land) not in known:
        t = win_chances.against(m, win_chances.Army.by_himself(him), win_chances.Foe.of(m, land))
        known[him, land] = t, t.curve.chance(t.odds, (t.holder or 0) > fight_outcome.INDEPENDENTS, 1)
    return known[him, land]


def adds(m: Month, god: Commander, land: int) -> float:
    """What he adds to the chance to win there of the army that he helps most, as our armies stand today."""
    v, foe, most = m.view, win_chances.Foe.of(m, land), 0.0
    for army in commander_skills.armies(v, 1):
        if men := [c for c in army if c is not god]:
            without, beside = ((t := win_chances.against(m, win_chances.Army.of(v, team), foe)).curve.chance(t.odds, False, unit_strength.men(v, team))
                               for team in (men, [*men, god]))
            most = max(most, beside - without)
    return most


def life(m: Month, god: Commander) -> float:
    known, him = m.__dict__.setdefault("god's life", {}), fighting_god.stands(m.view, god)              # another one once he puts on arms
    if him not in known:
        worth_of, fights = land_worth.worth(m), [(*alone(m, god, n), adds(m, god, n)) for n in border(m)]
        month = sum(max(win, more) * worth_of(t) for t, win, more in fights) / len(fights) if fights else 0.0
        known[him] = fighting_god.PRICE + m.dials.months * month
    return known[him]


def mourning(m: Month, team: Sequence[Commander], land: int, together: float, more: Counter = Counter()) -> float:
    """The gold that we lose on average because our god falls there, if he is one of the *team*, who win with the chance *together*.
    *more* are recruits who join them."""
    god = next((c for c in team if fighting_god.fights(m.view, c)), None)
    return staked(m, god, team, alone(m, god, land, bool(more) or god not in fighting_god.in_front(m.view, list(team)))[1], together, more) if god else 0.0


def staked(m: Month, god: Commander, team: Sequence[Commander], alone_wins: float, together: float, more: Counter = Counter()) -> float:
    """The same for a fight whose chances are known: *alone_wins* is his own, without anybody. The war plan reckons those against a nation by itself."""
    lone = god in fighting_god.in_front(m.view, list(team), more)
    health = sum(n * game_tables.kind(k).health for k, n in unit_strength.soldiers(m.view, team, more).items())
    return life(m, god) * fighting_god.dies(alone_wins, None if lone else together, health)
