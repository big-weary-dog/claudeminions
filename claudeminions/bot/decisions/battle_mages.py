"""Which mages go to war, with which army, with how many gems, and what they are told to cast.

The version decides at the beginning of the month who can go (`m.casters`). army_moves.staffed and sieges.give ask `along` who goes with an army, and
`follow` sends others after the armies once these have their orders. Most mages are told nothing: they choose better than we do. How many it takes, and
who has to be told: docs/bot/findings.md, "Mages of our own with an army".
"""
from __future__ import annotations

from collections import Counter

from ...battles import spell_worth
from ...dominions import game_tables, order_codes
from ...dominions.order_file import Commander
from ..questions import commander_skills, fight_outcome, situation, spells, unit_strength
from .march_range import Range
from .month import Month
from .swappable_parts import Part

SCHOOLS = ("Conjuration", "Alteration", "Evocation", "Construction", "Enchantment", "Thaumaturgy")
READY = 3                       # mages go to war when our schools have this level on average: with less they add next to nothing to an army
BIG = 40                        # so many soldiers are worth battle mages
SOLDIERS, MOST = 5, 20          # one mage for so many soldiers, and no more with one army
AWAY = 0.5                      # of all our mages at the most: the others stay with their books
GEMS = 3                        # of each of his paths, for one fight
FAR = 6                         # months that a mage walks to an army at the most
PLACE = -7                      # close behind the foot: from farther back he reaches nobody

BATTLE_MAGES = Part("battle_mages", "which mages go with the armies, their gems and what they cast", usual="many")


@BATTLE_MAGES.version("beside")
def beside(m: Month) -> None:
    """Up to two of those who stand beside an army that marches off and know something useful, without gems or a script."""


@BATTLE_MAGES.version("none")
def none(m: Month) -> None:
    """They all stay with their books."""
    m.casters = {}


@BATTLE_MAGES.version("many")
def many(m: Month) -> None:
    """One for every few soldiers of each big army, up to half of all we have, the strongest first. They come from wherever they get to its goal in the
    same month, and follow the armies that lack them. Until we have studied enough (`READY`) all is as in "beside"."""
    if knowledge(m) < READY:
        return
    f, v = m.f, m.view
    mages = [c for c in situation.present(v) if game_tables.kind(c.unit.kind).mage and c.name != v.gods.get(f.nation) and not f.army(c)]
    away = lambda c: not (c.unit.province in v.mine and v.reports[c.unit.province].lab)      # noqa: E731
    mages.sort(key=lambda c: (not away(c), -sum(n for p, n in f.levels(c).items() if p != "holy"), c.number))
    m.casters = {c.number: c for c in mages[:round(AWAY * len(mages))] if c.number not in m.moved and spells.for_battle(v, c)}


def knowledge(m: Month) -> float:
    """The average level of the schools that teach battle spells."""
    return sum(m.f.research.get(s, 0) for s in SCHOOLS) / len(SCHOOLS)


