"""Who wins a fight between two armies, played through round by round in a thousandth of a second.

    ours = [troops(40, 30), troops(30, 20, x=14), chief(34)]        # heavy infantry, a wall of militia ahead of them, their commander
    theirs = [wild(22, 10), chief(34)]
    outlook(ours, theirs)                                           # Outlook(win=0.44, edge=-1.63, lost=0.50, rounds=13)

No dice are thrown: every round takes the average of what the dice would give. Soldiers walk up, shoot, use up their lances on whoever they
meet first, tire, lose heart and run, by the rules in docs/dominions/battle-rules.md. An army is beaten when three quarters of it are dead or gone, or
when no commander is left. How brave a squad is says
squad_morale.py. The few numbers in `Tuning` were fitted to staged fights. Mages are left out.
"""
from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from functools import lru_cache
from typing import NamedTuple

from ..dominions import game_tables
from . import matchups, squad_morale, unit_roles

HARD = 14                       # what courage has to beat, dice on both sides
CHEER = 5                       # what a whole squad adds to its courage, less as it shrinks
FURY = 4                        # what berserkers have on top: the wounded among them do not run
SHAKEN = 0.2                    # a squad is tested once this share of it is gone
LEAST = 0.25                    # an army with less than this of its health runs, and so does one that has probably lost its last leader
ROUNDS = 40
ROUND_STEPS = 0.75              # squares in a round for each point of speed
LAST = 0.02                     # what an army keeps in the reckoning when nothing is left
WAIT = 2                        # rounds that "hold and attack" waits
TOUCH = 1.5                     # squares between two who can strike each other
FRONT = 2.5                     # whoever is no further behind the foremost than this stands in the front line
NOBODY = 0.02                   # fewer men than this are none: averages never quite reach zero

# Measured on the logs of staged fights, blow by blow
STRIKE = 0.70                   # damage of a blow, against what the dice and armour say on paper
LANCE = 1.43                    # the same for a lance
SPREAD = (0.9, 0.08, 0.05)      # squares an arrow strays: at no distance, more for each square of it, less for each point of precision over 10
THICK = 3                       # soldiers to a square where arrows come down
THROWN = 3                      # squares a javelin flies in the charge
TREAD = 0.7                     # how many a trampler walks over in a round
CROWDED = (0.68, -0.19, 0.10)   # the share of those at the enemy who strike in a round, fewer in a big army: x * ours ** y * theirs ** z
PASSING = 0.62                  # riders and beasts are struck at less: not so in the logs, but who wins says so
MOST = 4                        # blows that can fall on one man in a round


@dataclass(frozen=True)
class Tuning:
    """What could not be measured directly, fitted to how the health of both armies fell in those fights."""
    gap: float = 46.35          # squares between the two lines
    crowd: float = 0.03         # how much harder it is to parry for each attacker more
    tire: float = 0.04          # how fast armour tires
    test: float = 0.33          # how often a squad that lost men this round is tested
    around: float = 0.36        # how many of those on foot or horseback get past the line to whoever they were sent for
    over: float = 0.05          # the same for flyers
    lead: float = 2.13          # commanders it takes to be sure that somebody still leads
    arrow: float = 0.95         # damage of an arrow that comes down on somebody, against what is on paper
    favour: float = 0.91        # how much the first army, the attacker, is favoured when both would have as much left
    steep: float = 0.72         # how fast its chances grow with what it would have left


TUNING = Tuning()


class Group(NamedTuple):
    """Soldiers of one type with the same orders."""
    kind: int
    count: float
    x: int = 0                  # how far ahead they stand
    order: str = "attack"
    target: str = "closest"
    chief: bool = False


Force = Sequence[Group]


class Ground(NamedTuple):
    """Where the fight is. Terrain is not in here, because nobody has measured yet what it does."""
    nation: bool = False        # the land of another nation, and not of independents
    dominion: int = 1           # 1 our god's, as usual where a bot attacks, 0 nobody's, -1 another god's
    holders: bool = False       # that other god is the one of the nation that holds the land, and not a third


GROUND = Ground()


@dataclass(frozen=True)
class Outlook:
    win: float                  # the chance that the first army wins
    edge: float                 # what is left of the first army against the second, as a logarithm: 0 is as much of both
    lost: float                 # the share of the first army's gold that dies
    rounds: int


