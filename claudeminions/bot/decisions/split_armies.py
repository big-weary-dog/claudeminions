"""Flyers held up by soldiers who walk: they may go on alone. It is weighed, never forced: only if the month brings more that way.

Whoever leads both keeps those who move as he does. The others go to a captain beside him, or wait in the land for the next one.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from typing import NamedTuple

from ...dominions import game_tables
from ...dominions.order_file import Commander
from ..questions import commander_skills, situation, travel
from . import arming, building, choose_attacks, idle_commanders, magic, merge_armies, recruiting
from .month import Month
from .swappable_parts import Part

GAIN = 1                        # gold: a split has to bring more than this


class Split(NamedTuple):
    captain: int
    leave: tuple[tuple[int, int], ...]          # (unit type, how many) that he gives away
    taker: int                                  # who leads them from now on, or 0


def slow_part(m: Month, c: Commander) -> Counter:
    """Those of his soldiers who do not move as he does, if he leads both flyers and walkers."""
    men = Counter(u.kind for u in situation.led(m.view, c))
    other = Counter({k: n for k, n in men.items() if travel.flies(k) != travel.flies(c.unit.kind)})
    return other if other and other != men else Counter()


def splits(m: Month) -> list[Split]:
    """What could be parted, the dearest first. A captain takes over soldiers only if none of his own then has to go slower."""
    out, full = [], Counter()
    here = [c for c in m.f.commanders if c.unit.province in m.view.mine and c.number not in m.moved | m.on_site | set(m.apart)]
    for c in sorted((c for c in here if merge_armies.may_merge(m, c)), key=lambda c: (-merge_armies.worth_of(m, c), c.number)):
        if not (leave := slow_part(m, c)):
            continue
        many, flying = sum(leave.values()), travel.flies(next(iter(leave)))
        takers = [x for x in here if x is not c and x.unit.province == c.unit.province and merge_armies.may_lead(m, x)
                  and all(travel.flies(u.kind) == flying for u in situation.led(m.view, x)) and (travel.flies(x.unit.kind) or not flying)
                  and situation.leads(m.view, x) - len(situation.led(m.view, x)) - full[x.number] >= many]
        taker = max(takers, key=lambda x: (travel.flies(x.unit.kind) == flying, merge_armies.worth_of(m, x), -x.number), default=None)
        if taker:
            full[taker.number] += many
        out.append(Split(c.number, tuple(sorted(leave.items())), taker.number if taker else 0))
    return out


def carry_out(m: Month, some: list[Split]) -> None:
    who = {c.number: c for c in m.f.commanders}
    for s in some:
        men = Counter(u.kind for u in situation.led(m.view, who[s.captain]))
        stay = men - Counter(dict(s.leave))
        orders = [{"do": "dismiss", "who": s.captain}, {"do": "gather", "who": s.captain, "troops": {str(k): n for k, n in stay.items()}}]
        if s.taker:
            orders.append({"do": "gather", "who": s.taker, "troops": {str(k): n for k, n in s.leave}})
        m.do(*orders, quiet=True)


def month_worth(m: Month, change: Callable[[Month], None]) -> float:
    """What the month brings in gold after this change of who leads whom: the war plan, less the price of the captains hired. Rehearsed."""
    trial = m.rehearsal()
    change(trial)
    building.BUILD(trial)
    arming.arm(trial)
    choose_attacks.WAR(trial)
    magic.MAGIC(trial)
    idle_commanders.ERRANDS(trial)
    before = len(trial.given)
    recruiting.RECRUIT(trial)
    hired = Counter({int(k): n for a in trial.given[before:] if a["do"] == "hire" for k, n in a.get("commanders", {}).items()})
    return trial.worth - sum(game_tables.gold(k, True) * n for k, n in hired.items() if (
        kind := game_tables.kind(k)).leads >= commander_skills.CAPTAIN and not kind.mage)


SPLIT = Part("split", "whether flyers leave behind the soldiers who walk")


@SPLIT.version("weighed")
def split(m: Month) -> None:
    """One army after the other is parted if the month is worth more for it."""
    options = splits(m)
    if not options:
        return
    keep, best = [], month_worth(m, lambda trial: None)
    for s in options:
        if (worth := month_worth(m, lambda trial, s=s: carry_out(trial, [*keep, s]))) > best + GAIN:
            keep, best = [*keep, s], worth
    m.splits = keep
    carry_out(m, keep)


@SPLIT.version("none")
def together(m: Month) -> None:
    """Whoever leads flyers and walkers goes on leading both."""
