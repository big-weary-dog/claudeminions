"""Who wins a fight between two armies, played through round by round in a thousandth of a second.

    ours = [troops(40, 30), troops(30, 20, x=14), chief(34)]        # heavy infantry, a wall of militia ahead of them, their commander
    theirs = [wild(22, 10), chief(34)]
    outlook(ours, theirs)                                           # Outlook(win=0.83, lost=0.21, ...)

No dice are thrown: every round takes the average of what the dice would give. Soldiers walk up, shoot, use up their lances on whoever they
meet first, tire, lose heart and run, by the rules in docs/BATTLE_RULES.md. An army is beaten when three quarters of it are dead or gone, or
when no commander is left. The few numbers in `Tuning` were fitted to staged fights. Mages are left out.
"""
from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from functools import lru_cache
from typing import NamedTuple

from . import gamedata, lineup, matchup

HARD = 14                       # what courage has to beat, dice on both sides
CHEER = 5                       # what a whole squad adds to its courage, less as it shrinks
SHAKEN = 0.2                    # a squad is tested once this share of it is gone
LEAST = 0.25                    # an army with less health than this runs
ROUNDS = 40
ROUND_STEPS = 0.75              # squares in a round for each point of speed
LAST = 0.02                     # what an army keeps in the reckoning when nothing is left
WAIT = 2                        # rounds that "hold and attack" waits


# Measured on the logs of 314 staged fights, blow by blow
STRIKE = 0.85                   # damage of a blow, against what the dice and armour say on paper
LANCE = 1.43
SPREAD = (0.9, 0.08, 0.05)      # squares an arrow strays: at no distance, more for each square of it, less for each point of precision over 10
THICK = 3                       # soldiers to a square where arrows come down
THROWN = 3                      # squares a javelin flies in the charge
TREAD = 0.7                     # how many a trampler walks over in a round
STRIKERS = 0.55                 # of those who stand at the enemy, how many land a blow in a round
CROWDED = (0.63, -0.45, 0.25)   # and fewer in a big army, more against a big one: x * ours ** y * theirs ** z
PASSING = 0.62                  # riders and beasts come past and are struck at less
MOST = 4                        # blows that can fall on one man in a round


@dataclass(frozen=True)
class Tuning:
    """What could not be measured directly, fitted to how the health of both armies fell in those fights."""
    gap: float = 46.35             # squares between the two lines
    crowd: float = 0.03          # how much harder several attackers at once are to parry
    tire: float = 0.04           # how fast armour tires
    test: float = 0.33           # how often a squad that lost men this round is tested
    nerve: float = -0.8         # courage on top of what the type has
    wild: float = -2.0          # the same for the undisciplined
    around: float = 0.36        # how many of those on foot get past the line to whoever they were sent for
    over: float = 0.05           # the same for flyers
    lead: float = 2.13           # commanders left, below which the army may find itself without any
    arrow: float = 0.95         # damage of an arrow that comes down on somebody, against what is on paper
    chase: float = 0         # of those who run, how many are cut down when the battle is lost
    level: float = 0.91          # how surely the better side wins
    steep: float = 0.72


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


@dataclass(frozen=True)
class Outlook:
    win: float                  # the chance that the first army wins
    edge: float                 # what is left of the first army against the second, as a logarithm: 0 is an even fight
    lost: float                 # the share of the first army's gold that dies
    rounds: int


def troops(kind: int, count: float, x: int = 0, order: str = "attack", target: str = "closest") -> Group:
    return Group(kind, count, x, order, target)


def wild(kind: int, count: float) -> Group:
    """Independents stand their shooters behind and send everybody else ahead."""
    return Group(kind, count, -3, "fire") if matchup.shoots(kind) else Group(kind, count)


def chief(kind: int, count: float = 1) -> Group:
    return Group(kind, count, -10, "stay", chief=True)


def drawn(men: dict[int, float], chiefs: dict[int, int]) -> list[Group]:
    """An army of ours with the orders that its commanders would give."""
    whole, out = sum(men.values()), []
    for kind, n in sorted(men.items()):
        part = lineup.role(kind)
        if n < lineup.FEWEST.get(part, 0) and n < whole and part != "shoot":
            part = "line"
        o = lineup.ORDERS[part]
        out.append(Group(kind, n, o.x, "attack" if part == "fly" else o.order, o.target))
    return out + [chief(k, n) for k, n in sorted(chiefs.items())]


@lru_cache(None)
def _strikes(who: int, whom: int, edge: float) -> tuple[float, float, float, float, float]:
    """What one soldier of a type takes from one of another in a round, horses and all: `matchup._blows` for both halves of a rider."""
    ours, theirs = _halves(who), _halves(whom)
    out = [0.0] * 5
    for a in ours:
        for b in theirs:
            for i, x in enumerate(matchup._blows(a, b, matchup.WEIGHTS.both, edge)):
                out[i] += x / len(theirs)
    return tuple(out)


