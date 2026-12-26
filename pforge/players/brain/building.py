"""Forts and laboratories: where, when and by whom."""
from __future__ import annotations

from .. import brief, codes, gamedata
from ..dials import Dials
from ..forts import price as fort_price
from ..orders import BUILDING_GOLD, Commander
from ..ask import scholars
from . import buying
from .month import Month
from .parts import Part


def forts(view) -> list[int]:
    return [n for n in view.mine if view.reports[n].fort or view.reports[n].building]


def fort_sites(view) -> list[int]:
    """Own provinces where a fort would do most, best first.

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
        value = iron(n) + 0.3 * sum(iron(m) if m in view.mine else 40 for m in ring) - 0.6 * sum(max(iron(m), 60) for m in shared)
        value += (now.population or 0) / 150 + (60 if now.throne else 0) + (25 if now.lab else 0)
        value -= 60 * sum((view.holders.get(m) or 0) > 4 and m not in view.mine for m in ring)
        out.append((inside, value, n))
    free = [x for x in out if not x[0]]
    if not free and view.orders.turn >= 4 and view.orders.gold > 0.3 * fort_price(me):
        free = [x for x in out if x[0] == 1]
    return [n for _, _, n in sorted(free, reverse=True)]


def forts_wanted(view, eager: int, mages: int = 0, dials: Dials = Dials()) -> int:
    """How many forts to have by now. Each one with a laboratory trains a mage a month, so the more *mages* a player
    wants, the more forts. One more every few months, as far as land and income carry them, and sooner with gold to spare."""
    rich = view.orders.gold > 1200                          # more than can be spent in the forts there are
    most = max(1, eager, mages // 2) + int(buying.income(view) // 400)
    turn, lands = view.orders.turn, len(view.mine)
    early = 0 if turn < dials.fort_month and lands < dials.fort_lands else 1          # the first months belong to the armies that win land
    return 1 + min(most + rich, early + max(0, (turn - 5) // dials.fort_pace) + rich, max(early, lands // 3))      # more once the realm can carry them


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
        heads = [*(k for s in now.sites for k in gamedata.site(s).commanders),
                 *(gamedata.locals_of(now.people or 0)[1] if n != view.home else ())]
        if best := max((scholars.research(gamedata.kind(k)) for k in heads), default=0):
            out.append((best, n))
    return [n for _, n in sorted(out, reverse=True)]


def local_builder(m: Month, sites: list[int]) -> bool:
    """Hire a builder among conquered people, near the site: the capital's one commander a month had better be a mage."""
    f, v = m.f, m.view
    if any(not gamedata.kind(k).mage for n in v.mine if not v.reports[n].fort for k, _ in f.provinces[n].commanders):
        return True                                 # already on the way
    way = v.paths(sites[0]) if sites else {}
    for n in sorted((n for n in v.mine if not v.reports[n].fort and v.reports[n].fort_holder == f.nation), key=lambda n: (way.get(n, (99,))[0], n)):
        can = [(price, k) for k, price in brief.hiring(v, n)["commanders"].items() if not gamedata.kind(k).mage and not gamedata.kind(k).stealthy]
        if can and min(can)[0] <= f.gold and m.do({"do": "hire", "at": n, "commanders": {str(min(can)[1]): 1}}):
            return True
    return False


def unfinished(m: Month) -> list[int]:
    """Forts begun and paid for that nobody works on, because the builder died or was called away."""
    v = m.view
    busy = {c.unit.province for c in m.f.commanders if c.order == codes.FORT}
    return [n for n in v.mine if v.reports[n].building and n not in busy]


def mason(m: Month) -> int:
    """The commander who builds our forts, or 0. They get no soldiers, or they would march off with them."""
    f, v = m.f, m.view
    if not unfinished(m) and len(forts(v)) >= forts_wanted(v, m.temper.forts, m.temper.mages, m.dials):
        return 0
    can = [c for c in f.commanders if c.number not in m.on_site and c.unit.province in v.mine
           and not gamedata.kind(c.unit.kind).mage and c.name != v.gods.get(f.nation)
           and c.number != m.memory.get("prophet") and not gamedata.kind(c.unit.kind).stealthy]
    old = m.memory.get("mason", 0)
    if not any(c.number == old and not f.army(c) for c in can):
        free = [c for c in can if not f.army(c)]
        heads = sum(gamedata.kind(c.unit.kind).leads >= 40 for c in can)
        free = [c for c in free if heads > 1 or gamedata.kind(c.unit.kind).leads < 40]       # the only captain leads the army
        old = m.memory["mason"] = min(free, key=lambda c: gamedata.kind(c.unit.kind).leads).number if free else 0
    return old


