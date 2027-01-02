"""Forts and laboratories: where, when and by whom."""
from __future__ import annotations

from ...dominions import game_tables
from ...dominions.fort_types import after as fort_after
from ...dominions.fort_types import kind as fort_kind
from ...dominions.fort_types import price as fort_price
from ...dominions.order_codes import LAB
from ...dominions.order_file import Commander
from ..questions import buildings, land_production, mage_value, recruitable_units, travel
from ..questions.buildings import fort_sites, forts, raises, unfinished
from . import soldier_jobs
from .budget import hold, to_keep
from .march_range import Range
from .many_mages import MAGES, month_of_mages, next_mages, places_to_come, strangers, temples
from .month import Month
from .swappable_parts import Part

FAR = 99                        # months: there is no way
NEAR = 5                        # places looked at when a builder is hired among conquered people
YEAR = 12                       # months
AHEAD = 8                       # so many months before the first new fort stands we look for its place and builder: 5 it is built, 3 to get there


def wants_first_fort(m: Month) -> bool:
    """Whether to look for the place and the builder of the one new fort of the first year. The rest of that year's gold wins more as soldiers."""
    return len(forts(m.view)) < 2 and m.f.turn >= m.dials.first_fort - AHEAD


def time_left(m: Month) -> int | None:
    """Months until the first new fort has to be ordered, to stand by the date in `Dials.first_fort`. Below 0 if that is past, None for later forts."""
    if len(forts(m.view)) > 1:
        return None
    return m.dials.first_fort - fort_kind(1).months - m.f.turn


def builders_among_locals(m: Month, sites: list[int], left: int | None = None) -> list[tuple[int, int, int, int]]:
    """Whom conquered people offer who could build, one for each land, the nearest land first: (months to spare, gold, type, land). Anyone can
    build, says the manual. The months are those he would wait at the site if hired now, for a fort to be ordered in *left* months."""
    f, v, go, out = m.f, m.view, Range(m), []
    way = v.paths(sites[0]) if sites else {}
    for n in sorted((n for n in v.mine if not v.reports[n].fort and v.reports[n].fort_holder == f.nation), key=lambda n: (way.get(n, (FAR,))[0], n)):
        can = [(gold, k) for k, gold in recruitable_units.hiring(v, n)["commanders"].items() if not game_tables.kind(k).mage and not game_tables.kind(k).stealthy]
        if can:
            gold, kind = min(can)
            road = 0 if left is None else min((go.walk(site, travel.pace([kind])).get(n, (FAR,))[0] for site in sites), default=FAR)
            out.append(((left or 0) - 1 - road, gold, kind, n))
    return out


def local_builder(m: Month, sites: list[int], left: int | None = None) -> bool:
    """Hire a builder among conquered people, near the site: the capital's places for commanders had better go to mages. With a date, so many
    months are *left*: then only somebody who gets there in time, and it is also true while it is too early."""
    f, v = m.f, m.view
    if any(not game_tables.kind(k).mage for n in v.mine if not v.reports[n].fort for k, _ in f.provinces[n].commanders):
        return True                                 # already on the way
    for spare, gold, kind, n in builders_among_locals(m, sites, left):
        if left is not None and sites:
            if spare > 1:
                return True                         # hired next month, he would still be there a month before he is needed
            if spare < 0 and left > 0:
                continue
        if gold <= f.gold and m.do({"do": "hire", "at": n, "commanders": {str(kind): 1}}):
            m.memory["builder hired"] = [n, kind]
            return True
    return False


def mason(m: Month) -> int:
    """The commander who builds the first new fort, or 0."""
    f, v = m.f, m.view
    if not unfinished(v) and not wants_first_fort(m):
        return 0
    can = [c for c in f.commanders if c.number not in m.on_site and c.unit.province in v.mine
           and not game_tables.kind(c.unit.kind).mage and c.name != v.gods.get(f.nation)
           and c.number != m.memory.get("prophet") and not game_tables.kind(c.unit.kind).stealthy]
    left = None if unfinished(v) else time_left(m)
    old = m.memory.get("mason", 0)
    sites = fort_sites(v, crowded=True) if left is not None else []
    if left is not None:                                                # captains are for armies, if a cheaper one can be there by then
        hired = m.memory.get("builder hired")
        locals_ = [gold for spare, gold, _, _ in builders_among_locals(m, sites[:NEAR], left) if spare > 0 or spare == 0 and gold <= f.gold]
        can = [c for c in can if c.number == old or [c.unit.province, c.unit.kind] == hired or game_tables.kind(c.unit.kind).leads < 40
               or left <= 2 and (not locals_ or game_tables.gold(c.unit.kind, True) <= min(locals_))]
    late = lambda c: max(0, nearest(m, [c], sites) - max(0, left)) if sites else 0                 # noqa: E731
    if not any(c.number == old and not f.army(c) and not late(c) for c in can):
        free = [c for c in can if not f.army(c)]
        heads = sum(game_tables.kind(c.unit.kind).leads >= 40 and not game_tables.kind(c.unit.kind).mage and c.name != v.gods.get(f.nation)
                    for c in f.commanders if c.unit.province in v.mine and c.number not in m.on_site)     # a prophet or a stealthy friar too
        free = [c for c in free if heads > 1 or game_tables.kind(c.unit.kind).leads < 40]       # the only captain leads the army
        old = m.memory["mason"] = min(free, key=lambda c: (late(c), game_tables.kind(c.unit.kind).leads)).number if free else 0
    return old


