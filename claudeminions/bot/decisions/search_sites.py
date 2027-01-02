"""Which mages look for magic sites, and where.

Somebody who searches does not study that month, nor on the way. So a search is worth the gems of the sites he can find there, for as long as we
may hold them, less that research. A gem of a path we have few of counts for more, so mages with rare paths go first.
"""
from __future__ import annotations

from ..questions import borders, fighting_god, mage_value, magic_sites
from ...dominions import game_tables
from ...dominions.order_file import Commander
from .march_range import Range
from .month import Month
from .swappable_parts import Part

HELD = 36                       # months that a site found now brings its gems
GEM = 4                         # what the first gem of a path is worth in research
PLENTY = 50                     # with so many in store another one is worth half
OUT = 1 / 3                     # of the mages with nothing else to do are away from their books at once, at the most

SITE_SEARCH = Part("site_search", "which mages look for magic sites, and where", keeps=("searched", "searched paths"))


@SITE_SEARCH.version("where they stand")
def where_they_stand(m: Month, c: Commander) -> None:
    """One look at each land by whoever happens to be there with nothing to do, whatever his paths, on the toss of a coin."""
    here, looked = str(c.unit.province), m.memory.setdefault("searched", {})
    if looked.get(here, 0) < 1 and m.chance(0.5):
        if m.do({"do": "search", "who": c.number}, quiet=True):
            looked[here] = looked.get(here, 0) + 1
            m.moved.add(c.number)


@SITE_SEARCH.version("sent out")
def sent_out(m: Month, c: Commander) -> None:
    """Mages walk to the lands where they find the most for the research they miss. A land is searched again for other paths and by better mages."""
    if m.searchers is None:
        m.searchers = plan(m)
    if c.number not in m.searchers:
        return
    land, step = m.searchers[c.number]
    if step:
        m.all([c], "move", to=step)
    elif m.do({"do": "search", "who": c.number}, quiet=True):
        m.moved.add(c.number)
        seen = m.memory.setdefault("searched paths", {}).setdefault(str(land), {})
        for p, n in magic_sites.paths(m.f.levels(c)).items():
            seen[p] = max(n, seen.get(p, 0))


def worth(m: Month, land: int, levels: dict[str, int]) -> float:
    """A search of this land by somebody with these *levels*, in research."""
    seen, divined = m.memory.get("searched paths", {}).get(str(land), {}), m.memory.get("divined", ())
    return HELD * sum(magic_sites.gems(p, seen.get(p, 0), n) * price(m, p) for p, n in levels.items() if f"{p} {land}" not in divined)


def price(m: Month, path: str) -> float:
    """What another gem of this path is worth to us, in research."""
    return GEM * PLENTY / (PLENTY + m.f.gems.get(path, 0))


def plan(m: Month) -> dict[int, tuple[int, int]]:
    """Who searches: commander -> (land, where to go this month, or 0 if he is there)."""
    f, v, go, god = m.f, m.view, Range(m), fighting_god.awake(m.view)
    free = [c for c in f.commanders if c is not god and c.number not in m.moved and not f.army(c) and c.unit.province in v.mine
            and game_tables.kind(c.unit.kind).mage and magic_sites.paths(f.levels(c))]
    danger = borders.rivals(v)                          # those we have peace with don't count
    safe = [n for n in v.mine if not danger & set(v.near(n)) and not (v.reports[n].fort and v.reports[n].fort_holder != f.nation)]
    ways = []
    for c in free:
        levels, study = magic_sites.paths(f.levels(c)), mage_value.research(game_tables.kind(c.unit.kind))
        for n in safe:
            gain = worth(m, n, levels)
            if gain <= study:
                continue
            months, step = (0, 0) if n == c.unit.province else go.paths(n, [c]).get(c.unit.province, (99, 0))
            if gain > study * (months + 1):
                ways.append((gain / (months + 1) - study, -c.number, n, step))
    out, lands = {}, set()
    for _, who, n, step in sorted(ways, reverse=True):
        if len(out) >= max(1, OUT * len(free)):
            break
        if -who not in out and n not in lands:
            out[-who] = n, step
            lands.add(n)
    return out
