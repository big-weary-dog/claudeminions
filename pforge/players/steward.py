"""The judgement behind the adventure and the scripted rivals: who leads, whom to hire, and which fights look good. Works for any nation.

It only picks what to offer. Everything it proposes is a list of ordinary actions for `brief.apply`,
and it knows only what `View` shows, so it can be wrong.
"""
from __future__ import annotations

import math
from collections import Counter, deque
from dataclasses import dataclass
from functools import lru_cache
from typing import Callable

from . import brief, clash, codes, gamedata, garrisons, lineup, matchup
from .dials import Dials
from .orders import Commander

UNSEEN = 1.2                # attack as if they were this many times stronger. Reports are right on average; see garrisons.py
LEADER = 34                 # a plain Commander, for leaders that scouts do not describe
FOE_WORTH = 36              # what one ordinary enemy unit counts for, on the scale of `worth`
PER_HEALTH = 3.0            # the same for each point of health, which is what a lost battle tells us
SPECIAL = {"regeneration": 0.3, "fear": 0.4, "awe": 0.4, "heat": 0.3, "cold": 0.3, "poisoncloud": 0.5, "invulnerable": 0.4,
           "damagerev": 0.3, "fireshield": 0.2, "berserk": 0.1, "stormpower": 0.3, "coldpower": 0.3, "iceprot": 0.1}
NATURE = {8: 0.1, 12: 0.3, 73: 0.4}     # flags: cold-blooded or otherworldly kinds, flyers, magic beings
DUG_IN = 1.34               # an attacker needs this much more for an even chance, so odds of 1 mean half the fights are won
THRONE_GUARD = 2.5          # who guards an unclaimed throne fights far better than their equipment says
FULL_SQUAD = 80
CAPTAIN = 40                # who leads this many is a captain
MOST_A_MONTH = 120          # soldiers from one province
SUMMONS = {1, 21}           # effects of rituals that bring troops, or a commander, to where the caster is


@dataclass
class Target:
    land: int
    foes: int               # units expected there
    odds: float             # our strength for each point of theirs
    holder: int | None
    sure: bool              # whether scouts or a battle told us
    throne: bool = False


def _soft(x: float, width: float = 2.3) -> float:
    """x where it is well above zero, fading to nothing below: dice let a weak blow through good armour now and then."""
    return width * math.log1p(math.exp(max(-30.0, min(30.0, x / width))))


@lru_cache(None)
def worth(kind: int) -> float:
    """What one of these counts for in battle. A militiaman is about 10, and two of the same count double.

    It asks how many ordinary blows (damage 14) someone can take through their armour, and what their own blows do to ordinary
    armour (12.5), each with the chance to hit, times morale. The numbers were fitted to 214 battles of our own test games. It
    calls 79% of them right. A measure without the armour threshold managed 70%. What is special about them was weighed by eye
    and only checked: on 703 battles, mages and gods included, it made the predictions a little better.
    """
    k = gamedata.kind(kind)
    (armour, shield), (strikes, shot) = k.cover, k.blows
    hit = lambda edge: 1 / (1 + math.exp(-edge / 5.2))                                              # noqa: E731
    lasts = k.health / max(0.3, _soft(14 - armour)) / max(0.05, hit(10 - k.defence - shield))
    deals = max(0.2, _soft(strikes - 12.5)) * hit(k.attack - 10) + 0.6 * _soft(shot - 12.5) * (shot > 0)
    has = k.abilities
    extra = sum(more for name, more in SPECIAL.items() if has.get(name, 0) > 0) + sum(more for bit, more in NATURE.items() if bit in k.flags)
    return 10 * (lasts * deals) ** 0.425 * max(5, min(20, k.morale)) / 10 * math.exp(extra - 0.3 * ("undisciplined" in has))


def mounted(kind: int) -> float:
    """The worth of a rider together with the horse, which fights and dies on its own. Scouts report only the rider."""
    mount = gamedata.kind(kind).value(gamedata.MOUNT)
    return worth(kind) + (worth(mount) if mount > 0 else 0)


def strength(view, team: list[Commander]) -> float:
    return sum(worth(u.kind) for c in team for u in view.orders.army(c)) + sum(worth(c.unit.kind) for c in team)