def troops(kind: int, count: float, x: int = 0, order: str = "attack", target: str = "closest") -> Group:
    return Group(kind, count, x, order, target)


def wild(kind: int, count: float) -> Group:
    """Independents stand their shooters behind and send everybody else ahead."""
    return Group(kind, count, -3, "fire") if matchups.shoots(kind) else Group(kind, count)


def chief(kind: int, count: float = 1) -> Group:
    return Group(kind, count, -10, "stay", chief=True)


def drawn(men: dict[int, float], chiefs: dict[int, int]) -> list[Group]:
    """An army of ours with the orders that its commanders would give."""
    whole, out = sum(men.values()), []
    for kind, n in sorted(men.items()):
        part = unit_roles.role(kind)
        if n < unit_roles.FEWEST.get(part, 0) and n < whole and part != "shoot":
            part = "line"
        o = unit_roles.ORDERS[part]
        out.append(Group(kind, n, o.x, "attack" if part == "fly" else o.order, o.target))
    return out + [chief(k, n) for k, n in sorted(chiefs.items())]


def men(army: Force) -> float:
    """How many soldiers that is: everybody on a mammoth's back, but no beasts and no leaders."""
    return sum(g.count * (1 + len(_crew(g.kind))) for g in army if not g.chief)


class Blows(NamedTuple):
    """Health that one soldier takes from another in a round."""
    melee: float
    lance: float
    thrown: float
    shot: float
    trod: float


@lru_cache(None)
def _strikes(who: int, whom: int, press: float) -> Blows:
    """What one soldier of a type does to one of another, horses and all: `matchups._blows` for both halves of a rider."""
    ours, theirs = _halves(who) + _crew(who), _halves(whom)
    out = [0.0] * 5
    for a in ours:
        for b in theirs:
            for i, x in enumerate(matchups._blows(a, b, matchups.WEIGHTS.both, press)):
                out[i] += x / len(theirs)
    return Blows(*out)


@lru_cache(None)
def _halves(kind: int) -> tuple[int, ...]:
    mount = game_tables.kind(kind).rides
    return (kind, mount.number) if mount else (kind,)


@lru_cache(None)
def _crew(kind: int) -> tuple[int, ...]:
    """The others on a beast's back. They strike as the rider does and shoot on the way. Counting their health as well made no forecast better."""
    return tuple(k.number for k in game_tables.kind(kind).crew)


@lru_cache(None)
def _bow(kind: int) -> tuple[int, int]:
    """How precise its shots are, and how far they fly."""
    k = game_tables.kind(kind)
    return max(((k.precision + a.attack, a.reach) for a in k.arsenal if a.far), key=lambda x: x[1], default=(10, 0))


def landing(precision: float, squares: float, foes: float) -> float:
    """What share of arrows come down on somebody. Measured on 14,595 shots: about half of them close by, one in five from afar."""
    near, far, aim = SPREAD
    stray = max(0.4, near + far * squares - aim * (precision - 10))
    room = foes / THICK
    return room / (room + 2 * math.pi * stray ** 2)


class Facts(NamedTuple):
    health: float
    size: int
    pace: float                 # squares in a round
    fury: int
    burden: float
    flies: bool
    volleys: int
    aboard: int                 # volleys of those who shoot from a beast's back
    calm: bool                  # never runs
    passes: bool                # rides or tramples, and is struck at less


@lru_cache(None)
def _facts(kind: int) -> Facts:
    k = game_tables.kind(kind)
    halves = [game_tables.kind(n) for n in _halves(kind)]
    many = len(halves)
    aboard = max((a.shots for n in _crew(kind) for a in game_tables.kind(n).arsenal if a.far and a.shots > 3), default=0)
    return Facts(health=sum(h.health for h in halves), size=max(h.size for h in halves), pace=k.pace * ROUND_STEPS,
                 fury=FURY * (k.abilities.get("berserk", 0) > 0), burden=sum(h.burden for h in halves) / many + 2, flies=any(h.flies for h in halves),
                 volleys=sum(a.shots for a in k.arsenal if a.far and a.shots > 3), aboard=aboard, calm=k.morale >= 30,
                 passes=many > 1 or any(h.tramples for h in halves))


LEADER = 34                     # an ordinary Commander, who leads 50, for soldiers who come without anybody