@lru_cache(None)
def _halves(kind: int) -> tuple[int, ...]:
    mount = gamedata.kind(kind).rides
    return (kind, mount.number) if mount else (kind,)


@lru_cache(None)
def _bow(kind: int) -> tuple[int, int]:
    """How precise its shots are, and how far they fly."""
    k = gamedata.kind(kind)
    return max(((k.precision + a.attack, a.reach) for a in k.arsenal if a.far), key=lambda x: x[1], default=(10, 0))


def landing(precision: float, squares: float, foes: float) -> float:
    """What share of arrows come down on somebody. Measured on 14,595 shots: half of them close by, one in five from afar."""
    near, far, aim = SPREAD
    stray = max(0.4, near + far * squares - aim * (precision - 10))
    room = foes / THICK
    return room / (room + 2 * math.pi * stray ** 2)


@lru_cache(None)
def _facts(kind: int) -> tuple:
    """Health, size, squares a round, courage, burden, flies, volleys, undisciplined, never runs, comes past."""
    k = gamedata.kind(kind)
    halves = [gamedata.kind(n) for n in _halves(kind)]
    size = max(h.size for h in halves)
    volleys = sum(a.shots for a in k.arsenal if a.far and a.shots > 3)
    return (sum(h.health for h in halves) / len(halves) * (1 + 0.5 * (len(halves) - 1)), size, k.pace * ROUND_STEPS, k.morale,
            sum(h.burden for h in halves) / len(halves) + 2, k.flies or any(h.flies for h in halves), volleys, "undisciplined" in k.abilities, k.morale >= 30,
            len(halves) > 1 or any(h.tramples for h in halves))


class _Squad:
    __slots__ = ("kind", "count", "alive", "stay", "at", "fresh", "tired", "health", "size", "pace", "heart", "burden", "over", "volleys",
                 "calm", "order", "target", "chief", "start", "passes")

    def __init__(self, g: Group, t: Tuning):
        self.kind, self.count, self.order, self.target, self.chief = g.kind, g.count, g.order, g.target, g.chief
        self.health, self.size, self.pace, heart, self.burden, self.over, self.volleys, rough, self.calm, self.passes = _facts(g.kind)
        self.heart = heart + (t.wild if rough else t.nerve if not g.chief else 0)
        self.alive = self.stay = self.fresh = 1.0                       # shares: not dead, not running, lance unused
        self.at, self.tired = float(g.x), 0.0
        self.start = self.count * self.health

    @property
    def men(self) -> float:
        return self.count * self.alive * self.stay


def _strikers(us: list[_Squad], them: list[_Squad]) -> float:
    """What share of those at the enemy get a blow in."""
    many, foes = sum(s.men for s in us if s.volleys <= 0 and not s.chief), sum(f.men for f in them)
    x, y, z = CROWDED
    return min(STRIKERS, x * max(1, many) ** y * max(1, foes) ** z)


def _aims(s: _Squad, foes: list[_Squad], t: Tuning) -> list[tuple[_Squad, float]]:
    """Whom it goes for this round, and with what share of its strength: some get past the line, the others meet who stands nearest."""
    there = [f for f in foes if f.men > 0.02]
    if not there:
        return []
    out, rest = [], 1.0
    if s.target != "closest":
        wish = [f for f in there if (f.chief if s.target == "commanders" else f.volleys if s.target == "archers" else True)]
        if wish:
            far = min(wish, key=lambda f: f.at)
            some = t.over if s.over else t.around
            others = [f for f in there if f is not far]
            some = some if others else 1.0
            out.append((far, some))
            rest -= some
    if rest > 0:
        ahead = max(f.at for f in there)
        near = [f for f in there if f.at > ahead - 2.5]
        room = sum(f.men * f.size for f in near) or 1.0
        out += [(f, rest * f.men * f.size / room) for f in near]
    return out


