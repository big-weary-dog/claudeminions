"""How many men a land feeds, and how many eat there. The files do not hold it, the game works it out on screen; so do we, by the manual.
Against the game's own news in four long games it named 376 of 383 lands short of food: see "Hunger" in docs/bot/findings.md."""
from __future__ import annotations

from collections import Counter, deque
from functools import lru_cache

from ...dominions import fort_types, game_tables, order_codes
from . import buildings

NEVER_EATS = 10                 # the mark of a type that needs no food: the undead, elementals, machines, vine men
PLENTY, EACH, BEYOND = 15_000, 30, 60       # so many people feed a man for each 30 of them, and whoever is more one for each 60
FAR = 4                         # lands that a fort's stores reach
GROWS = 10                      # food for each level of nature magic


@lru_cache(None)
def eats(kind: int) -> float:
    """The food one of this type needs in a month."""
    k = game_tables.kind(kind)
    size = k.size + k.abilities.get("appetite", 0)
    if game_tables.UNDEAD in k.flags or NEVER_EATS in k.flags or size <= 0:
        return 0.0
    return max(0.5, size - 2) * (0.5 if game_tables.ANIMAL in k.flags else 1)


def grown(population: int, scales: dict[str, int]) -> float:
    """What the people of a land leave for soldiers."""
    food = min(population, PLENTY) / EACH + max(0, population - PLENTY) / BEYOND
    return food * (1 - 0.1 * scales["death"]) * (1 - 0.1 * abs(scales["cold"]))


def stores(view) -> dict[int, float]:
    """What our forts send to the lands around them. Only the best of them counts."""
    out: dict[int, float] = {}
    for fort in buildings.forts(view):
        share, far, queue = fort_types.kind(view.orders.facts(fort)["fort"]).draws * 100, {fort: 0}, deque([fort])
        while queue:
            n = queue.popleft()
            out[n] = max(out.get(n, 0), share * 6 / (far[n] + 1))
            if far[n] < FAR:
                new = [x for x in view.links.get(n, ()) if x not in far]
                far |= dict.fromkeys(new, far[n] + 1)
                queue.extend(new)
    return out


def supplies(view) -> dict[int, float]:
    """How much food there is in each of our lands, without what our own people bring: see `brings`."""
    sent = stores(view)
    return {n: grown(here["population"], here["scales"]) + sent.get(n, 0) for n in view.mine for here in [view.orders.facts(n)]}


def brings(view, units) -> float:
    """The food that these units find for others: some by their nature, mages by theirs."""
    mages = {c.unit.number: c for c in view.orders.commanders}
    return sum(game_tables.kind(u.kind).abilities.get("supplybonus", 0)
               + (GROWS * view.orders.levels(mages[u.number]).get("nature", 0) if u.number in mages else 0) for u in units)


def hunger(view) -> Counter:
    """For each land the food that everybody of ours needs who is there next month by the orders given so far, less what they bring."""
    f, out = view.orders, Counter()
    going = {c.number: c.target if c.order == order_codes.MOVE else c.unit.province for c in f.commanders}
    led: set[int] = set()
    for c in f.commanders:
        party = company(view, c)
        led |= {u.number for u in party}
        out[going[c.number]] += needs(view, party)
    out.update({n: 0.0 for n in view.mine if n not in out})
    for u in f.units.values():
        if u.owner == f.nation and u.number not in led:
            out[u.province] += eats(u.kind)
    return out


def company(view, c) -> list:
    """A commander and everybody whom he leads."""
    return list({u.number: u for u in (c.unit, *view.orders.army(c))}.values())


def needs(view, units) -> float:
    return sum(eats(u.kind) for u in units) - brings(view, units)
