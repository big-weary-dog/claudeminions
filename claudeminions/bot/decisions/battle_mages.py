"""Which mages go to war, with which army, with how many gems, and what they are told to cast.

There is no share of mages who fight. Every fight calls for them: the attacks of this month (`along`), those that the war plan has set for later and
those that an idle army could win with them (`follow`), and the storms of forts (`to_sieges`). It gets as many as raise what it is worth to us by more
than they cost: the months that they do not study, and those of them who fall. Everybody else studies, and goes home for it.
Most mages are told nothing: they choose better than we do. Who has to be told: docs/bot/findings.md, "Mages of our own with an army".
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass

from ...battles import fort_sieges, spell_worth
from ...dominions import game_tables, order_codes
from ...dominions.order_file import Commander
from ..questions import commander_skills, fight_outcome, situation, spells
from . import land_worth, mage_strength, win_chances
from .march_range import Range
from .month import Month
from .swappable_parts import Part

STUDY = 1.0                     # how dear a month without study is. At 1 a mage's price is worth as many months of study as a land pays us income
FALL, FALL_IN_STORM = 0.17, 0.06            # the share of the mages who die in a fight: behind the soldiers in a storm hardly anybody reaches them
STORM = 0.7                     # the chance from which we storm
DEAD_IF_WON, DEAD_IF_LOST = 0.2, 0.5        # soldiers who die in a storm: for each gold piece that an even chance would take, and for each of ours
FORT = 1000                     # gold that a fort is worth besides its land: what a new one costs us
FAR = 6                         # months that a mage walks to a fight at the most
GEMS = 3                        # of each of his paths, for one fight
PLACE = -7                      # close behind the foot: from farther back he reaches nobody

BATTLE_MAGES = Part("battle_mages", "which mages go with the armies, their gems and what they cast", usual="called", keeps=("besieging",))


@BATTLE_MAGES.version("beside")
def beside(m: Month) -> None:
    """Up to two of those who stand beside an army that marches off and know something useful, without gems or a script."""


@BATTLE_MAGES.version("none")
def none(m: Month) -> None:
    """They all stay with their books."""
    m.casters = {}


@BATTLE_MAGES.version("called")
def called(m: Month) -> None:
    """Whoever knows useful spells can be called to a fight, and goes if he adds more to it than his study is worth."""
    f, v = m.f, m.view
    mages = [c for c in situation.present(v) if game_tables.kind(c.unit.kind).mage and c.name != v.gods.get(f.nation) and not f.army(c)]
    m.casters = {c.number: c for c in mages if c.number not in m.moved and mage_strength.worth(m, c) > 0}
    since = m.memory.setdefault("besieging", {})
    now = {str(t[0].unit.province) for t in commander_skills.armies(v, 1) if f.besieges(t[0].unit.province)}
    m.memory["besieging"] = {n: since.get(n, f.turn) for n in sorted(now)}


@dataclass
class Fight:
    """One that may be fought. *gain* says what it is worth in gold if the mages make us so many times as strong."""
    land: int
    gold: float                 # our soldiers there
    gain: Callable[[float], float]
    falls: float = FALL
    each: float = 1.0           # how much more than in the open a mage is worth there

    def aid(self, worths: list[float]) -> float:
        """How many times as strong these mages make us. Each needs soldiers before him."""
        return 1 + self.each * sum(sorted(worths, reverse=True)[:int(self.gold // mage_strength.SCREEN)]) / self.gold


def open_field(m: Month, team: list[Commander], land: int, start: int = 0, months: int = 0) -> Fight:
    """An attack on this land, in so many *months*."""
    view, nation = m.view, (m.view.holders.get(land) or 0) > fight_outcome.INDEPENDENTS
    us, soldiers = fight_outcome.Army.of(view, team), mage_strength.gold(m, team)
    t = win_chances.against(m, us, win_chances.Foe.of(m, land))
    odds, prize, later = t.odds / m.caution / win_chances.care(m, t), prize_of(m, t), m.dials.patience ** months
    return Fight(land, soldiers, lambda aid: later * max(0.0, t.curve.gain(odds * aid, us.men, prize, soldiers, mourned(m), nation)))


def mourned(m: Month) -> float:
    """What a gold piece of dead soldiers costs, as the war plan reckons it that looks ahead."""
    return m.dials.mourned(m.dials.ahead - 1)


def storm(m: Month, land: int, ours: Counter, inside: Counter) -> Fight:
    """The storm of the fort there by these soldiers. Without a good chance nobody storms, and it is worth nothing."""
    fort, soldiers = m.f.facts(land)["fort"], max(mage_strength.LEAST, fort_sieges.gold(ours))
    prize = FORT + prize_of(m, win_chances.Target(land, 0, 1.0, None, m.view.holders.get(land), True))
    even = fort_sieges.gold_to_storm(fort, ours, inside, 0.5) if fort_sieges.gold(ours) else 0.0

    def gain(aid: float) -> float:
        won = fort_sieges.chance_to_storm(fort, ours, inside, (aid - 1) * soldiers)
        dead = won * DEAD_IF_WON * even + (1 - won) * DEAD_IF_LOST * soldiers
        return max(0.0, won * prize - dead * mourned(m)) if won >= STORM else 0.0
    return Fight(land, soldiers, gain, FALL_IN_STORM, mage_strength.IN_STORM)


def prize_of(m: Month, t: win_chances.Target) -> float:
    """What the land is worth, also if we are on our way there already."""
    claimed, m.claimed = m.claimed, m.claimed - {t.land}
    gold = land_worth.worth(m)(t)
    m.claimed = claimed
    return gold


def costs(m: Month, c: Commander, months: float, falls: float) -> float:
    """What it costs to send this mage to a fight: the months away from his books, and that he may fall."""
    price = game_tables.gold(c.unit.kind, True)
    return price * (STUDY * months / m.dials.months + falls)


def studies(m: Month, land: int) -> bool:
    return land in m.view.mine and bool(m.view.reports[land].lab)


def choose(m: Month, fight: Fight, there: list[Commander], can: list[tuple[Commander, float]]) -> list[Commander]:
    """Those of *can*, as (mage, months that it takes him), with whom the fight gains most, less what they cost. One mage alone may change nothing where ten
    win it, so all numbers are tried, those first who do most for their price. Who is *there* already is no longer asked."""
    offers = sorted(((mage_strength.worth(m, c), costs(m, c, months, fight.falls), c) for c, months in can), key=lambda x: (-x[0] / x[1], x[2].number))
    worths, paid, best, take = [mage_strength.worth(m, c) for c in there], 0.0, 0.0, 0
    before = fight.gain(fight.aid(worths))
    for i, (worth, cost, _) in enumerate(offers[:max(0, int(fight.gold // mage_strength.SCREEN) - len(there))], 1):
        worths.append(worth)
        paid += cost
        if (net := fight.gain(fight.aid(worths)) - before - paid) > best:
            best, take = net, i
    return [c for *_, c in offers[:take]]


def free(m: Month) -> list[Commander]:
    return [c for c in (m.casters or {}).values() if c.number not in m.moved]


def along(m: Month, team: list[Commander], to: int) -> list[Commander]:
    """The team that marches *to* there, with the mages whom that fight calls for, of those who get there in the same month."""
    can = free(m)
    if not can or to in m.view.mine or not any(situation.led(m.view, c) for c in team):
        return team
    go = Range(m)
    near = [(c, 1 + studies(m, c.unit.province)) for c in can if c not in team and to in go.near([c])]
    chosen = choose(m, open_field(m, team, to), [], near) if near else []
    prepare(m, chosen, team, to)
    return [*team, *chosen]


def before_walls(m: Month, team: list[Commander], ours: Counter, inside: Counter, storms: bool) -> list[Commander]:
    """The besiegers with the mages who stand there and are to stay. In a storm they all fight."""
    land = team[0].unit.province
    here = [c for c in free(m) if c.unit.province == land and c not in team]
    if here and not storms:
        wait = breach_in(m, land, ours, inside) + 1
        here = choose(m, storm(m, land, ours, inside), [], [(c, wait) for c in here])
    prepare(m, here, team, land)
    return [*team, *here]


def breach_in(m: Month, land: int, ours: Counter, inside: Counter) -> int:
    """In how many months the walls should be down."""
    if not m.f.why_not(next(c for c in m.f.commanders if c.unit.province == land), order_codes.STORM):
        return 0
    whole = fort_sieges.months_to_breach(m.f.facts(land)["fort"], ours, inside)
    return FAR if whole is None else max(1, whole - (m.f.turn - m.memory.get("besieging", {}).get(str(land), m.f.turn)))


def for_storm(m: Month, land: int, ours: Counter, inside: Counter) -> tuple[list[Commander], float]:
    """The mages whom the storm of this fort by these soldiers calls for, and what they add with those who are there already, in gold of soldiers."""
    go, fight = Range(m), storm(m, land, ours, inside)
    there = [c for c in m.casters.values() if c.unit.province == land]
    ways = [(c, way[0]) for c in free(m) if (way := go.paths(land, [c]).get(c.unit.province)) and 0 < way[0] <= FAR]
    chosen = choose(m, fight, there, [(c, 2 * months + studies(m, c.unit.province)) for c, months in ways])
    return chosen, (fight.aid([mage_strength.worth(m, c) for c in (*there, *chosen)]) - 1) * fight.gold


def to_siege(m: Month, land: int, mages: list[Commander], breached_in: int) -> None:
    """They go there, but not before they have to: until then they can study."""
    go = Range(m)
    for c in mages:
        months, step = go.paths(land, [c])[c.unit.province]
        if months >= breached_in:
            supply(m, c)
            m.all([c], "move", to=step)


def follow(m: Month) -> None:
    """After the armies have their orders: mages walk to where the war plan meets for a later attack, and to idle armies that could win something with
    them. Whoever is wanted nowhere goes home to study."""
    if not free(m):
        return
    go, parties = Range(m), m.parties
    waiting = [([c for i in p.party for c in parties[i].team], p.meet, p.months, [p.land]) for p in m.chosen if p.months]
    heading = {c.number: c.target if c.order == order_codes.MOVE else c.unit.province for c in m.f.commanders}
    busy = {c.number for team, *_ in waiting for c in team}
    for team in commander_skills.armies(m.view, 1):
        ahead = heading[team[0].number]
        if ahead in m.view.mine and team[0].number not in busy:
            waiting.append((team, ahead, 0, [t.land for t in win_chances.targets(m, team, ahead) if t.land not in m.claimed]))
    for team, meet, months, lands in waiting:
        send(m, go, team, meet, months, lands)
    for c in free(m):
        if not studies(m, c.unit.province):
            home(m, go, c)


def send(m: Month, go: Range, team: list[Commander], meet: int, months: int, lands: list[int]) -> None:
    """Calls mages to where this team will stand, for the one of these lands where they gain most."""
    if not team or not any(situation.led(m.view, c) for c in team):
        return
    can = []
    for c in free(m):
        way = go.paths(meet, [c]).get(c.unit.province)
        if way and way[0] <= max(months, 1):               # next month nobody knows whether the army is still there
            can.append((c, way[0] + 1 + studies(m, c.unit.province), way[1]))
    best: list[Commander] = []
    most = 0.0
    for land in lands if can else ():
        fight = open_field(m, team, land, meet, max(months, 1))
        chosen = choose(m, fight, [], [(c, away) for c, away, _ in can])
        gain = fight.gain(fight.aid([mage_strength.worth(m, c) for c in chosen])) - fight.gain(1)
        if chosen and gain > most:
            best, most = chosen, gain
    steps = {c.number: step for c, _, step in can}
    for c in best:
        if c.unit.province == meet:
            m.moved.add(c.number)
        else:
            supply(m, c)
            m.all([c], "move", to=steps[c.number])


def home(m: Month, go: Range, c: Commander) -> None:
    """To the nearest laboratory, also out of a siege."""
    here = c.unit.province
    steps = [here] if here in m.view.mine else [n for n in go.near([c]) if n in m.view.mine]
    if not steps:
        return
    ways = [(way[0], step if step != here else way[1]) for lab in m.view.mine if studies(m, lab) for step in steps if (way := go.paths(lab, [c]).get(step))]
    if ways:
        m.all([c], "move", to=min(ways)[1])


def supply(m: Month, c: Commander) -> None:
    """A few gems of each of his paths, if he stands in a laboratory."""
    if not studies(m, c.unit.province):
        return
    for path in m.f.levels(c):
        more = min(GEMS - m.f.carried(c).get(path, 0), m.f.gems.get(path, 0)) if path != "holy" else 0
        if more > 0:
            m.do({"do": "give gems", "who": c.number, "path": path, "gems": more}, quiet=True)


def prepare(m: Month, mages: list[Commander], team: list[Commander], to: int) -> None:
    """Their places, their gems, and a script for whoever would give himself up for the others."""
    ours, enemy = Counter(u.kind for c in team for u in situation.led(m.view, c)), facing(m, to) if mages else {}
    for i, c in enumerate(mages):
        supply(m, c)
        known, levels, steps = spells.for_battle(m.view, c), {p: n for p, n in m.f.levels(c).items() if n}, []
        if any(spell_worth.gives_himself_up(s) for s in known):
            steps = [s.number for s in spell_worth.script(known, levels, dict.fromkeys(levels, GEMS), enemy, ours)]
        m.do({"do": "battle place", "who": c.number, "order": "cast spells", "x": PLACE, "y": (i % 9 - 4) * 2},
             {"do": "battle script", "who": c.number, "steps": steps}, quiet=True)


def facing(m: Month, land: int) -> dict[int, float]:
    """The soldiers whom we expect there, by type. Nobody if no one has looked."""
    foe = win_chances.Foe.of(m, land)
    return {k: foe.units * share for k, share in foe.share.items()}