def morale(side: Force, ground: Ground = GROUND, defending: bool = False) -> dict[tuple[int, bool], float]:
    """The morale of each type, and of each type of commander: {(type, whether a commander): M}. Our captains have an equal share of every type,
    drawn up as decisions/formations.py does it. Independents stand one squad to a type, shared out among their chiefs."""
    men, chiefs = {}, {}
    for g in side:
        if g.count > 0:
            lot = chiefs if g.chief else men
            lot[g.kind] = lot.get(g.kind, 0) + g.count
    return _morale(tuple(men.items()), tuple(chiefs.items()), ground, defending)


@lru_cache(20_000)
def _morale(men: tuple, chiefs: tuple, ground: Ground, defending: bool) -> dict[tuple[int, bool], float]:
    here = ground.dominion
    if defending:                                                           # what another god's dominion does to independents nobody has measured
        here = 1 + (1 if ground.holders else -abs(ground.dominion) if ground.nation else -max(0, ground.dominion))
    leaders = chiefs or ((LEADER, 1),)
    heads = sum(n for _, n in leaders)
    out = {(k, True): squad_morale.alone(k, here) for k, _ in chiefs}
    if defending and not ground.nation:
        each, more = divmod(len(men), max(1, round(heads)))
        split = [(each, max(1, round(heads)) - more), (each + 1, more)]     # so many squads, and how many chiefs have them
        lots = [({k: n}, squads, squads * many / len(men)) for k, n in men for squads, many in split if squads and many]
    else:
        parts = [kinds for kinds in unit_roles.parts({k: n / heads for k, n in men}).values() if kinds]
        lots = [(kinds, len(parts), 1.0) for kinds in parts]
    for kinds, squads, weight in lots:
        m = sum(n * squad_morale.morale(kinds, k, squads, garrison=defending and not ground.nation, ground=here) for k, n in leaders) / heads
        for k in kinds:
            out[k, False] = out.get((k, False), 0) + weight * m
    return out


def _squads(side: Force, ground: Ground, defending: bool = False) -> list[_Squad]:
    brave = morale(side, ground, defending)
    return [_Squad(g, brave[g.kind, g.chief]) for g in side if g.count > 0]


class _Squad:
    """A group as the fight goes on."""
    __slots__ = ("kind", "count", "order", "target", "chief", "health", "size", "pace", "burden", "flies", "volleys", "aboard", "calm", "passes",
                 "courage", "alive", "stay", "fresh", "tired", "at", "whole", "men")

    def __init__(self, g: Group, courage: float):
        f = _facts(g.kind)
        self.kind, self.count, self.order, self.target, self.chief = g.kind, g.count, g.order, g.target, g.chief
        self.health, self.size, self.pace, self.burden, self.flies = f.health, f.size, f.pace, f.burden, f.flies
        self.volleys, self.aboard, self.calm, self.passes = f.volleys, f.aboard, f.calm, f.passes
        self.courage = courage + f.fury
        self.alive = self.stay = self.fresh = 1.0                       # shares: not dead, not running, lance unused
        self.at, self.tired = float(g.x), 0.0
        self.whole = self.count * self.health
        self.men = self.count * self.alive * self.stay                  # asked for much more often than it changes: see `thin`

    def thin(self) -> None:
        """Count the men again, after some died or ran."""
        self.men = self.count * self.alive * self.stay


def _strikers(us: list[_Squad], them: list[_Squad]) -> float:
    """What share of those at the enemy get a blow in."""
    many, foes = sum(s.men for s in us if s.volleys <= 0 and not s.chief), sum(f.men for f in them)
    x, y, z = CROWDED
    return min(1.0, x * max(1, many) ** y * max(1, foes) ** z)


def _step(s: _Squad, room: float, now: int) -> float:
    """How far it goes this round towards somebody *room* squares away. Flyers are there in the second round."""
    return room - 1 if s.flies and now else min(room - 1, s.pace)


def _reaches(s: _Squad, room: float, now: int) -> bool:
    """Whether it gets to strike somebody *room* squares away this round."""
    return room <= TOUCH or room - _step(s, room, now) <= TOUCH


