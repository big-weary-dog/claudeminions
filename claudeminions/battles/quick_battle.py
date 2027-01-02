"""Who wins a fight between two armies, played through round by round in a thousandth of a second.

    ours = [troops(40, 30), troops(30, 20, x=14), chief(34)]        # heavy infantry, a wall of militia ahead of them, their commander
    theirs = [wild(22, 10), chief(34)]
    outlook(ours, theirs)                                           # Outlook(win=0.44, edge=-1.63, lost=0.50, rounds=13)

No dice are thrown: every round takes the average of what the dice would give. Soldiers walk up, shoot, use up their lances on whoever they
meet first, tire, lose heart and run, by the rules in docs/dominions/battle-rules.md. An army is beaten when three quarters of it are dead or gone, or
when its last commander is: nobody knows in which round he falls or runs, so every round takes its share of the chance. How brave a squad is says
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
LEAST = 0.25                    # an army with less than this of its health runs
ROUNDS = 40
ROUND_STEPS = 0.75              # squares in a round for each point of speed
LAST = 0.02                     # what an army keeps in the reckoning when nothing is left
WAIT = 2                        # rounds that "hold and attack" waits
TOUCH = 1.5                     # squares between two who can strike each other
FRONT = 2.5                     # whoever is no further behind the foremost than this stands in the front line
NOBODY = 0.02                   # fewer men than this are none: averages never quite reach zero
TOUCHED = 1e-6                  # fewer wounds than this are none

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
AMONG, BEHIND = 0.6, 0.3        # blows at a commander for each at one of his soldiers, if he fights among them and if he walks behind. Without those sent at him
PASSED = 2                      # rounds of blows before anybody gets round the soldiers to a commander behind them
CLOSE = 3.5                     # squares between him and the soldiers that arrows are meant for: about one in 60 strays to his square
ABOVE = 4                       # sizes that a mount has over its rider to take all but a third of the blows itself
CUT, PIERCED = 0.7, 0.41        # wounds from a blow, and from an arrow that comes down on somebody's square, against what is on paper


@dataclass(frozen=True)
class Tuning:
    """What could not be measured directly, fitted to how the health of both armies fell in those fights."""
    gap: float = 46.35          # squares between the two lines
    crowd: float = 0.03         # how much harder it is to parry for each attacker more
    tire: float = 0.04          # how fast armour tires
    test: float = 0.33          # how often a squad that lost men this round is tested
    around: float = 0.36        # how many of those on foot or horseback get past the line to whoever they were sent for
    over: float = 0.05          # the same for flyers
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
    dead: dict[int, float]      # the share of each type of the first army that dies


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
def _wounds(who: int, whom: int, press: float) -> tuple[tuple[tuple[int, float], ...], ...]:
    """What one soldier does to a commander in a round: for each sort of `Blows`, how many wounds of which size. One as large as his health costs
    him a life at once (`_nerve` knows whether he has one to spare). A blow can fall on his mount instead, the more so the larger it is, and does not hurt him then; an arrow hardly ever does."""
    k = game_tables.kind(whom)
    his = math.exp((k.size - k.rides.size) / ABOVE) if k.rides else 1.0
    wounds, harm, deaths = ([sum(x) for x in zip(*(matchups._blows(a, whom, matchups.WEIGHTS.both, press, count) for a in _halves(who) + _crew(who)))]
                            for count in ("wounds", "harm", "deaths"))
    out = []
    for some, taken, dead, falls in zip(wounds, harm, deaths, Blows(his, his, 1.0, 1.0, his)):
        lesser, sizes = some - dead, [(k.health, dead * falls)]
        if lesser > 0:
            size = (taken - dead * k.health) / lesser                   # on average, so it lies between two whole numbers
            low = math.floor(size)
            sizes += [(low, lesser * falls * (low + 1 - size)), (low + 1, lesser * falls * (size - low))]
        out.append(tuple((size, number) for size, number in sizes if number > 0))
    return tuple(out)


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
    room = foes / THICK
    return room / (room + 2 * math.pi * _stray(precision, squares) ** 2)


def _stray(precision: float, squares: float) -> float:
    near, far, aim = SPREAD
    return max(0.4, near + far * squares - aim * (precision - 10))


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
    return Facts(health=sum(h.endures for h in halves), size=max(h.size for h in halves), pace=k.pace * ROUND_STEPS,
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
    return [_Squad(g, brave[g.kind, g.chief], defending and not ground.nation, defending) for g in side if g.count > 0]


class _Squad:
    """A group as the fight goes on."""
    __slots__ = ("kind", "count", "order", "target", "chief", "health", "size", "pace", "burden", "flies", "volleys", "aboard", "calm", "passes",
                 "courage", "alive", "stay", "fresh", "tired", "at", "whole", "men", "leads", "rests", "struck", "wounds")

    def __init__(self, g: Group, courage: float, wild: bool = False, defending: bool = False):
        f = _facts(g.kind)
        self.kind, self.count, self.order, self.target, self.chief = g.kind, g.count, g.order, g.target, g.chief
        self.health, self.size, self.pace, self.burden, self.flies = f.health, f.size, f.pace, f.burden, f.flies
        self.volleys, self.aboard, self.calm, self.passes = f.volleys, f.aboard, f.calm, f.passes
        self.courage = courage + f.fury
        self.alive = self.stay = self.fresh = 1.0                       # shares: not dead, not running, lance unused
        self.at, self.tired = float(g.x), 0.0
        self.whole = self.count * self.health
        casts = bool(game_tables.kind(g.kind).magic)
        self.leads = wild and not casts                                 # a commander who fights among his soldiers, wherever most of them are
        self.rests = defending and casts                                # and one who casts from where he stood at the start
        self.struck = 0                                                 # rounds in which it struck somebody
        self.wounds: dict[int, float] = {}                              # how many wounds of each size a commander got so far, on average
        self.men = self.count * self.alive * self.stay                  # asked for much more often than it changes: see `thin`

    def thin(self) -> None:
        """Count the men again, after some died or ran."""
        self.men = self.count * self.alive * self.stay


class _Foes:
    """What everybody asks about the other side in a round. Nobody there walks or falls before the round is over, so it is the same for all."""
    __slots__ = ("there", "chiefs", "men", "line", "in_line", "front", "near", "room", "farthest")

    def __init__(self, side: list[_Squad]):
        self.there = [f for f in side if f.men > NOBODY]
        self.chiefs = [f for f in self.there if f.chief]
        self.men = sum([f.men for f in side])
        soldiers = [f for f in self.there if not f.chief]
        self.in_line = sum([f.men for f in soldiers])
        self.front = max([f.at for f in soldiers], default=0.0)
        self.line = soldiers or self.there
        foremost = max([f.at for f in self.line], default=0.0)
        self.near = [f for f in self.line if f.at > foremost - FRONT]
        self.room = sum([f.men * f.size for f in self.near]) or 1.0
        self.farthest = max([f.at for f in self.there], default=0.0)


def _strikers(us: list[_Squad], them: _Foes) -> float:
    """What share of those at the enemy get a blow in."""
    many, foes = sum(s.men for s in us if s.volleys <= 0 and not s.chief), them.men
    x, y, z = CROWDED
    return min(1.0, x * max(1, many) ** y * max(1, foes) ** z)


def _step(s: _Squad, room: float, now: int) -> float:
    """How far it goes this round towards somebody *room* squares away. Flyers are there in the second round."""
    return room - 1 if s.flies and now else min(room - 1, s.pace)


def _reaches(s: _Squad, room: float, now: int) -> bool:
    """Whether it gets to strike somebody *room* squares away this round."""
    return room <= TOUCH or room - _step(s, room, now) <= TOUCH


def _aims(s: _Squad, foes: _Foes, t: Tuning) -> list[tuple[_Squad, float]]:
    """Whom it goes for this round, and with what share of its strength: some get past the line, the others meet who stands nearest."""
    there = foes.there
    if not there:
        return []
    out, rest = [], 1.0
    wish = [] if s.target == "closest" else foes.chiefs if s.target == "commanders" else [f for f in there if f.volleys] if s.target == "archers" else foes.line
    if wish:
        prize = min(wish, key=lambda f: f.at)                           # the one furthest back
        past = 1.0 if len(there) == 1 else t.over if s.flies else t.around
        out.append((prize, past))
        rest -= past
    if rest > 0:
        out += [(f, rest * f.men * f.size / foes.room) for f in foes.near]
    return out


def _round(now: int, us: list[_Squad], them: list[_Squad], t: Tuning, gap: float, hits: dict[int, float]) -> None:
    """What *us* does to *them* in one round. Damage goes into *hits*, by squad."""
    foes = _Foes(them)
    goals = [_aims(s, foes, t) if s.men >= NOBODY else [] for s in us]
    busy = _strikers([s for s, aims in zip(us, goals) if any([_reaches(s, gap - s.at - f.at, now) for f, _ in aims])], foes)
    for s, aims in zip(us, goals):
        if not aims:
            continue
        met = any([gap - s.at - f.at <= TOUCH for f, _ in aims])
        if s.order == "stay":                                           # a commander only strikes who comes to him
            _fight(now, s, [(f, part) for f, part in aims if gap - s.at - f.at <= TOUCH], foes, t, gap, busy, hits)
        elif s.order == "fire" and s.volleys > 0 and not met:
            _shoot(s, aims, foes, t, gap, hits)
        elif not s.order.startswith("hold") or now >= WAIT or met:
            if s.aboard > 0:
                _loose(s, aims, foes, t, gap, hits)
            _fight(now, s, aims, foes, t, gap, busy, hits)


def _shoot(s: _Squad, aims: list[tuple[_Squad, float]], them: _Foes, t: Tuning, gap: float, hits: dict[int, float]) -> None:
    """One volley, or a walk until the nearest of them are in range."""
    precision, reach = _bow(s.kind)
    short = min(gap - s.at - f.at for f, _ in aims) - reach
    if short > 0:
        s.at += min(short, s.pace)
        return
    s.volleys -= 1
    _arrows(s, aims, them, precision, t, gap, hits)


def _loose(s: _Squad, aims: list[tuple[_Squad, float]], them: _Foes, t: Tuning, gap: float, hits: dict[int, float]) -> None:
    """What the crew of a beast shoots while it walks or tramples."""
    precision, reach = _bow(_crew(s.kind)[0])
    near = [(f, part) for f, part in aims if gap - s.at - f.at <= reach]
    s.aboard -= bool(near)
    _arrows(s, near, them, precision, t, gap, hits)


def _arrows(s: _Squad, aims: list[tuple[_Squad, float]], them: _Foes, precision: float, t: Tuning, gap: float, hits: dict[int, float]) -> None:
    """One volley comes down. An arrow meant for the soldiers can stray as far as the commander behind them."""
    for f, part in aims:
        far, shots = max(0, gap - s.at - f.at), part * s.men
        if not f.chief:
            hits[id(f)] = hits.get(id(f), 0) + shots * t.arrow * landing(precision, far, f.men) * _strikes(s.kind, f.kind, 0).shot
        for c in them.chiefs:
            wide = 2 * _stray(precision, far) ** 2
            _wound(c, shots * c.count * math.exp(-(f.at - c.at) ** 2 / wide) / (math.pi * wide), _wounds(s.kind, c.kind, 0), Blows(0, 0, 0, PIERCED, 0))


def _wound(c: _Squad, number: float, each: tuple[tuple[tuple[int, float], ...], ...], counts: Blows) -> None:
    """So many blows, arrows and the like at commanders of one type, shared among them. *counts* weighs the sorts."""
    for sizes, weight in zip(each, counts):
        if weight:
            for size, wounds in sizes:
                c.wounds[size] = c.wounds.get(size, 0) + number / c.count * weight * wounds


def _at_chiefs(s: _Squad, crew: float, them: _Foes, busy: float) -> None:
    """Blows that fall on commanders, from a *crew* of so many who strike at their soldiers, and how those who trample walk over them."""
    for c in them.chiefs:
        often = AMONG if c.leads and c.at > them.front - FRONT else BEHIND * (s.struck >= PASSED)
        if often:
            _wound(c, crew * often * c.count / (them.in_line + often * c.count), _wounds(s.kind, c.kind, 0), Blows(CUT, s.fresh * CUT, 0, 0, TREAD / busy))


def _fight(now: int, s: _Squad, aims: list[tuple[_Squad, float]], them: _Foes, t: Tuning, gap: float, busy: float, hits: dict[int, float]) -> None:
    """Walk up to them, and strike those within reach. *busy* is the share that gets a blow in."""
    men, met, at, at_soldiers = s.men, False, s.at, 0.0
    for f, part in aims:
        room = gap - s.at - f.at
        if s.order != "stay" and room > TOUCH:
            step = _step(s, room, now)
            if f.at + FRONT > them.farthest:
                at = max(at, s.at + step)
            if not _reaches(s, room, now):
                continue
        met = True
        crew = min(part * men * busy * (PASSING if f.passes else 1), MOST * f.men)
        press = t.crowd * min(6, crew / max(0.5, f.men)) + (f.tired / 10 - s.tired / 20)
        if f.chief:
            _wound(f, crew, _wounds(s.kind, f.kind, round(press)), Blows(CUT, s.fresh * CUT, 0, 0, TREAD / busy))
            continue
        at_soldiers += part * men * busy
        blow = _strikes(s.kind, f.kind, round(press))
        once = LANCE * blow.lance + t.arrow * landing(_bow(s.kind)[0], THROWN, f.men) * blow.thrown
        hits[id(f)] = hits.get(id(f), 0) + (crew * (STRIKE * blow.melee + s.fresh * once) + part * men * TREAD * blow.trod)
    s.at = at
    if met:
        if not s.chief and at_soldiers:
            _at_chiefs(s, at_soldiers, them, busy)
        s.struck += 1
        s.fresh = 0.0
        s.tired = min(90, s.tired + t.tire * s.burden)


def _spirits(side: list[_Squad], half: bool, hits: dict[int, float], t: Tuning) -> None:
    """Take the losses of the round, and see who runs. With *half* of the army gone, everybody is tested in every round."""
    line = [s for s in side if not s.chief and s.men > NOBODY]
    front = max((s.at for s in line), default=None)
    walk = [s for s in line if s.order != "fire"] or line
    middle = sum(s.at * s.men for s in walk) / sum(s.men for s in walk) if line else 0.0
    for s in side:
        if s.chief:
            _nerve(s, half)
            goal = middle if s.leads else front - CLOSE if line else s.at
            if line and not s.rests and s.at < goal:
                s.at = min(goal, s.at + s.pace)
            continue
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
        tested = 1.0 if half else tested
        if tested > 0:
            s.stay *= 1 - tested * matchups._chance(round(HARD - s.courage - CHEER * s.alive, 1))
            s.thin()


def _nerve(c: _Squad, half: bool) -> None:
    """The chance that a commander still leads. Every wound can be his last, and those that are not put his courage to the test: `alive` is the
    chance that all of them together are less than his health, twice over if he stands up again, and that he stood each test. With *half* of his
    army gone he is tested in every round besides: `stay`."""
    fails = 0.0 if c.calm else matchups._chance(round(HARD - c.courage - CHEER, 1))
    if half:
        c.stay *= 1 - fails
    many = sum(c.wounds.values())
    if many > TOUCHED:
        k, stands = game_tables.kind(c.kind), 1 - fails
        health = k.health
        sizes = [(size, size * wounds * stands) for size, wounds in c.wounds.items() if 0 < size <= health]
        taken = [math.exp(c.wounds.get(0, 0) * stands - many)]          # the chance that he stands with none of his health gone, with 1 gone, and so on
        for so_far in range(1, 2 * health if k.stands_up else health):  # Panjer's rule for the sum of a random number of wounds
            taken.append(sum(w * taken[so_far - size] for size, w in sizes if size <= so_far) / so_far)
        c.alive = sum(taken)
    c.thin()


def _left(side: list[_Squad], whole: float) -> tuple[float, float]:
    """The share of an army that still stands, and the chance that somebody still leads it. One that came without leaders needs none."""
    share = sum(s.whole * s.alive * s.stay for s in side) / whole
    chiefs = [s for s in side if s.chief]
    return share, 1 - math.prod((1 - s.alive * s.stay) ** s.count for s in chiefs) if chiefs else 1.0


def play(ours: Force, theirs: Force, t: Tuning = TUNING, tale: list | None = None, ground: Ground = GROUND,
         dead_of: dict[int, float] | None = None) -> tuple[float, float, int]:
    """Fight it out: (edge, share of our gold that died, rounds). What stands on both sides after each round goes into *tale*, and the share
    of each of our types that died into *dead_of*.

    Whoever loses the last leader first is beaten there and then. How likely that is adds up round by round; otherwise the soldiers decide."""
    us, them = _squads(ours, ground), _squads(theirs, ground, True)
    if not us or not them:
        return (math.log(1 / LAST) * (bool(us) - bool(them)), float(not us), 0)
    our_whole, their_whole = sum(s.whole for s in us), sum(s.whole for s in them)
    price = [(s, s.count * game_tables.gold(s.kind)) for s in us if not s.chief] or [(us[0], 1)]
    gold = max(1e-9, sum(p for _, p in price))
    ours_left = theirs_left = ours_led = theirs_led = open_still = 1.0
    edge = lost = 0.0
    dead_of = {} if dead_of is None else dead_of
    for now in range(ROUNDS):
        hits: dict[int, float] = {}
        _round(now, them, us, t, t.gap, hits)                           # the defenders act first
        _round(now, us, them, t, t.gap, hits)
        _spirits(us, ours_left < 0.5, hits, t)
        _spirits(them, theirs_left < 0.5, hits, t)
        led = ours_led, theirs_led
        (ours_left, ours_led), (theirs_left, theirs_led) = _left(us, our_whole), _left(them, their_whole)
        if tale is not None:
            tale.append((ours_left, theirs_left))
        dead = sum(p * (1 - s.alive) for s, p in price) / gold
        keep, held = ours_led / max(1e-9, led[0]), theirs_led / max(1e-9, led[1])
        edge += open_still * (keep - held) * math.log(1 / LAST)         # they lost their last leader in this round, or we did
        lost += open_still * (1 - keep * held) * dead
        for s, _ in price:
            dead_of[s.kind] = dead_of.get(s.kind, 0.0) + open_still * (1 - keep * held) * (1 - s.alive)
        open_still *= keep * held
        if min(ours_left, theirs_left) < LEAST or open_still < LAST:
            break
    edge += open_still * math.log(max(LAST, ours_left) / max(LAST, theirs_left))
    for s, _ in price:
        dead_of[s.kind] += open_still * (1 - s.alive)
    return edge, lost + open_still * dead, now + 1


@lru_cache(20_000)
def _outlook(ours: tuple[Group, ...], theirs: tuple[Group, ...], t: Tuning, ground: Ground) -> Outlook:
    dead: dict[int, float] = {}
    edge, lost, rounds = play(ours, theirs, t, ground=ground, dead_of=dead)
    return Outlook(1 / (1 + math.exp(-(t.favour + t.steep * edge))), edge, lost, rounds, dead)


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