def bodies(view, team: list[Commander]) -> dict[int, float]:
    """Everyone in this army by type, horses too. Those whose orders win fights by themselves count for more."""
    men = Counter(u.kind for c in team for u in view.orders.army(c))
    heads = Counter(c.unit.kind for c in team)
    return matchup.riders({k: heads[k] + men[k] * lineup.counts(k) for k in men.keys() | heads.keys()})


def garrison(view, land: int, units: float | None = None) -> dict[int, float]:
    """Who stands there, by type, as far as scouts can tell: they name the types and guess how many there are in all.

    Those we know to be easier or harder than their equipment says count for less or more."""
    now = view.reports.get(land)
    kinds = [k for k in now.scouted.kinds if not gamedata.kind(k).mage] if now and now.scouted else []
    units = view.averages.get(land, now.scouted.units) if kinds and units is None else units
    if kinds and (met := view.counted.get(land)):
        return matchup.riders({k: units * n / sum(met.values()) * matchup.KNOWN.get(k, 1) for k, n in met.items() if not gamedata.kind(k).mage})
    return matchup.riders({k: units / len(kinds) * matchup.KNOWN.get(k, 1) for k in kinds})


def prey(view, start: int, aim: int = 0) -> dict[int, float]:
    """The sort of enemy that soldiers raised in *start* will meet: those around it, and as many again of those we gather for."""
    near = {n for m in (start, *view.near(start)) for n in view.near(m)} - set(view.mine)
    lands = [g for n in near if (view.holders.get(n) or 0) <= 4 and (g := garrison(view, n))] \
        or [g for m in view.mine for n in view.near(m) if n not in view.mine and (g := garrison(view, n))]
    out: Counter = Counter()
    for g, weight in [(g, 1 / len(lands)) for g in lands] + ([(g, 1)] if aim and (g := garrison(view, aim)) else []):
        whole = sum(g.values())
        out.update({k: weight * n / whole for k, n in g.items()} if whole else {})
    return dict(out)


def armies(view, least: int = 5) -> list[list[Commander]]:
    """Commanders with troops, together with the others in the same province. Strongest first."""
    groups: dict[int, list[Commander]] = {}
    for c in view.orders.commanders:
        if view.orders.army(c) and c.unit.province > 0:
            groups.setdefault(c.unit.province, []).append(c)
    out = [g for g in groups.values() if sum(len(view.orders.army(c)) for c in g) >= least]
    return sorted(out, key=lambda g: -strength(view, g))


def muster(view, god: bool = False, spare: int = 0, apart: set[int] = frozenset()) -> list[dict]:
    """Put idle troops under whoever can lead them, in each province, but not under mages: they have books to read.
    With *god*, that includes the god. *spare* is a commander with other work to do, and those *apart* are not ours to fill."""
    out = []
    for n in sorted(view.mine):
        idle = len(brief.idle_troops(view, n))
        heads = [c for c in view.orders.commanders if c.unit.province == n and gamedata.kind(c.unit.kind).leads and not gamedata.kind(c.unit.kind).mage and c.number != spare and c.number not in apart
                 and (god or c.name != view.gods.get(view.orders.nation))]
        for c in sorted(heads, key=lambda c: (-len(view.orders.army(c)), -gamedata.kind(c.unit.kind).leads)):
            room = min(gamedata.kind(c.unit.kind).leads, FULL_SQUAD) - len(view.orders.army(c))
            if idle > 0 and room > 0:
                out.append({"do": "gather", "who": c.number})
                idle -= room
    return out