def _round(now: int, us: list[_Squad], them: list[_Squad], t: Tuning, gap: float, hits: dict[int, float]) -> None:
    """What *us* does to *them* in one round. Damage goes into *hits*, by squad."""
    busy = _strikers(us, them)
    for s in us:
        men = s.men
        if men < 0.02:
            continue
        aims = _aims(s, them, t)
        if s.order == "stay":                                           # a commander only strikes who comes to him
            aims = [(f, part) for f, part in aims if gap - s.at - f.at <= 1.5]
        elif s.volleys > 0 and s.order == "fire" and not any(gap - s.at - f.at <= 1.5 for f, _ in aims):
            precision, reach = _bow(s.kind)
            short = min(gap - s.at - f.at for f, _ in aims) - reach
            if short > 0:                                               # it walks up until they are in range
                s.at += min(short, s.pace)
                continue
            s.volleys -= 1
            for f, part in aims:
                force = landing(precision, gap - s.at - f.at, f.men) * _strikes(s.kind, f.kind, 0)[3]
                hits[id(f)] = hits.get(id(f), 0) + part * men * t.arrow * force
            continue
        elif s.order.startswith("hold") and now < WAIT and all(gap - s.at - f.at > 1.5 for f, _ in aims):
            continue
        met = False
        ahead = s.at
        for f, part in aims:
            room = gap - s.at - f.at
            if s.order != "stay" and room > 1.5:
                step = room - 1 if s.over and now else min(room - 1, s.pace)       # flyers are there in the second round
                if f.at + 2.5 > max(x.at for x in them if x.men > 0.02):
                    ahead = max(ahead, s.at + step)
                if room - step > 1.5:
                    continue
            met = True
            crew = min(part * men * busy * (PASSING if f.passes else 1), MOST * f.men)
            edge = t.crowd * min(6, crew / max(0.5, f.men)) + (f.tired / 10 - s.tired / 20)
            melee, lance, thrown, _, trod = _strikes(s.kind, f.kind, round(edge))
            force = crew * (STRIKE * melee + s.fresh * (LANCE * lance + t.arrow * landing(_bow(s.kind)[0], THROWN, f.men) * thrown)) + part * men * TREAD * trod
            hits[id(f)] = hits.get(id(f), 0) + force
        s.at = ahead
        if met:
            s.fresh = 0.0
            s.tired = min(90, s.tired + t.tire * s.burden)


def _spirits(side: list[_Squad], half: bool, hits: dict[int, float], t: Tuning) -> None:
    """Take the losses of the round, and see who runs."""
    for s in side:
        hit = hits.get(id(s), 0) / max(1e-9, s.start * s.stay)
        if hit <= 0 and not half:
            continue
        died = min(s.alive, hit)
        s.alive -= died
        if s.calm or s.alive <= 0:
            continue
        few = s.count * s.alive <= 1.5
        gone = 1 - s.alive                                             # each squad counts its own dead, not the squads that ran
        some = min(1.0, died * s.count) if few else min(1.0, died * s.count) * max(0.0, min(1.0, (gone - SHAKEN + 0.05) / 0.1)) * t.test
        if half:
            some = max(some, t.test)
        if some > 0:
            s.stay *= 1 - some * matchup._chance(round(HARD - s.heart - CHEER * s.alive, 1))


def _left(side: list[_Squad], whole: float, t: Tuning) -> tuple[float, float]:
    """The share of an army that still stands, and the chance that somebody still leads it."""
    share = sum(s.start * s.alive * s.stay for s in side) / whole
    chiefs = [s.men for s in side if s.chief]
    return share, min(1.0, sum(chiefs) / t.lead) if chiefs else 1.0


def play(ours: Force, theirs: Force, t: Tuning = TUNING, tale: list | None = None) -> tuple[float, float, int]:
    """Fight it out: (edge, share of our gold that died, rounds). What stands on both sides after each round goes into *tale*."""
    us, them = [_Squad(g, t) for g in ours if g.count > 0], [_Squad(g, t) for g in theirs if g.count > 0]
    if not us or not them:
        return (math.log(1 / LAST) * (bool(us) - bool(them)), float(not us), 0)
    whole, other = sum(s.start for s in us), sum(s.start for s in them)
    a = b = la = lb = 1.0
    gap = t.gap
    for now in range(ROUNDS):
        hits: dict[int, float] = {}
        _round(now, them, us, t, gap, hits)
        _round(now, us, them, t, gap, hits)
        _spirits(us, a < 0.5, hits, t)
        _spirits(them, b < 0.5, hits, t)
        (a, la), (b, lb) = _left(us, whole, t), _left(them, other, t)
        if tale is not None:
            tale.append((a, b))
        if min(a, b) < LEAST or min(la, lb) < LEAST:
            break
    edge = math.log(max(LAST, a * la) / max(LAST, b * lb))
    price = [(s.count * gamedata.gold(s.kind, s.chief), s.alive) for s in us if not s.chief] or [(1, us[0].alive)]
    lost = 1 - sum(p * alive for p, alive in price) / max(1e-9, sum(p for p, _ in price))
    return edge, lost, now + 1


@lru_cache(20_000)
def _outlook(ours: tuple[Group, ...], theirs: tuple[Group, ...], t: Tuning) -> Outlook:
    edge, lost, rounds = play(ours, theirs, t)
    win = 1 / (1 + math.exp(-(t.level + t.steep * edge)))
    return Outlook(win, edge, win * lost + (1 - win) * (lost + t.chase * (1 - lost)), rounds)


def blended(odds: float, edge: float, share: float = 1.0) -> float:
    """Odds from adding up both armies' worth, corrected by how the fight plays out. The two together foretell 8,829 recorded attacks on
    independents, and the staged fights too, better than either alone. *share* is how much of the correction to take."""
    return odds * (odds ** -0.28 * math.exp(0.39 * edge - 0.38)) ** share if odds > 0 else 0.0


def outlook(ours: Force, theirs: Force, t: Tuning = TUNING) -> Outlook:
    return _outlook(tuple(ours), tuple(theirs), t)