def _aims(s: _Squad, foes: list[_Squad], t: Tuning) -> list[tuple[_Squad, float]]:
    """Whom it goes for this round, and with what share of its strength: some get past the line, the others meet who stands nearest."""
    there = [f for f in foes if f.men > NOBODY]
    if not there:
        return []
    out, rest = [], 1.0
    wish = {"closest": [], "commanders": [f for f in there if f.chief], "archers": [f for f in there if f.volleys]}.get(s.target, there)
    if wish:
        prize = min(wish, key=lambda f: f.at)                           # the one furthest back
        past = 1.0 if len(there) == 1 else t.over if s.flies else t.around
        out.append((prize, past))
        rest -= past
    if rest > 0:
        foremost = max(f.at for f in there)
        near = [f for f in there if f.at > foremost - FRONT]
        room = sum(f.men * f.size for f in near) or 1.0
        out += [(f, rest * f.men * f.size / room) for f in near]
    return out


def _round(now: int, us: list[_Squad], them: list[_Squad], t: Tuning, gap: float, hits: dict[int, float]) -> None:
    """What *us* does to *them* in one round. Damage goes into *hits*, by squad."""
    goals = [_aims(s, them, t) if s.men >= NOBODY else [] for s in us]
    busy = _strikers([s for s, aims in zip(us, goals) if any(_reaches(s, gap - s.at - f.at, now) for f, _ in aims)], them)
    for s, aims in zip(us, goals):
        met = any(gap - s.at - f.at <= TOUCH for f, _ in aims)
        if not aims:
            continue
        if s.order == "stay":                                           # a commander only strikes who comes to him
            _fight(now, s, [(f, part) for f, part in aims if gap - s.at - f.at <= TOUCH], them, t, gap, busy, hits)
        elif s.order == "fire" and s.volleys > 0 and not met:
            _shoot(s, aims, t, gap, hits)
        elif not s.order.startswith("hold") or now >= WAIT or met:
            if s.aboard > 0:
                _loose(s, aims, t, gap, hits)
            _fight(now, s, aims, them, t, gap, busy, hits)


def _shoot(s: _Squad, aims: list[tuple[_Squad, float]], t: Tuning, gap: float, hits: dict[int, float]) -> None:
    """One volley, or a walk until the nearest of them are in range."""
    precision, reach = _bow(s.kind)
    short = min(gap - s.at - f.at for f, _ in aims) - reach
    if short > 0:
        s.at += min(short, s.pace)
        return
    s.volleys -= 1
    for f, part in aims:
        force = landing(precision, gap - s.at - f.at, f.men) * _strikes(s.kind, f.kind, 0).shot
        hits[id(f)] = hits.get(id(f), 0) + part * s.men * t.arrow * force


def _loose(s: _Squad, aims: list[tuple[_Squad, float]], t: Tuning, gap: float, hits: dict[int, float]) -> None:
    """What the crew of a beast shoots while it walks or tramples."""
    precision, reach = _bow(_crew(s.kind)[0])
    near = [(f, part) for f, part in aims if gap - s.at - f.at <= reach]
    s.aboard -= bool(near)
    for f, part in near:
        force = landing(precision, max(0, gap - s.at - f.at), f.men) * _strikes(s.kind, f.kind, 0).shot
        hits[id(f)] = hits.get(id(f), 0) + part * s.men * t.arrow * force


def _fight(now: int, s: _Squad, aims: list[tuple[_Squad, float]], them: list[_Squad], t: Tuning, gap: float, busy: float, hits: dict[int, float]) -> None:
    """Walk up to them, and strike those within reach. *busy* is the share that gets a blow in."""
    men, met, at = s.men, False, s.at
    for f, part in aims:
        room = gap - s.at - f.at
        if s.order != "stay" and room > TOUCH:
            step = _step(s, room, now)
            if f.at + FRONT > max(x.at for x in them if x.men > NOBODY):
                at = max(at, s.at + step)
            if not _reaches(s, room, now):
                continue
        met = True
        crew = min(part * men * busy * (PASSING if f.passes else 1), MOST * f.men)
        press = t.crowd * min(6, crew / max(0.5, f.men)) + (f.tired / 10 - s.tired / 20)
        blow = _strikes(s.kind, f.kind, round(press))
        once = LANCE * blow.lance + t.arrow * landing(_bow(s.kind)[0], THROWN, f.men) * blow.thrown
        hits[id(f)] = hits.get(id(f), 0) + (crew * (STRIKE * blow.melee + s.fresh * once) + part * men * TREAD * blow.trod)
    s.at = at
    if met:
        s.fresh = 0.0
        s.tired = min(90, s.tired + t.tire * s.burden)