def to_save(m: Month, cost: int, hands: list[Commander], sites: list[int]) -> int:
    """What to keep back for the next fort. Nobody can start before the builder is there, and until then more gold comes in."""
    walks = [m.view.paths(n)[c.unit.province][0] for n in sites for c in hands if c.unit.province in m.view.paths(n)]
    months = min(walks) if walks else 2                         # somebody has to be hired first, or land to be taken
    return max(0, int(cost - m.dials.fort_trust * months * buying.income(m.view)))


BUILD = Part("build", "forts, laboratories, who builds them and what to save for them", keeps=("mason", "site"))


@BUILD.version("circles")
def build(m: Month) -> None:
    """Forts whose circles do not overlap, a laboratory in each, and laboratories where mages live. Sets what to save for."""
    f, v, t = m.f, m.view, m.temper
    m.saving, god, cost = 0, v.gods.get(f.nation), fort_price(f.nation)
    free = [c for c in f.commanders if c.number not in m.moved and not f.army(c) and c.unit.province in v.mine and c.name != god]

    def send(people: list, site: int) -> Commander | None:
        """Whoever is nearest goes there. Returns them once they have arrived."""
        way = v.paths(site)
        who = min((c for c in people if c.unit.province in way and c.number not in m.moved), key=lambda c: (way[c.unit.province][0], c.number), default=None)
        if not who:
            return None
        m.moved.add(who.number)
        if who.unit.province == site:
            return who
        m.do({"do": "move", "who": who.number, "to": way[who.unit.province][1]}, quiet=True)
        return None

    mages = [c for c in free if set(f.levels(c)) - {"holy"}]
    extra = sum(bool(v.reports[n].lab and not v.reports[n].fort) for n in v.mine)
    for site in lab_sites(v):
        fort = bool(v.reports[site].fort)
        if not fort and (f.turn < 6 or extra > f.turn // 7 or f.gold < BUILDING_GOLD + 150
                         or len(forts(v)) < 2 and f.gold < cost + BUILDING_GOLD):
            continue                                    # the second fort comes before shamans
        if len(mages) < 2 and not fort:
            break
        here = send(mages, site)
        if fort and f.gold < BUILDING_GOLD:
            m.saving = BUILDING_GOLD
        if here and f.gold >= BUILDING_GOLD:
            m.do({"do": "build lab", "who": here.number})
        break
    hands = [c for c in free if c.number == mason(m)]
    if begun := unfinished(m):                      # paid for already: finish it before anything new
        m.builder = not hands and not local_builder(m, begun)
        sites = [n for n in begun if any(c.unit.province in v.paths(n) for c in hands)]
        if sites:
            site = min(sites, key=lambda n: min(v.paths(n)[c.unit.province][0] for c in hands if c.unit.province in v.paths(n)))
            if here := send(hands, site):
                m.do({"do": "build fort", "who": here.number})
        if sites or not hands:                      # not if it lies out of reach
            return
    if len(forts(v)) >= forts_wanted(v, t.forts, t.mages, m.dials):
        return
    sites = fort_sites(v)[:3]
    m.saving = max(m.saving, to_save(m, cost if sites else cost // 2, hands, sites))
    m.builder = not hands and not local_builder(m, sites)       # nobody free: hire someone
    if hands and sites:
        old = m.memory.get("site")
        if old == hands[0].unit.province and f.gold + 0.7 * buying.income(v) >= cost and not (v.reports[old].fort or v.reports[old].building):
            sites = [old, *(n for n in sites if n != old)]          # no second thoughts when it is nearly paid for
        near = lambda n: min((v.paths(n).get(c.unit.province, (99,))[0] for c in hands), default=99)     # noqa: E731
        site = old if old in sites else min(sites, key=lambda n: near(n) + sites.index(n))
        m.memory["site"] = site
        here = send(hands, site)
        if here and f.gold >= cost and m.do({"do": "build fort", "who": here.number}):
            m.saving = 0
