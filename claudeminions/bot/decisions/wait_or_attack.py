"""Whether an army that could win now may wait for others instead.

The war plan counts next month's recruits only for an army that fetches them, so waiting looks better there than it turns out: in 288 recorded
nation games, whoever waited with a chance of `sure` or more for an attack alone won next month's fight in 99 of 100 cases, not 93, but the
nation was 0.7 lands behind two months later and 0.9 after three. No kind of waiting was ahead.
"""
from __future__ import annotations

from . import choose_attacks
from .month import Month

MORE = 1.0                      # waiting has to bring so much more than going, in shares of what the fight now and those after it are worth


def ready(m: Month, i: int, options: list[choose_attacks.Play], joined: bool = False) -> bool:
    """Whether party *i* has a fight now that it is likely to win alone, or *joined* by others who can be there this month as well."""
    return any(not p.months and (p.party == {i} or joined and i in p.party) and p.win >= m.dials.sure for p in options)


@choose_attacks.WAITING.version("go")
def go(m: Month, options: list[choose_attacks.Play], joined: bool = False) -> list[choose_attacks.Play]:
    """Whoever is ready goes, one after another, and the plan is made again without their waiting. The recruits then belong to whoever is still at
    home. An army goes on waiting if it would find no fight, since others take that land, or if waiting is worth clearly more."""
    plan, stay = choose_attacks.best(options), set()
    while late := sorted({i for p in plan if p.months for i in p.party} - stay):
        i = late[0]
        if ready(m, i, options, joined):
            others = [p for p in options if not p.months or i not in p.party]
            instead = choose_attacks.best(others)
            mine = next((p for p in instead if i in p.party), None)
            if mine and choose_attacks.altogether(tuple(plan)) - choose_attacks.altogether(tuple(instead)) <= MORE * mine.total:
                options, plan = others, instead
                continue
        stay.add(i)
    return plan


@choose_attacks.WAITING.version("joined")
def joined(m: Month, options: list[choose_attacks.Play]) -> list[choose_attacks.Play]:
    """Like "go", but armies that are likely to win now only together count as ready too."""
    return go(m, options, joined=True)