def _spirits(side: list[_Squad], half: bool, hits: dict[int, float], t: Tuning) -> None:
    """Take the losses of the round, and see who runs. With *half* of the army gone, everybody is tested."""
    for s in side:
        hit = hits.get(id(s), 0) / max(1e-9, s.whole * s.stay)
        if hit <= 0 and not half:
            continue
        died = min(s.alive, hit)
        s.alive -= died
        s.thin()
        if s.calm or s.alive <= 0:
            continue
        tested = min(1.0, died * s.count)                               # how likely it is that somebody fell
        if s.count * s.alive > 1.5:                                     # one man alone is tested whenever he is hit
            gone = 1 - s.alive                                          # each squad counts its own dead, not the squads that ran
            tested = tested * max(0.0, min(1.0, (gone - SHAKEN + 0.05) / 0.1)) * t.test
        if half:
            tested = max(tested, t.test)
        if tested > 0:
            s.stay *= 1 - tested * matchups._chance(round(HARD - s.courage - CHEER * s.alive, 1))
            s.thin()


def _left(side: list[_Squad], whole: float, t: Tuning) -> tuple[float, float]:
    """The share of an army that still stands, and the chance that somebody still leads it. One that came without leaders needs none."""
    share = sum(s.whole * s.alive * s.stay for s in side) / whole
    chiefs = [s.men for s in side if s.chief]
    return share, min(1.0, sum(chiefs) / t.lead) if chiefs else 1.0


def play(ours: Force, theirs: Force, t: Tuning = TUNING, tale: list | None = None, ground: Ground = GROUND) -> tuple[float, float, int]:
    """Fight it out: (edge, share of our gold that died, rounds). What stands on both sides after each round goes into *tale*."""
    us, them = _squads(ours, ground), _squads(theirs, ground, True)
    if not us or not them:
        return (math.log(1 / LAST) * (bool(us) - bool(them)), float(not us), 0)
    our_whole, their_whole = sum(s.whole for s in us), sum(s.whole for s in them)
    ours_left = theirs_left = 1.0
    for now in range(ROUNDS):
        hits: dict[int, float] = {}
        _round(now, them, us, t, t.gap, hits)                           # the defenders act first
        _round(now, us, them, t, t.gap, hits)
        _spirits(us, ours_left < 0.5, hits, t)
        _spirits(them, theirs_left < 0.5, hits, t)
        (ours_left, ours_led), (theirs_left, theirs_led) = _left(us, our_whole, t), _left(them, their_whole, t)
        if tale is not None:
            tale.append((ours_left, theirs_left))
        if min(ours_left, theirs_left, ours_led, theirs_led) < LEAST:
            break
    edge = math.log(max(LAST, ours_left * ours_led) / max(LAST, theirs_left * theirs_led))
    price = [(s.count * game_tables.gold(s.kind), s.alive) for s in us if not s.chief] or [(1, us[0].alive)]
    lost = 1 - sum(p * alive for p, alive in price) / max(1e-9, sum(p for p, _ in price))
    return edge, lost, now + 1


@lru_cache(20_000)
def _outlook(ours: tuple[Group, ...], theirs: tuple[Group, ...], t: Tuning, ground: Ground) -> Outlook:
    edge, lost, rounds = play(ours, theirs, t, ground=ground)
    return Outlook(1 / (1 + math.exp(-(t.favour + t.steep * edge))), edge, lost, rounds)


def outlook(ours: Force, theirs: Force, t: Tuning = TUNING, ground: Ground = GROUND) -> Outlook:
    """How the first army, the attacker, would fare. The answers are kept: a bot asks for the same fight from several places."""
    return _outlook(tuple(ours), tuple(theirs), t, ground)


class Blend(NamedTuple):
    """How adding up and playing through become one number, in logarithms. scripts/learn_unit_lessons.py fits it to recorded attacks."""
    added: float = 0.72         # times the odds from adding up
    edge: float = 0.182          # and times the edge from playing through
    shift: float = -0.22


BLEND = Blend()


def blended(odds: float, edge: float, share: float = 1.0, by: Blend = BLEND) -> float:
    """Odds from adding up both armies' worth, corrected by how the fight plays out. *share* is how much of the correction to take.

    In recorded attacks and in staged fights the two together foretold a little better than either alone."""
    return odds * (odds ** (by.added - 1) * math.exp(by.edge * edge + by.shift)) ** share if odds > 0 else 0.0
