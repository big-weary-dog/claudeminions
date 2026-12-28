"""For whom is the stated chance wrong? What a forecast said of recorded attacks against how many were won: by our main type of soldier, by the
size of our army in heads and in health, by the garrison's main type, by nation, and by the chance itself.

    fights = recorded(table.read(folder).games)             # attacks on independents, each once
    print(page(lines(fights, chances("taught", fights))))

`FORECASTERS` lists who can be judged. Whoever wants another one judged adds it there: anything that is called like those in battle_forecast.py.
"""
from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence
from functools import partial
from typing import NamedTuple

import numpy as np

from ...battles import matchups, quick_battle
from ...battles.battle_forecast import FORECASTS, KNOWN, Forecaster
from ...battles.unit_lessons import OURS, THEIRS, traits
from ...dominions import game_tables
from .stats import Cases, average

FORECASTERS: dict[str, Forecaster] = {**FORECASTS, "known": KNOWN}
ATTACKS, STARTS = 30, 5         # with fewer of either, a line says nothing
NAMED = 20                      # so many of those are named, the commonest first
HEADS = 12, 20, 35, 60
HEALTH = 200, 400, 800, 1600
SAID = 0.5, 0.7, 0.8, 0.9


class Fight(NamedTuple):
    ours: quick_battle.Force
    theirs: quick_battle.Force              # as the forecast is to know them
    won: bool
    start: str                              # map and seed: games from one start share their garrisons, and so their luck
    nation: int
    ground: quick_battle.Ground = quick_battle.GROUND


class Line(NamedTuple):
    cut: str                                # what the attacks were sorted by
    name: str
    attacks: int
    starts: int
    said: float
    won: float
    unsure: float                           # two standard errors of the gap, nan if there are too few attacks to say

    @property
    def gap(self) -> float:
        return self.won - self.said

    @property
    def beyond(self) -> float:
        """By how much the gap is greater than its margin."""
        return abs(self.gap) - self.unsure


def recorded(games: Iterable[dict], true: bool = False) -> list[Fight]:
    """Every attack on independents once, the garrison as scouts let the bot expect it or, if *true*, as it stood there."""
    from ..learn_unit_lessons import cases                                  # which itself uses this package
    return [Fight(c.ours, c.truth if true else c.guess, c.won, c.start, c.nation) for c in cases(games)]


def chances(name: str, fights: Sequence[Fight], pool=None) -> np.ndarray:
    ask = partial(_chance, name)
    return np.array(pool.map(ask, fights, 20) if pool else [ask(f) for f in fights], float)


def _chance(name: str, f: Fight) -> float:
    return FORECASTERS[name](f.ours, f.theirs, f.ground).win


def health(army: quick_battle.Force) -> float:
    """Of all our soldiers together, with the beasts they ride and whoever else sits on those, but without leaders."""
    return sum(n * game_tables.kind(k).health for g in army if not g.chief for k, n in matchups.riders({g.kind: g.count}).items())


def _nation(f: Fight) -> str:
    return game_tables.nation(f.nation).name


def _main(side: str) -> Callable[[Fight, float], str]:
    """The type that most of the gold of this side is in."""
    def name(f: Fight, _: float) -> str:
        share = {t.what: x for t, x in traits(f.ours, f.theirs).items() if t.side == side}
        if not share:
            return "nobody"
        k = max(share, key=share.__getitem__)
        return f"{game_tables.kind(k).name} #{k}"
    return name


def _band(x: float, steps: Sequence[float], form: str = "{}") -> str:
    i = sum(x >= s for s in steps)
    say = form.format
    return f"under {say(steps[0])}" if not i else f"{say(steps[-1])} and more" if i == len(steps) else f"{say(steps[i - 1])} to {say(steps[i])}"


THEIR_MAIN = _main(THEIRS)
CUTS: dict[str, Callable[[Fight, float], str]] = {
    "our main type": _main(OURS),
    "our army in heads": lambda f, _: _band(quick_battle.men(f.ours), HEADS),
    "our army in health": lambda f, _: _band(health(f.ours), HEALTH),
    "their main type": THEIR_MAIN,
    "nation": lambda f, _: _nation(f),
    "nation and their main type": lambda f, p: f"{_nation(f)} against {THEIR_MAIN(f, p)}",
    "nation and chance said": lambda f, p: f"{_nation(f)}, {_band(p, SAID, '{:.0%}')}",
}


def lines(fights: Sequence[Fight], said: np.ndarray) -> list[Line]:
    """Within each cut those first whose gap is greatest beyond its margin, and last those with too few attacks to say."""
    out = []
    for cut, sort in CUTS.items():
        lots = defaultdict(list)
        for i, (f, p) in enumerate(zip(fights, said)):
            lots[sort(f, p)].append(i)
        some = [_line(cut, name, [fights[i] for i in lot], said[lot]) for name, lot in lots.items()]
        out += sorted(some, key=lambda x: (math.isnan(x.unsure), -x.attacks if math.isnan(x.unsure) else -x.beyond, x.name))
    return out


def _line(cut: str, name: str, lot: list[Fight], p: np.ndarray) -> Line:
    won, starts = np.array([f.won for f in lot], float), len({f.start for f in lot})
    unsure = math.nan
    if len(lot) >= ATTACKS and starts >= STARTS:
        dice = 2 * math.sqrt((p * (1 - p)).sum()) / len(lot)                # where nearly all were won, the draws alone would be far too sure
        unsure = max(dice, Cases(f.start for f in lot).row(cut, name, average(won - p)).unsure)
    return Line(cut, name, len(lot), starts, float(p.mean()), float(won.mean()), unsure)


def page(found: Sequence[Line], most: int = 10) -> str:
    """At most so many lines for each cut, and whom we cannot judge."""
    out = []
    for cut in dict.fromkeys(x.cut for x in found):
        here = [x for x in found if x.cut == cut]
        sure, few = [x for x in here if not math.isnan(x.unsure)], [x for x in here if math.isnan(x.unsure)]
        wide = max([len(x.name) for x in sure[:most]] + [len(cut)])
        out += ["", f"{cut:{wide}}  attacks  starts   said    won    gap  unsure"]
        out += [f"{x.name:{wide}}  {x.attacks:7}  {x.starts:6}  {x.said:6.1%} {x.won:6.1%}  {100 * x.gap:+5.1f}  ±{100 * x.unsure:5.1f}{' !' * (x.beyond > 0)}"
                for x in sure[:most]]
        if len(sure) > most:
            out.append(f"and {len(sure) - most} more, nearer to their margin or within it")
        out.append(f"Beyond their margin (!): {sum(x.beyond > 0 for x in sure)} of {len(sure)}. By luck alone it would be about {len(sure) / 20:.1f}.")
        if few:
            out.append(f"Too few to say (under {ATTACKS} attacks or {STARTS} starts): " + ", ".join(f"{x.name} ({x.attacks})" for x in few[:NAMED])
                       + f" and {len(few) - NAMED} more" * (len(few) > NAMED))
    return "\n".join(out[1:])
