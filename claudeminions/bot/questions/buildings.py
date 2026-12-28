"""Where our forts stand, which are unfinished, and where a fort or a laboratory could go."""
from __future__ import annotations

from copy import copy
from dataclasses import replace

from ...dominions import game_tables, order_codes
from ...dominions.fort_types import kind, price as fort_price
from ...dominions.order_codes import LAB, TEMPLE
from . import mage_value, recruitable_units


def forts(view) -> list[int]:
    """Our provinces with a fort, finished or begun."""
    return [n for n in view.mine if view.reports[n].fort or view.reports[n].building]


def unfinished(view) -> list[int]:
    """Forts begun and paid for that nobody works on, because the builder died or was called away."""
    busy = {c.unit.province for c in view.orders.commanders if c.order == order_codes.FORT}
    return [n for n in view.mine if view.reports[n].building and n not in busy]


def fort_sites(view, crowded: bool = False) -> list[int]:
    """Own provinces where a fort would do most, best first. *crowded*: after them also those next to one fort.

    A fort frees the other half of its own province's resources and draws on the neighbours that have none themselves. Two
    forts that share neighbours take from the same pot, and a fort next door takes the whole province out of it. So
    a place next to a fort is only used when there is no other and the gold is there: its laboratory still trains mages.
    """
    have, me = forts(view), view.orders.nation
    circles = {n: set(view.links.get(n, [])) for n in have}
    iron = lambda n: (view.reports[n].resources or 0) if n in view.reports else 0            # noqa: E731
    out = []
    for n in view.mine:
        now = view.reports[n]
        if n in have or now.fort_holder != me or (now.unrest or 0) > 40:
            continue
        inside = sum(n in c for c in circles.values())
        ring = [m for m in view.links.get(n, []) if m not in have]
        shared = [m for m in ring if any(m in c for c in circles.values())]
        value = iron(n) + kind(1).draws * sum(iron(m) if m in view.mine else 40 for m in ring) - 2 * kind(1).draws * sum(max(iron(m), 60) for m in shared)
        value += (now.population or 0) / 150 + (60 if now.throne else 0) + (25 if now.lab else 0)
        value -= 60 * sum((view.holders.get(m) or 0) > 4 and m not in view.mine for m in ring)
        out.append((inside, value, n))
    free = [x for x in out if not x[0]]
    if not free and view.orders.turn >= 4 and view.orders.gold > 0.3 * fort_price(me):
        free = [x for x in out if x[0] == 1]
    rest = [x for x in out if x[0] == 1 and x not in free] if crowded else []
    return [n for some in (free, rest) for _, _, n in sorted(some, reverse=True)]


def months_left(view, site: int) -> int:
    """How many months a fort that is going up still takes. The report counts those done."""
    now = view.reports[site]
    return kind(now.building).months - (now.months or 0)


def would_train(view, site: int, temple: bool = False) -> bool:
    """Whether a fort here could hire a mage once it has a laboratory, and a *temple* if that is said."""
    then, now = copy(view), view.reports[site]
    then.reports = {**view.reports, site: replace(now, lab=True, fort=now.fort or 1, temple=now.temple or temple)}
    return any(game_tables.kind(k).mage for k in recruitable_units.hiring(then, site)["commanders"])


def lacking(view, n: int) -> list[int]:
    """What a fort, finished or not, still needs to train mages: a laboratory, and a temple where nobody but holy mages can be had. Nothing if
    it would train none anyway."""
    now = view.reports[n]
    if not (now.fort or now.building) or now.lab and now.temple:
        return []
    temple = not would_train(view, n)
    if temple and not would_train(view, n, temple=True):
        return []
    return [LAB] * (not now.lab) + [TEMPLE] * temple


def lab_sites(view) -> list[int]:
    """Where a laboratory would let us hire mages who live there: forts without one, then land with mages of its own."""
    out = []
    for n in view.mine:
        now = view.reports[n]
        if now.lab or now.fort_holder != view.orders.nation:
            continue
        if now.fort and not now.building:
            out.append((100, n))
            continue
        heads = [*(k for s in now.sites for k in game_tables.site(s).commanders),
                 *(game_tables.locals_of(now.people or 0)[1] if n != view.home else ())]
        if best := max((mage_value.research(game_tables.kind(k)) for k in heads), default=0):
            out.append((best, n))
    return [n for _, n in sorted(out, reverse=True)]
