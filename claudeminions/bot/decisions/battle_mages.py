"""Which mages go to war, with which army, with how many gems, and what they cast there.

The version decides at the beginning of the month who can be a battle mage (`m.casters`) and which spell we work for (`m.war_spell`). Research
and hiring look at the spell, army_moves.staffed asks `along` who goes with an army, and `follow` sends others after the armies once these have
their orders.
"""
from __future__ import annotations

from collections import Counter

from ...battles import matchups
from ...dominions import game_tables, order_codes
from ...dominions.order_file import Commander
from ..questions import army_spells, commander_skills, situation, unit_strength
from .march_range import Range
from .month import Month
from .swappable_parts import Part

BEGINS = 12                     # the month from which we work for such a spell: the first year is for land
BIG = 40                        # so many soldiers are worth battle mages
EACH = 2                        # mages with one army
FIGHTS = 3                      # gems for so many fights go along
CARRIED = 40                    # a commander can carry no more
FAR = 6                         # months that a mage walks to an army at the most

BATTLE_MAGES = Part("battle_mages", "which mages go with the armies, their gems and what they cast", usual="casters")


@BATTLE_MAGES.version("beside")
def beside(m: Month) -> None:
    """Whoever stands beside an army that marches off and knows something useful, without gems or a script."""


@BATTLE_MAGES.version("none")
def none(m: Month) -> None:
    """They all stay with their books."""
    m.casters = {}


@BATTLE_MAGES.version("casters")
def casters(m: Month) -> None:
    """Whoever can cast one of the spells that win battles takes gems for a few fights. Two go with each big army, from wherever they get to its
    goal in the same month; the armies that lack them are followed. Before `BEGINS` all is as in "beside"."""
    if m.f.turn < BEGINS:
        return
    m.war_spell = aim(m)
    f, v = m.f, m.view
    m.casters = {c.number: c for c in situation.present(v) if c.number not in m.moved and not f.army(c) and c.name != v.gods.get(f.nation)
                 and v.near(c.unit.province) and army_spells.castable(v, c)}
    for c in m.casters.values():
        supply(m, c)


def follow(m: Month) -> None:
    """After the armies have their orders: mages walk to where a big army without two of them will be. Who has used up his gems fetches new ones."""
    f, v, go, ways, places = m.f, m.view, Range(m), [], Counter()
    able = {n: c for n, c in (m.casters or {}).items() if n not in m.moved}
    if not able:
        return
    heading = {c.number: c.target if c.order == order_codes.MOVE else c.unit.province for c in f.commanders}
    for c in m.casters.values():
        places[heading[c.number]] += c.number in m.moved
    for team in big_armies(m):
        ahead = heading[team[0].number]
        goal, might = ahead if ahead in v.mine else team[0].unit.province, unit_strength.army(v, team)
        for c in able.values():
            here = c.unit.province
            months = 0 if here == goal else go.paths(goal, [c]).get(here, (99, 0))[0]
            if months <= FAR and (spells := ready(m, c, team)):
                ways.append((-might * army_spells.SPELLS[spells[0].name].points / (1 + months) ** 2, c.number, goal, ahead))
    for _, who, goal, ahead in sorted(ways):            # a near army comes before a big one: it marches on before he is there
        if who in able and places[ahead] < EACH:
            places[ahead] += 1
            c = able.pop(who)
            if c.unit.province != goal:
                m.all([c], "move", to=go.paths(goal, [c])[c.unit.province][1])
    for c in able.values():
        if c.unit.province in v.mine and not v.reports[c.unit.province].lab and not any(affordable(m, c, s) for s in army_spells.castable(v, c)):
            labs = [way[c.unit.province] for n in v.mine if v.reports[n].lab and c.unit.province in (way := go.paths(n, [c]))]
            if labs:
                m.all([c], "move", to=min(labs)[1])