def places(m: Month, team: list[Commander], ahead: int = 0) -> int:
    """How many mages this army should have, where it stands or on its way *ahead*. None if no rival is near: soldiers are enough for the rest."""
    men = sum(len(situation.led(m.view, c)) for c in team)
    return min(MOST, men // SOLDIERS) if men >= BIG and any(rival_near(m, n) for n in {ahead or team[0].unit.province, team[0].unit.province}) else 0


def rival_near(m: Month, land: int) -> bool:
    """Whether another nation, not the independents, holds this land or one next to it."""
    v = m.view
    return any((v.holders.get(n) or 0) > fight_outcome.INDEPENDENTS and n not in v.mine for n in (land, *v.near(land)))


def big_armies(m: Month) -> list[list[Commander]]:
    return [t for t in commander_skills.armies(m.view, BIG) if t[0].unit.province in m.view.mine or m.f.besieges(t[0].unit.province)]


def follow(m: Month) -> None:
    """After the armies have their orders: mages walk to where a big army without enough of them will be."""
    v, go, ways, there = m.view, Range(m), [], Counter()
    able = {n: c for n, c in (m.casters or {}).items() if n not in m.moved}
    if not able:
        return
    heading = {c.number: c.target if c.order == order_codes.MOVE else c.unit.province for c in m.f.commanders}
    for c in m.casters.values():
        there[heading[c.number]] += c.number in m.moved
    wanted: Counter = Counter()
    for team in big_armies(m):
        ahead = heading[team[0].number]
        goal, might = ahead if ahead in v.mine else team[0].unit.province, unit_strength.army(v, team)
        wanted[ahead] += places(m, team, ahead)
        for c in able.values():
            here = c.unit.province
            months = 0 if here == goal else go.paths(goal, [c]).get(here, (99, 0))[0]
            if months <= FAR:
                ways.append((-might / (1 + months) ** 2, c.number, goal, ahead))
    for _, who, goal, ahead in sorted(ways):            # a near army comes before a big one: it marches on before he is there
        if who in able and there[ahead] < wanted[ahead]:
            there[ahead] += 1
            c = able.pop(who)
            if c.unit.province != goal:
                supply(m, c)
                m.all([c], "move", to=go.paths(goal, [c])[c.unit.province][1])


def supply(m: Month, c: Commander) -> None:
    """A few gems of each of his paths, if he stands in a laboratory."""
    here = c.unit.province
    if here not in m.view.mine or not m.view.reports[here].lab:
        return
    for path in m.f.levels(c):
        more = min(GEMS - m.f.carried(c).get(path, 0), m.f.gems.get(path, 0)) if path != "holy" else 0
        if more > 0:
            m.do({"do": "give gems", "who": c.number, "path": path, "gems": more}, quiet=True)


def along(m: Month, team: list[Commander], to: int) -> list[Commander]:
    """The team with the battle mages who get *to* there in the same month, those first who can do most against whoever stands there.
    An army that stays, before a fort, has only those who are there."""
    v, room = m.view, places(m, team, to)
    if not room or not m.casters:
        return team
    stays, go = all(c.unit.province == to for c in team), Range(m)
    can = [c for c in m.casters.values() if c.number not in m.moved and c not in team and (c.unit.province == to or not stays and to in go.near([c]))]
    ours, enemy, known = Counter(u.kind for c in team for u in situation.led(v, c)), facing(m, to), {}
    for c in can:
        levels = {p: n for p, n in m.f.levels(c).items() if n}
        key = tuple(sorted(levels.items()))
        if key not in known:
            spells_, gems = spells.for_battle(v, c), dict.fromkeys(levels, GEMS)
            steps = spell_worth.script(spells_, levels, gems, enemy, ours)
            known[key] = sum(spell_worth.worth(s, levels[next(iter(s.needs))], enemy, ours) for s in steps), \
                [s.number for s in steps] if any(spell_worth.gives_himself_up(s) for s in spells_) else []
    rate = lambda c: known[tuple(sorted((p, n) for p, n in m.f.levels(c).items() if n))]     # noqa: E731
    chosen = sorted(can, key=lambda c: (-rate(c)[0], c.number))[:room]
    for i, c in enumerate(chosen):
        supply(m, c)
        m.do({"do": "battle place", "who": c.number, "order": "cast spells", "x": PLACE, "y": (i % 9 - 4) * 2},
             {"do": "battle script", "who": c.number, "steps": rate(c)[1]}, quiet=True)
    return [*team, *chosen]


def facing(m: Month, land: int) -> dict[int, float]:
    """The soldiers whom we expect there, by type. Nobody if no one has looked."""
    d = m.dials
    foe = fight_outcome.Foe.of(m.view, land, d.unknown, d.glance, d.mage_fear, m.guard.get(str(land)))
    return {k: foe.units * share for k, share in foe.share.items()}