def targets(view, team: list[Commander], remembered: dict[str, float], start: int = 0, dials: Dials = Dials(),
            more: Counter = Counter()) -> list[Target]:
    """What this army could attack this month, or could if it stood in *start*, with *more* soldiers if you like. Best odds first."""
    ours, us, out = strength(view, team) + sum(worth(k) * n for k, n in more.items()), Counter(bodies(view, team)), []
    us.update(matchup.riders({k: n * lineup.counts(k) for k, n in more.items()}))
    men = sum(len(view.orders.army(c)) for c in team) + len(team) + sum(more.values())
    line = clash.drawn(Counter(u.kind for c in team for u in view.orders.army(c)) + more, Counter(c.unit.kind for c in team))
    for n in view.near(start or team[0].unit.province):
        holder, now = view.holders.get(n), view.reports.get(n)
        if n in view.mine or view.treaties.get(holder or 0, 0) < 0:
            continue
        seen = now.scouted if now else None
        units = view.averages.get(n, seen.units) if seen else dials.unknown
        met = view.counted.get(n) if seen else None                             # a battle showed us each of them
        casts = [k for k in met or seen.kinds if gamedata.kind(k).mage] if seen else []
        kinds = [k for k in met or seen.kinds if k not in casts] if seen else []
        share = {k: met[k] / sum(met[x] for x in kinds) if met else 1 / len(kinds) for k in kinds}
        each = sum(mounted(k) * share[k] for k in kinds) if kinds else FOE_WORTH
        foes = plain = units * (UNSEEN if seen else 1) * each
        foes = max(foes, remembered.get(str(n), 0) * PER_HEALTH)             # who beat us once is no weaker than they look
        if seen and str(n) not in remembered:
            foes *= 1 + dials.glance * view.unsure.get(n, 0.3)
        if now and now.throne and holder == 0:
            foes *= THRONE_GUARD
        if casts:
            foes *= dials.mage_fear
        if kinds and units:                                                     # we know who they are, so we ask how we fare against them
            crowd = units * UNSEEN * foes / max(plain, 1)
            odds = matchup.margin(us, garrison(view, n, crowd))
            if dials.play:
                theirs = [clash.wild(k, round(crowd * share[k], 1)) for k in kinds] + [clash.chief(LEADER, 2)]
                odds = clash.blended(odds, clash.outlook(line, theirs).edge, dials.play)
        else:
            crowd = min(1, 2.2 * men / max(1, units * UNSEEN)) ** dials.crowding        # a handful gets surrounded, however good they are
            odds = crowd * ours / max(DUG_IN * foes, 1)
        out.append(Target(n, round(units), odds, holder, bool(seen or str(n) in remembered), bool(now and now.throne)))
    return sorted(out, key=lambda t: -t.odds)


def wanted(view, team: list[Commander], t: Target, odds: float) -> int:
    """How many more soldiers like the ones we have it takes to attack *t* at these odds. 0 if there are enough."""
    men = sum(len(view.orders.army(c)) for c in team)
    return max(0, math.ceil(men * (odds / max(t.odds, 0.01) - 1)))


def remember(view, memory: dict) -> None:
    """Put this month's reports together with what we knew: see garrisons.py."""
    seen, turn = memory.setdefault("seen", {}), view.orders.turn
    for n, now in view.reports.items():
        if n in view.mine or not now.scouted:
            continue
        old = seen.get(str(n))
        old = old if isinstance(old, dict) else None        # older saves kept a list
        holder, last = (old["holder"], old["turn"]) if old else (now.holder, 0)
        guard = memory.get("guard", {})
        if holder != now.holder:
            guard.pop(str(n), None)                     # someone else stands there now
        elif str(n) in guard and last != turn:
            guard[str(n)] *= 0.85                       # a lost battle counts for less every month that scouts look again
            if guard[str(n)] < 100:
                del guard[str(n)]
        seen[str(n)] = garrisons.report(old, now.holder, now.scouted.units, now.scouted.accuracy, turn)
    known = {int(n): row for n, row in seen.items() if isinstance(row, dict)}
    guess = {n: garrisons.estimate(row) for n, row in known.items()}
    view.averages, view.unsure = {n: men for n, (men, _) in guess.items()}, {n: off for n, (_, off) in guess.items()}
    view.counted = {n: {int(k): many for k, many in row["kinds"].items()} for n, row in known.items() if "kinds" in row}


def front(view, start: int) -> int:
    """The first step from *start* through own land towards the nearest border, or 0."""
    first, queue = {start: 0}, deque([start])
    while queue:
        p = queue.popleft()
        if p != start and any(n not in view.mine for n in view.near(p)):
            return first[p]
        for n in view.near(p):
            if n in view.mine and n not in first:
                first[n] = first[p] or n
                queue.append(n)
    return 0


def seek(view, start: int, good: Callable[[int], bool]) -> int:
    """The first step from *start* through own land to the nearest place that is *good*, or 0."""
    first, queue = {start: 0}, deque([start])
    while queue:
        p = queue.popleft()
        if p != start and good(p):
            return first[p]
        for n in view.near(p):
            if n in view.mine and n not in first:
                first[n] = first[p] or n
                queue.append(n)
    return 0


