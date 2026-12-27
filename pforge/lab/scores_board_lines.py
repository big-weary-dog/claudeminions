"""The top lines of the scoreboard: ten topics, each with the few numbers that say how well the bot plays at it, which way is better, the
target where there is one, and the modules that answer for it (docs/MODULES.md).
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from . import scores_board_obs as obs
from .scores_games import LEAST, STRONG


@dataclass(frozen=True)
class Number:
    key: str
    name: str
    count: Callable[[dict, Path | None], list]      # a game and the folder of maps give observations
    up: bool | None = True                          # whether more is better
    form: str = "{:.1f}"
    target: float | None = None
    aim: str = ""                                   # the target in words; ours if it ends with "?"


@dataclass(frozen=True)
class Topic:
    key: str
    name: str
    modules: str
    numbers: tuple[Number, ...]


def _n(key, name, count, **more) -> Number:
    return Number(key, name, count, **more)


# lands at 6 months on the lines that scripts/growth.py draws toward 12 and 20 in a year; the 90% of attacks is the user's aim
TOPICS = (
    Topic("lands", "Lands", "brain/war.py, brain/prizes.py, brain/recruiting.py", (
        _n("top12", "lands after 12 months, top half of nations", lambda g, m: obs.lands(g, 12, True), target=LEAST,
           aim=f"{LEAST} least, {STRONG} strong"),
        _n("top6", "lands after 6 months, top half", lambda g, m: obs.lands(g, 6, True), target=6, aim="6 least, 9 strong ?"),
        _n("all12", "lands after 12 months, all nations", lambda g, m: obs.lands(g, 12), target=LEAST, aim=f"{LEAST} least"),
        _n("all6", "lands after 6 months, all nations", lambda g, m: obs.lands(g, 6), target=6, aim="6 least ?"),
    )),
    Topic("strong", "Strong openings", "brain/war.py, brain/ahead.py, brain/dealing.py", (
        _n("s_all", f"nations with {STRONG}+ lands after 12 months", lambda g, m: obs.lands_of(g, 12, STRONG), form="{:.0%}"),
        _n("s_top", f"the same, top half", lambda g, m: obs.lands_of(g, 12, STRONG, True), form="{:.0%}"),
    )),
    Topic("pace", "Pace of expansion", "brain/war.py, brain/marches.py, brain/leading.py", (
        _n("pace", "lands won a month, months 2 to 6", lambda g, m: obs.pace(g), form="{:.2f}", target=1.0, aim="1.0 ?"),
        _n("first", "month of the first attack", lambda g, m: obs.nth_attack(g, 1), up=False),
        _n("second", "month of the second attack", lambda g, m: obs.nth_attack(g, 2), up=False),
    )),
    Topic("wins", "Attacks won", "brain/forecast.py, ask/fights.py, brain/formations.py", (
        _n("won", "attacks on independents won", lambda g, m: obs.attacks(g), form="{:.0%}", target=0.9, aim="90%"),
        _n("won6", "the same, first six months", lambda g, m: obs.attacks(g, 6), form="{:.0%}", target=0.9, aim="90%"),
    )),
    Topic("price", "Price of the lands", "brain/formations.py, brain/buying.py, brain/war.py", (
        _n("gold_land", "gold of soldiers lost for each land won", lambda g, m: obs.price(g), up=False, form="{:.0f}"),
        _n("commanders", "commanders lost, each nation in the year", lambda g, m: obs.lost_commanders(g), up=False, form="{:.2f}"),
    )),
    Topic("idle", "Idle armies", "brain/war.py, brain/marches.py, brain/leading.py", (
        _n("idle", "army-months with no attack, siege or guard", lambda g, m: obs.army_months(g), up=False, form="{:.0%}"),
    )),
    Topic("forts", "Forts", "brain/building.py, brain/purse.py", (
        _n("forts", "forts finished, each nation, as month 12 begins", lambda g, m: obs.at_end(g, "forts done"), form="{:.2f}"),
    )),
    Topic("mages", "Mages and research", "brain/mages.py, brain/study.py", (
        _n("mages", "mages, each nation, as month 12 begins", lambda g, m: obs.at_end(g, "scholars")),
        _n("research", "research levels, each nation, as month 12 begins", lambda g, m: obs.at_end(g, "research")),
    )),
    Topic("unused", "Left unused", "brain/purse.py, brain/shopping.py, brain/buying.py", (
        _n("gold", "share of the month's gold unspent", lambda g, m: obs.monthly(g, "left", "gold"), up=False, form="{:.0%}", target=0.1,
           aim="10% ?"),
        _n("arms", "capital's resources unused", lambda g, m: obs.monthly(g, "arms free", "home arms"), up=False, form="{:.0%}"),
        _n("points", "capital's recruitment points unused", lambda g, m: obs.monthly(g, "points free", "home points"), up=False, form="{:.0%}"),
    )),
    Topic("circle", "The capital's circle", "brain/war.py, brain/prizes.py", (
        _n("circle12", "lands next to the capital that are ours, after 12 months", lambda g, m: obs.circle(g, 12, m), form="{:.0%}"),
        _n("circle6", "the same after 6 months", lambda g, m: obs.circle(g, 6, m), form="{:.0%}"),
    )),
)