def masons(m: Month) -> set[int]:
    """Those who build our forts or are on their way to do it. They get no soldiers, or they would march off with them."""
    if not MAGES(m):
        mason(m)
    return known_masons(m.memory)


def known_masons(memory: dict) -> set[int]:
    """The same as noted last."""
    return {memory.get("mason") or 0, *map(int, memory.get("masons", {}))} - {0}


def walk(m: Month, c: Commander, site: int) -> int:
    """Months until this commander gets there."""
    return Range(m).paths(site, [c]).get(c.unit.province, (FAR,))[0]


def nearest(m: Month, people: list[Commander], sites: list[int]) -> int:
    """Months until the first of them gets to one of these places."""
    return min((walk(m, c, n) for n in sites for c in people), default=FAR)


def nearer_builder(m: Month, others: set[int]) -> None:
    """Let one of these *others* begin the next fort, if it can be paid now and he is nearer than the builder we have."""
    f, v, old = m.f, m.view, mason(m)
    sites = fort_sites(v)[:3]
    if MAGES(m) or (time_left(m) or 0) > 0 or unfinished(v) or not wants_first_fort(m) or not sites or f.gold < fort_price(f.nation):
        return
    can = [c for c in f.commanders if c.number in others | {old} and c.number != m.memory.get("prophet") and not game_tables.kind(c.unit.kind).stealthy]
    if can:
        m.memory["mason"] = min(can, key=lambda c: (nearest(m, [c], sites), c.number != old, c.number)).number


def send(m: Month, people: list[Commander], site: int) -> Commander | None:
    """Whoever is nearest goes there. Returns them once they have arrived."""
    who = min((c for c in people if walk(m, c, site) < FAR and c.number not in m.moved), key=lambda c: (walk(m, c, site), mage_value.research(game_tables.kind(c.unit.kind)), c.number), default=None)
    if not who:
        return None
    m.moved.add(who.number)
    if who.unit.province == site:
        return who
    m.do({"do": "move", "who": who.number, "to": Range(m).paths(site, [who])[who.unit.province][1]}, quiet=True)
    return None


def next_lab(m: Month) -> int | None:
    """Which place gets the next laboratory: a fort without one, or else land whose mages are worth the gold by now."""
    f, v = m.f, m.view
    extra = sum(bool(v.reports[n].lab and not v.reports[n].fort) for n in v.mine)
    for site in buildings.lab_sites(v):
        cost = f.bill(site, LAB)
        if v.reports[site].building and not v.reports[site].fort or training_place(v, site):
            continue                                    # see `with_the_fort`
        if not v.reports[site].fort and (m.due or f.turn <= YEAR or extra > f.turn // 7 or f.gold < cost + 150
                                         or len(forts(v)) < 2 and f.gold < fort_price(f.nation) + cost):
            continue                                    # the second fort comes before shamans
        if MAGES(m) and not v.reports[site].fort:
            continue
        return site
    return strangers(m) if MAGES(m) else None


def training_place(view, n: int) -> bool:
    """Whether a fort, finished or not, will train mages and has no laboratory yet."""
    now = view.reports[n]
    return bool((now.fort or now.building) and not now.lab and buildings.would_train(view, n))


def with_the_fort(m: Month, mages: list[Commander]) -> list[tuple[int, int]]:
    """A fort and its laboratory stand in the same month. A laboratory takes one month, also beside a fort that is going up, so a mage is there in
    the last month of the work. He sets out as late as he can, for he does not study on the road. The bills to come: (gold, months until then)."""
    f, v, bills = m.f, m.view, []
    left = {n: 0 if v.reports[n].fort else buildings.months_left(v, n) for n in v.mine if training_place(v, n)}      # 0: it stands, the mage is late
    for site in sorted(left, key=lambda n: (left[n], n)):
        cost, spare = f.bill(site, LAB), left[site] - 1
        way = nearest(m, [c for c in mages if c.number not in m.moved], [site])
        here = send(m, mages, site) if spare <= way < FAR else None
        if spare <= 0 and here and f.gold >= cost and m.do({"do": "build lab", "who": here.number}):
            continue
        if way < FAR:                               # nothing is kept while nobody could build it
            bills.append((cost, max(1, spare)))
    return bills