def odds_words(odds: float, sure: bool) -> str:
    words = ("a sure thing" if odds >= 2 else "good odds" if odds >= 1.25 else "an even fight" if odds >= 0.9
             else "long odds" if odds >= 0.5 else "folly")
    return words if sure else f"perhaps {words}, but nobody has looked"


# whom to hire

def soldiers(view, province: int) -> list[tuple[int, int]]:
    """Two sorts of troops worth offering: the best value, and the best of all. (type, gold)"""
    can = [(k, price) for k, price in brief.hiring(view, province)["troops"].items() if gamedata.kind(k).map_move]
    if not can:
        return []
    value = max(can, key=lambda x: worth(x[0]) / (x[1] + 3))         # cheap troops die for nothing
    best = max(can, key=lambda x: (worth(x[0]), -x[1]))
    return [value] if best == value else [value, best]


PEOPLE = ((5000, 100), (10000, 200), (20000, 300), (40000, 400), (10 ** 9, 500))        # up to so many, one point for each so many
HOME_FORT, BUILT_FORT = 2.0, 1.5        # what a fort makes of the points: 1.75 to 2.25 in the capitals we measured, 1.5 for palisades
DRAWN = 0.3                             # the share of a neighbour's resources that a fort draws in


@dataclass
class Means:
    """What a province can spend on soldiers in one month. All three run out separately, and gold is shared by the whole realm."""
    arms: float                 # resources
    points: float               # recruitment points
    holy: int                   # sacred soldiers


def means(view, province: int) -> Means:
    """The month's resources and recruitment points, by the rules we could confirm by hosting."""
    now = view.reports[province]
    scale = lambda n, key: ((view.reports[n].scales or {}).get(key, 0))                             # noqa: E731
    def iron(n: int) -> float:
        return ((view.reports[n].resources or 0) * (1 - 0.15 * scale(n, "sloth")) * (1 - 0.03 * scale(n, "turmoil"))
                * 100 / (100 + (view.reports[n].unrest or 0)))
    people, points, low = now.population or 0, 20.0, 0
    for top, each in PEOPLE:
        points += max(0, min(people, top) - low) / each
        low = top
    points *= 1 - 0.1 * scale(province, "turmoil")
    arms = iron(province)
    if now.fort:
        points *= HOME_FORT if province == view.home else BUILT_FORT
        arms += DRAWN * sum(iron(n) for n in view.links.get(province, []) if n in view.mine and not view.reports[n].fort)
    else:
        arms /= 2
    if (now.unrest or 0) >= 100:
        arms = points = 0
    return Means(arms, points, max(1, now.strength or 0))


def left(view, province: int, have: Means) -> Means:
    """The same after everyone who already waits in the queue."""
    queue = [gamedata.kind(k) for k, _ in view.orders.provinces[province].troops]
    return Means(have.arms - sum(k.arms for k in queue), have.points - sum(k.points for k in queue), have.holy - sum(k.sacred for k in queue))


def levy(view, province: int, purse: int, taste: float = 0.0, have: Means | None = None,
         foes: matchup.Army | None = None, tailor: float = 1.0) -> dict[int, int]:
    """The strongest lot of troops this province can really raise this month: {type: number}.

    Gold, resources and recruitment points all limit it. So soldiers are picked one by one, each time whoever adds the most
    strength for the share of what is left that they use up: when one of the three runs short, those who need little of it win.
    Gold spent beyond this only waits in the queue.
    *taste*, from 0 to 1, shifts it towards few and good. *foes* are who they will meet: against archers a shield is worth
    its price, against giants a pike is. *tailor* says how much that counts, from 0 to 1. No more than half of them shoot, because somebody has to stand in front.
    """
    now = left(view, province, have or means(view, province))
    can = [(gamedata.kind(k), price) for k, price in brief.hiring(view, province)["troops"].items()
           if gamedata.kind(k).map_move and "poisoncloud" not in gamedata.kind(k).abilities]        # a hydra poisons whoever stands beside it
    limit = {k.number: k.value(gamedata.LIMIT) for k, _ in can}
    tailor *= bool(foes)
    good = {k.number: worth(k.number) ** (1 - tailor) * ((lineup.counts(k.number) * matchup.merit(k.number, foes)) ** tailor if tailor else 1) for k, _ in can}
    best = max(good.values(), default=0)
    can = [x for x in can if good[x[0].number] > 0.06 * best]           # who only gets in the way
    out: dict[int, int] = {}
    while sum(out.values()) < MOST_A_MONTH:
        fit = [(k, price) for k, price in can if price <= purse and k.arms <= now.arms and k.points <= now.points
               and (not k.sacred or now.holy > 0) and not 0 < limit[k.number] <= out.get(k.number, 0)]
        if not fit:
            break
        if 2 * sum(n for k, n in out.items() if matchup.shoots(k)) >= sum(out.values()):
            fit = [x for x in fit if not matchup.shoots(x[0].number)] or fit
        k, price = max(fit, key=lambda x: good[x[0].number] ** (1 + 0.4 * taste)
                       / (x[1] / max(1, purse) + x[0].arms / max(1, now.arms) + x[0].points / max(1, now.points)))
        out[k.number] = out.get(k.number, 0) + 1
        purse, now.arms, now.points, now.holy = purse - price, now.arms - k.arms, now.points - k.points, now.holy - k.sacred
    return out