def big_armies(m: Month) -> list[list[Commander]]:
    return [t for t in commander_skills.armies(m.view, BIG) if t[0].unit.province in m.view.mine or m.f.besieges(t[0].unit.province)]


def aim(m: Month) -> game_tables.Spell | None:
    """The spell to work for: the best that we know, unless a better one is worth its research."""
    known = m.f.research

    def paid(s: game_tables.Spell) -> float:
        path, once = army_spells.bill(s)
        return min(1.0, (1 + m.f.gems.get(path, 0)) / (2 * once)) if once else 1.0

    def worth(s: game_tables.Spell) -> float:
        return army_spells.SPELLS[s.name].points * paid(s) / (4 + sum(range(known[s.school] + 1, s.level + 1))) ** 0.5
    return max(army_spells.within_reach(m.view), key=lambda s: (worth(s), -s.number), default=None)


def supply(m: Month, c: Commander) -> None:
    """Gems for the best spell that we have enough of them for, if he stands in a laboratory."""
    if not (c.unit.province in m.view.mine and m.view.reports[c.unit.province].lab):
        return
    for s in army_spells.castable(m.view, c):
        path, once = army_spells.bill(s)
        more = min(CARRIED - sum(m.f.carried(c).values()), once * FIGHTS - m.f.carried(c).get(path, 0), m.f.gems.get(path, 0))
        if more > 0:
            m.do({"do": "give gems", "who": c.number, "path": path, "gems": more}, quiet=True)
        if affordable(m, c, s):
            return


def affordable(m: Month, c: Commander, spell: game_tables.Spell) -> bool:
    """Whether he carries enough for one fight, or at least for two casts of it."""
    path, once = army_spells.bill(spell)
    return m.f.carried(c).get(path, 0) >= min(once, 2 * spell.gems)


def ready(m: Month, c: Commander, team: list[Commander]) -> list[game_tables.Spell]:
    """What he can cast for this army with the gems he carries, best first."""
    men = [u for x in team for u in situation.led(m.view, x)]
    shoot = sum(matchups.shoots(u.kind) for u in men) * 4 >= len(men)
    return [s for s in army_spells.castable(m.view, c) if affordable(m, c, s) and (shoot or not army_spells.SPELLS[s.name].archers)]


def along(m: Month, team: list[Commander], to: int) -> list[Commander]:
    """The team with the battle mages who get *to* there in the same month, each with a script. A spell for the whole army is cast by one.
    An army that stays, before a fort, has only those who are there."""
    stays, taken, out = all(c.unit.province == to for c in team), set(), []
    if sum(len(situation.led(m.view, c)) for c in team) < BIG:
        return team
    for c in m.casters.values():
        if len(out) == EACH or c.number in m.moved or c in team or c.unit.province != to and (stays or to not in Range(m).near([c])):
            continue
        for s in ready(m, c, team):
            if s.name in taken:
                continue
            once = army_spells.SPELLS[s.name].once
            taken |= {s.name} if once else set()
            casts = 1 if once else army_spells.ROUNDS
            if s.gems:
                casts = min(casts, m.f.carried(c)[army_spells.bill(s)[0]] // s.gems)
            m.do({"do": "battle place", "who": c.number, "order": "cast spells", "x": -12}, {"do": "battle script", "who": c.number, "steps": [s.number] * casts}, quiet=True)
            out.append(c)
            break
    return [*team, *out]


def to_hire(m: Month, province: int) -> tuple[int, int] | None:
    """A mage for the spell we work for, if the big armies have not got enough of them and one can be hired here."""
    s = m.war_spell
    if not s:
        return None
    have = m.awaited_casters + sum(all(m.f.levels(c).get(p, 0) >= n for p, n in s.needs.items()) for c in situation.present(m.view))
    if have >= EACH * max(1, len(big_armies(m))) or not (offer := army_spells.hireable(m.view, province, s)):
        return None
    m.awaited_casters += 1                                  # another fort need not hire the same
    return offer[:2]