def laboratory(m: Month, free: list[Commander]) -> None:
    """Send a mage to build the next laboratory, and keep the gold for one that a fort is waiting for."""
    f, v = m.f, m.view
    mages = [c for c in free if set(f.levels(c)) - {"holy"}]
    m.saving = m.due = hold(m, with_the_fort(m, mages))
    mages = [c for c in mages if c.number not in m.moved]
    site = next_lab(m)
    if site is None:
        return
    fort = bool(v.reports[site].fort)
    if len(mages) < 2 and not fort:
        return
    here = send(m, mages, site)
    cost = f.bill(site, LAB)
    if here and f.gold >= cost:
        m.do({"do": "build lab", "who": here.number})
    elif fort:
        m.saving = m.due + to_keep(m, cost, nearest(m, mages, [site]))


def finish(m: Month, begun: list[int], hands: list[Commander]) -> bool:
    """Put a builder back on a fort already paid for. True if that has to come before any new one."""
    v = m.view
    m.builder = not hands and not local_builder(m, begun)
    sites = [n for n in begun if any(walk(m, c, n) < FAR for c in hands)]
    if sites:
        site = min(sites, key=lambda n: min(walk(m, c, n) for c in hands))
        if here := send(m, hands, site):
            m.do({"do": "build fort", "who": here.number})
    return bool(sites) or not hands                     # not if it lies out of reach


def chosen_site(m: Month, hands: list[Commander], sites: list[int]) -> int:
    """Which of the good places the builder heads for: the one settled on before, or else good and near."""
    f, v = m.f, m.view
    old = m.memory.get("site")
    cost, left = fort_price(f.nation), time_left(m)
    if old == hands[0].unit.province and f.gold + 0.7 * land_production.income(v) >= cost and not (v.reports[old].fort or v.reports[old].building):
        sites = [old, *(n for n in sites if n != old)]          # no second thoughts when it is nearly paid for
    near = lambda n: min((walk(m, c, n) for c in hands), default=FAR)     # noqa: E731
    late = lambda n: 0 if left is None else max(0, near(n) - max(0, left))                 # noqa: E731
    return old if old in sites and left is None else min(sites, key=lambda n: (late(n), near(n) + sites.index(n)))


def first_fort(m: Month, hands: list[Commander], left: int) -> None:
    """The first new fort has a date: a place, a builder and the gold are there when it has to be ordered, in so many months."""
    f, v = m.f, m.view
    cost, sites = fort_price(f.nation), fort_sites(v, crowded=True)     # next to the capital too: better there than late
    if not sites:
        return                                      # the way to a place is won by soldiers: the gold is theirs
    if not hands:
        m.builder = not local_builder(m, sites[:NEAR], left) and left <= 2         # a place in the capital only if there is no other way
    months = max(1, left)
    if hands:
        site = m.memory["site"] = chosen_site(m, hands, sites)
        here = send(m, hands, site)
        if left <= 0 and here and f.gold >= cost and m.do({"do": "build fort", "who": here.number}):
            return
        months = max(1, left, nearest(m, hands, [site]))
    m.saving = m.due = hold(m, [(cost, months)])


def with_idle_gold(m: Month) -> None:
    """Order the first new fort before its month if the gold for it is left when everything else is bought, and the builder is there."""
    f, v = m.f, m.view
    if not (time_left(m) or 0) > 0 or f.gold < fort_price(f.nation):
        return
    who = mason(m)
    if any(c.number == who and c.unit.province == m.memory.get("site") for c in f.commanders) and m.do({"do": "build fort", "who": who}):
        m.saving = m.due = 0