def late(view, province: int, have: Means | None = None) -> Counter:
    """Troops in the queue who would wait for more than another month."""
    f, have = view.orders, have or means(view, province)
    arms = points = 0
    out: Counter = Counter()
    for k, _ in f.provinces[province].troops:
        arms, points = arms + gamedata.kind(k).arms, points + gamedata.kind(k).points
        if arms > 2 * have.arms or points > 2 * have.points:
            out[k] += 1
    return out


def leader(view, province: int) -> tuple[int, int] | None:
    can = [(k, price) for k, price in brief.hiring(view, province)["commanders"].items() if gamedata.kind(k).leads >= 40]
    return min(can, key=lambda x: (x[1] / min(gamedata.kind(x[0]).leads, FULL_SQUAD), x[1]), default=None)


def mage(view, province: int, purse: int) -> tuple[int, int] | None:
    can = [(k, price) for k, price in brief.hiring(view, province)["commanders"].items()
           if gamedata.kind(k).mage and price <= purse]
    return max(can, key=lambda x: (sum(n for p, n in gamedata.kind(x[0]).levels.items() if p != "holy"), -x[1]), default=None)


def scout(view, province: int, plain: bool = False) -> tuple[int, int] | None:
    """The cheapest who can hide. *plain* asks for real scouts, who lead nobody and cast nothing."""
    can = [(k, price) for k, price in brief.hiring(view, province)["commanders"].items()
           if gamedata.kind(k).stealthy and gamedata.kind(k).leads < CAPTAIN and not (plain and (gamedata.kind(k).leads or gamedata.kind(k).mage or gamedata.kind(k).assassin))]
    return min(can, key=lambda x: x[1], default=None)


def scouting(kind: gamedata.Kind) -> bool:
    """Whether somebody is there to look around. Many captains can hide as well: whoever leads a company belongs to the soldiers."""
    return kind.stealthy and not kind.mage and not kind.assassin and kind.leads < CAPTAIN


def household(view, wandered: dict[str, int]) -> list[dict]:
    """What everyone does without being asked: mages study, priests preach, scouts look around."""
    out, f = [], view.orders
    for c in f.commanders:
        if f.army(c) or c.order != codes.DEFEND:
            continue
        kind, here = gamedata.kind(c.unit.kind), c.unit.province
        if not f.why_not(c, codes.RESEARCH):
            out.append({"do": "research", "who": c.number})
        elif scouting(kind) and view.near(here):
            fresh = [n for n in view.near(here) if n not in view.mine]
            if here in view.mine and not fresh:
                fresh = view.near(here)
            if fresh and (here in view.mine or wandered.get(str(here), 0) < f.turn - 1):
                out.append({"do": "sneak", "who": c.number, "to": min(fresh, key=lambda n: (wandered.get(str(n), 0), n))})
            elif here not in view.mine:
                out.append({"do": "hide", "who": c.number})
        elif kind.stealthy and kind.leads >= CAPTAIN and not kind.mage and here != view.home and f.levels(c).get("holy", 0) < 3:
            continue                                        # nobody to lead here: `Bot._errands` sends them to where soldiers are
        elif not f.why_not(c, codes.PREACH) and here in view.mine and c.unit.kind not in view.silent:
            out.append({"do": "preach", "who": c.number})
    return out
