"""Whether another captain is worth their price, though nobody waits for a leader.

With one more captain the soldiers who stand here next month may go for two lands instead of one, or bring the recruits after the army. How
much that is worth is asked of the war plan itself: the best plan for these soldiers with that captain, less the best one without. In
the second case the captain's gold buys soldiers. Against it stand the price, the upkeep and what the captain displaces in the fort.
"""
from __future__ import annotations

from collections import Counter
from copy import copy

from ...dominions import fort_types, game_tables, order_codes
from ...dominions.order_file import Commander, Unit
from ..questions import commander_skills, land_production, leaderless_soldiers, situation, unit_strength
from . import budget, building, choose_attacks, choose_soldiers, hire_commanders, hire_mages, land_worth, share_out_soldiers
from .month import Month

UPKEEP = 1 / 15                 # of the price, each month


def _new(m: Month, n: int, kind: int, number: int) -> Unit:
    return Unit(-number, kind, game_tables.kind(kind).health, n, -1, m.f.nation, 0)


def _captain(m: Month, n: int, kind: int, number: int) -> Commander:
    return Commander(-number, "", _new(m, n, kind, number), order_codes.DEFEND, 0, 0)


def here(m: Month, n: int) -> list[Commander]:
    """The captains who will stand in this land next month, with those who are being raised."""
    mason, god = building.mason(m), m.view.gods.get(m.f.nation)
    stay = [c for c in commander_skills.staying(m.view, n, m.on_site) if c.number != mason and c.name != god and not game_tables.kind(c.unit.kind).mage]
    return stay + [_captain(m, n, k.number, i) for i, k in enumerate(hire_commanders.queued(m, n), 101)]


def recruits(m: Month, n: int, price: int) -> Counter:
    """The soldiers this land raises this month if *price* goes to somebody else first."""
    return Counter(choose_soldiers.BUYER(m, n, max(0, min(budget.allowance(m), m.f.gold - price)), m.elite))


def best_plan(m: Month, n: int, heads: list[Commander], men: list[Unit], levy: Counter) -> float:
    """The gold that the best plan brings next month for these captains and soldiers alone. Nobody goes where others go already."""
    if not heads or not men:
        return 0.0
    heads = sorted(heads, key=lambda c: (-leaderless_soldiers.room(c), c.number))
    men = sorted(men, key=lambda u: -unit_strength.worth(u.kind))[:sum(map(leaderless_soldiers.room, heads))]
    prize, recall, top = land_worth.PRIZE(m), {}, 0.0
    worth_of = lambda t: 0 if t.land in m.claimed else prize(t)                                             # noqa: E731
    for lots in share_out_soldiers.deals({}, heads, men):
        now = share_out_soldiers.supposed(m, lots, recall)
        now.f.commanders, now.f.turn, now.moved = heads, m.f.turn + 1, set()
        parties = choose_attacks.gathered(now, [[c for c in heads if lots.get(c.number)]], levy)
        top = max(top, choose_attacks.altogether(tuple(choose_attacks.WAITING(now, choose_attacks.PLAN(now, parties, worth_of)))))
    return top


def gain(m: Month, n: int, pick: tuple[int, int]) -> float:
    """What this captain, (type, price), adds to the plans of next month."""
    heads, levy = here(m, n), choose_attacks.next_levy(m) or recruits(m, n, 0)        # in the first month there is no income to go by yet
    numbers = {c.number for c in heads}
    stay = [u for c in m.f.commanders if c.number in numbers for u in m.f.army(c)] + situation.idle_troops(m.view, n)
    queue = Counter(k for k, _ in m.f.provinces[n].troops)

    def plan(team: list[Commander], price: int) -> float:
        new = queue + recruits(m, n, price)
        return best_plan(m, n, team, stay + [_new(m, n, k, i) for i, k in enumerate(sorted(new.elements()), 1001)], levy)

    return m.dials.patience * (plan([*heads, _captain(m, n, pick[0], 100)], pick[1]) - plan(heads, 0))


def cost(m: Month, n: int, pick: tuple[int, int]) -> float:
    """Their price and their upkeep for as long as a land is counted, and the time that the next mage is late for them. A mage is
    taken to be worth the price over the same months."""
    mage, months = hire_mages.mage(m.view, n, m.f.gold - pick[1]), m.dials.months
    late = game_tables.kind(pick[0]).place / fort_types.kind(m.view.reports[n].fort).places
    return pick[1] * (1 + UPKEEP * months) + (mage[1] / months * late if mage else 0)


@hire_commanders.OFFICERS.version("valued")
def valued(m: Month, n: int, waiting: int) -> bool:
    """For a crowd without a leader, and whenever the plans that a captain opens bring more than the captain costs. No number is wanted."""
    if waiting >= m.dials.captain_for and hire_commanders.room(m, n) < waiting:
        return True
    pick = commander_skills.leader(m.view, n)
    if not pick or pick[1] > m.f.gold or (more := gain(m, n, pick) - cost(m, n, pick)) <= 0:
        return False
    m.promised["officers"] = m.promised.get("officers", 0) + more
    return True