def assign_masons(m: Month, people: dict[int, Commander], many: int, gold: int, a_month: int) -> tuple[dict[int, int], dict[int, tuple[int, int, int]]]:
    """Who builds where: ({land: commander}, {land: (type, where he is hired, months until he is there)}). First forts begun that nobody works on, then so
    many places for commanders more at most, as this *gold* pays with what comes in *a_month* until the builders are there: a standing fort made bigger, or
    a new one, no two of them side by side. Whoever is on the way goes on; then comes what is ready first, since each month is half a mage more."""
    v, begun, bigger, new, go = m.view, unfinished(m.view), raises(m.view), fort_sites(m.view), Range(m)
    ranks = {n: i for i, n in enumerate([*begun, *bigger, *new])}
    work = {n: 0 if n in begun else ready(m, n) for n in ranks}
    plan = {n: int(c) for c, n in m.memory.get("masons", {}).items() if int(c) in people and n in ranks}
    ways = [(n not in begun, months + work[n], i, 0, c, n, months) for n, i in ranks.items() for c in people if (months := walk(m, people[c], n)) < FAR]
    locals_ = builders_among_locals(m, [*bigger, *new])
    roads = {(n, kind): go.walk(n, travel.pace([kind])) for kind in {kind for _, _, kind, _ in locals_} for n in ranks}
    ways += [(n not in begun, 1 + roads[n, kind][at][0] + work[n], i, price, (kind, at), n, 1 + roads[n, kind][at][0])
             for n, i in ranks.items() for _, price, kind, at in locals_ if at in roads[n, kind]]
    hires: dict[int, tuple[int, int, int]] = {}
    for more, _, _, _, who, n, months in sorted(ways, key=lambda x: (*x[:4], str(x[4]), x[5])):
        ours = [x for x in {**plan, **hires} if x not in begun]
        if n in plan or n in hires or more and (len(ours) >= many or sum(bill(m, x) for x in [*ours, n]) > gold + a_month * months
                                                or n in new and set(v.near(n)) & set(ours) & set(new)):
            continue
        if isinstance(who, int):
            if who not in plan.values():
                plan[n] = who
        elif who[1] not in [at for _, at, _ in hires.values()]:
            hires[n] = (*who, months)
    return plan, hires


def bill(m: Month, n: int) -> int:
    """The gold for a new fort in this land, or for the next step of the one there."""
    return fort_price(m.f.nation, m.view.reports[n].fort or 0)


def ready(m: Month, n: int) -> int:
    """The months it takes to build that."""
    return fort_kind(fort_after(m.f.nation, m.view.reports[n].fort or 0)).months


def more_forts(m: Month, free: list[Commander]) -> None:
    """After the first year: as many forts at once, new or made bigger, as the gold pays that is left when this month's mages and soldiers are paid. A
    captain without soldiers heads for each, or one is hired near the place, and the gold for those that he cannot begin yet is kept."""
    f, v = m.f, m.view
    m.memory.pop("mason", None)
    people = {c.number: c for c in free if not game_tables.kind(c.unit.kind).mage and not game_tables.kind(c.unit.kind).stealthy and c.number != m.memory.get("prophet")}
    rest = f.gold - m.due - next_mages(v) - soldier_jobs.to_hold(m) - soldier_jobs.to_take(m)
    gold, a_month = max(0, rest), max(0, round(land_production.income(v) - land_production.upkeep(v) - month_of_mages(v)))
    begun, many = unfinished(v), places_to_come(m)
    plan, hires = assign_masons(m, people, many if rest + a_month > 0 else 0, rest, a_month)
    m.memory["masons"] = {str(c): n for n, c in plan.items()}
    m.builder = not plan and not hires and bool(begun or many and (raises(v) or fort_sites(v))) and rest + a_month >= fort_price(f.nation)
    bills = []
    for n, (kind, at, months) in hires.items():
        if m.do({"do": "hire", "at": at, "commanders": {str(kind): 1}}) and n not in begun:
            bills.append((bill(m, n), months))
    for n, who in sorted(plan.items(), key=lambda x: (x[0] not in begun, walk(m, people[x[1]], x[0]))):
        cost, months = 0 if n in begun else bill(m, n), walk(m, people[who], n)
        here = send(m, [people[who]], n)
        if gold >= cost and here and m.do({"do": "build fort", "who": who}):
            gold -= cost
        elif cost:
            bills.append((cost, max(1, months)))
    m.saving = m.due + min(gold, hold(m, bills))


BUILD = Part("build", "forts, laboratories, who builds them and what to save for them", keeps=("mason", "masons", "site", "builder hired"))


@BUILD.version("circles")
def build(m: Month) -> None:
    """Forts whose circles do not overlap, a laboratory in each, and laboratories where mages live. Sets what to save for."""
    f, v = m.f, m.view
    m.saving = m.due = 0
    god = v.gods.get(f.nation)
    free = [c for c in f.commanders if c.number not in m.moved and not f.army(c) and c.unit.province in v.mine and c.name != god]
    if MAGES(m):
        temples(m)
        free = [c for c in free if c.number not in m.moved]
    laboratory(m, free)
    if MAGES(m):
        return more_forts(m, [c for c in free if c.number not in m.moved])
    hands = [c for c in free if c.number == mason(m)]
    if (begun := unfinished(v)) and finish(m, begun, hands):    # paid for already: finish it before anything new
        return
    if wants_first_fort(m) and (left := time_left(m)) is not None:
        first_fort(m, hands, left)
