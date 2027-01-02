"""How one army fares against another: arrows against shields, lances against a screen, great swords against bare skin.

`unit_strength.worth` gives every unit one number, whoever it meets. Here the number depends on who stands on the other side. Everything
about the units is read from the game's own tables; the few weights in `Weights` were fitted to battles that the game fought (see
docs/bot/findings.md).

    odds({40: 30}, {18: 20, 17: 25})        # thirty heavy infantry against militia and archers: 1 is an even fight
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache

from ..dominions import game_tables

HEAT, CHILL, ETHEREAL = 7, 16, 25       # flags of a type that no word of its abilities names
SPECIAL = {"regeneration": 0.3, "fear": 0.4, "awe": 0.4, "heat": 0.3, "cold": 0.3, "poisoncloud": 0.5, "invulnerable": 0.4}
TRODDEN = 14                    # what being walked over does to someone nearly as large, half stopped by armour
SHAFTS = 12                     # what an ordinary archer carries
# How many of itself each of these counts for, where 2,166 fights came out clearly better or worse than its equipment says:
# barbarians, Wolf Tribe and Deer Tribe are easier than they look, the poison of Woodsman blowpipes is worse
KNOWN = {**dict.fromkeys((139, 140, 141, 147), 0.7), **dict.fromkeys((123, 124, 1596), 0.75), **dict.fromkeys((1594, 1595, 1598), 0.8), 125: 1.6}
MET = {"chest": 0.5, "arms": 0.2, "legs": 0.2, "head": 0.1}       # how often a blow lands on each place of the body
SCARE = 13                      # what the nerve of somebody at the point of a spear has to beat: 10, and 3 for how well he was usually met
Army = Mapping[int, float]      # unit type -> how many; a horse is a type of its own


@dataclass(frozen=True)
class Weights:
    """How much each part counts, next to ordinary blows in every round."""
    shot: float = 1.15      # arrows, bolts and stones
    thrown: float = 0.13    # javelins: a throw or two before the lines meet
    charge: float = 0.36    # a lance
    press: float = 1.0      # how much easier a soldier is to hit with several around him
    exponent: float = 0.38  # from blows times staying power to worth
    morale: float = 1.29
    both: float = 0.25      # extra strength behind two-handed weapons, by the rules a quarter
    behind: float = 0.63    # how much of the enemy's blows reach those who shoot from behind a line
    trample: float = 8.0    # a mammoth walks over several smaller soldiers in a round, and hardly anyone holds it up
    swarm: float = 0.3      # how much being many counts on its own: a few giants cannot face everybody at once


WEIGHTS = Weights()


def _roll() -> dict[int, float]:
    """One roll of the game: two dice, where a six counts five and is thrown again."""
    die = {n + 5 * again: (1 / 6) ** (again + 1) for again in range(6) for n in range(1, 6)}
    out: dict[int, float] = {}
    for a, p in die.items():
        for b, q in die.items():
            out[a + b] = out.get(a + b, 0) + p * q
    return out


def _gap() -> dict[int, float]:
    """How far one roll ends up above another."""
    out: dict[int, float] = {}
    for a, p in _roll().items():
        for b, q in _roll().items():
            out[a - b] = out.get(a - b, 0) + p * q
    return out


GAP = _gap()


@lru_cache(None)
def _beats(edge: float) -> float:
    """The chance that a roll with this much of a head start ends up higher."""
    return sum(p for gap, p in GAP.items() if edge + gap > 0)


def _chance(edge: float) -> float:
    low = math.floor(edge)
    return _beats(low) + (edge - low) * (_beats(low + 1) - _beats(low))


@lru_cache(None)
def _hurt(edge: float, more: float, health: int) -> float:
    """What a blow takes on average, never more than there is. `edge` is damage less armour."""
    return sum(p * min(health, (edge + gap) * more) for gap, p in GAP.items() if edge + gap > 0)


def _repelled(who: int, whom: int, arm: game_tables.Arm, press: float) -> float:
    """How often the other holds a blow off with a longer weapon: he has to hit, and then the attacker has to lose his nerve."""
    a, b = game_tables.kind(who), game_tables.kind(whom)
    if a.morale >= 30:
        return 0.0
    longer = [w for w in b.arsenal if not w.far and not w.once and w.length + (b.size >= 6) > arm.length + (a.size >= 6)]
    scared = _chance(SCARE - a.morale - a.size + b.size)
    return max((_chance(b.attack + w.attack - press - a.nimble) for w in longer), default=0.0) * scared


@lru_cache(None)
def _blows(who: int, whom: int, both: float, press: float, count: str = "harm", places: bool = False) -> tuple[float, float, float, float, float]:
    """Health that one soldier takes from the other sort in a round: in the melee, by lance, by throwing, by shooting and by walking over it.

    A shield does not make a blow miss. It puts its own armour in the way, which stops an arrow and hardly slows a great sword.
    *count* is "harm" for that, "wounds" for how many blows draw blood, "deaths" for how many of them kill him at one stroke. With *places* each
    place of the body has its own armour, so bare arms are found under a good cuirass; else all have the same.
    """
    hurts = {"harm": _hurt, "wounds": lambda edge, more, health: _beats(edge),
             "deaths": lambda edge, more, health: sum(p for gap, p in GAP.items() if (edge + gap) * more >= health)}[count]
    a, b = game_tables.kind(who), game_tables.kind(whom)
    armour, parry = b.cover
    worn = [(share, b.cover_by_place[place]) for place, share in MET.items()] if places else [(1.0, armour)]
    melee = lance = thrown = shot = 0.0
    for arm in a.arsenal:
        part = (0 if arm.negates else 0.5 if arm.pierces else 1) * (1 - 0.15 * arm.stabs)
        force, more = arm.damage + both * arm.both, 1 + 0.25 * arm.cuts + 0.05 * arm.crushes
        if arm.far:                                                     # an arrow comes down on a square and takes whom it finds
            edge, stops = b.size + (a.precision - 10 + arm.attack) / 2, 2 * parry
        else:
            edge, stops = a.attack + arm.attack + press - b.nimble, parry
        struck, clean = _chance(edge), _chance(edge - stops)
        hurt = arm.pace * (1 if arm.far else 1 - _repelled(who, whom, arm, press)) * sum(share * (
            clean * hurts(round(force - solid * part, 1), more, b.health)
            + (struck - clean) * hurts(round(force - (solid + b.guard) * part, 1), more, b.health)) for share, solid in worn)
        if not arm.far:
            lance, melee = (lance + hurt, melee) if arm.once else (lance, melee + hurt)
        elif arm.shots <= 3:
            thrown += hurt
        else:
            shot += hurt * min(1, arm.shots / SHAFTS)
    trod = hurts(round(TRODDEN + a.size - b.size - armour / 2, 1), 1, b.health) if a.tramples and a.size > b.size else 0.0
    thin = (0.25 if ETHEREAL in b.flags else 1.0) / (1 + b.fortified)   # three in four go through an ethereal body, unless there is magic in the weapon
    return melee * thin, lance * thin, thrown * thin, shot * thin, trod * thin


@lru_cache(None)
def _dealt(w: Weights) -> dict[tuple[int, int], float]:
    """What `deals` has said already, by (who, whom). Looked up by these two alone, for it is asked millions of times a month."""
    return {}


def deals(who: int, whom: int, w: Weights = WEIGHTS) -> float:
    known = _dealt(w)
    if (who, whom) not in known:
        melee, lance, thrown, shot, trod = _blows(who, whom, w.both, w.press)
        known[who, whom] = max(0.02, melee + w.trample * trod + w.charge * lance + w.thrown * thrown + w.shot * shot)
    return known[who, whom]


@lru_cache(None)
def _spirit(number: int, power: float) -> float:
    """What courage and special gifts add."""
    k = game_tables.kind(number)
    has = k.abilities
    extra = sum(more for name, more in SPECIAL.items() if has.get(name, 0) > 0) - 0.3 * ("undisciplined" in has)
    extra += SPECIAL["heat"] * (HEAT in k.flags or CHILL in k.flags)
    return (max(5, min(20, k.morale)) / 10) ** power * math.exp(extra)


@lru_cache(None)
def shoots(kind: int) -> bool:
    """Whether it fights with a bow or the like, and not hand to hand."""
    return any(a.far and a.shots > 3 for a in game_tables.kind(kind).arsenal)


def lined(army: Army) -> float:
    """How well the others can keep the enemy off those who shoot: 1 with as many in front as behind."""
    back = sum(n for k, n in army.items() if shoots(k))
    return min(1.0, (sum(army.values()) - back) / back) if back else 1.0


def value(kind: int, foes: Army, w: Weights = WEIGHTS, line: float = 1.0) -> float:
    """What one of these counts for against exactly these enemies, with this much of a line in front of those who shoot."""
    total = sum(foes.values())
    if not total:
        return 10 * _spirit(kind, w.morale)
    known = _dealt(w)
    ours = sum([n * (known.get((kind, foe)) or deals(kind, foe, w)) for foe, n in foes.items()]) / total
    theirs = sum([n * (known.get((foe, kind)) or deals(foe, kind, w)) for foe, n in foes.items()]) / total
    if shoots(kind):
        theirs *= 1 - (1 - w.behind) * line
    return 10 * (ours * game_tables.kind(kind).endures / theirs) ** w.exponent * _spirit(kind, w.morale)


def riders(army: Army) -> dict[int, float]:
    """The same army with the horses and with the others on a beast's back, who all fight and die on their own. Scouts and rosters name only
    the rider."""
    out = dict(army)
    for kind, n in army.items():
        for other in _with(kind):
            out[other] = out.get(other, 0) + n
    return out


def dismounted(army: Army) -> dict[int, float]:
    """The other way round, for turn and order files, which list a mammoth, its rider and both archers one by one. Archers beyond those stay."""
    out = dict(army)
    for kind, n in army.items():
        for other in _with(kind):
            out[other] = out.get(other, 0) - n
    return {k: n for k, n in out.items() if n > 0}


@lru_cache(None)
def _with(rider: int) -> tuple[int, ...]:
    """Whom the game lists beside a rider: the mount and the rest of the crew."""
    k = game_tables.kind(rider)
    return tuple(x.number for x in ((k.rides,) if k.rides else ()) + k.crew)


def margin(ours: Army, theirs: Army, w: Weights = WEIGHTS) -> float:
    """How many times as many as an even fight takes we bring. 1.5 is half as many again."""
    return odds(ours, theirs, w) ** (1 / (1 + w.swarm))


def odds(ours: Army, theirs: Army, w: Weights = WEIGHTS) -> float:
    """Our army's worth against theirs, each judged against the other."""
    front, back = lined(ours), lined(theirs)
    a = sum(n * value(k, theirs, w, front) for k, n in ours.items())
    b = sum(n * value(k, ours, w, back) for k, n in theirs.items())
    return a / max(b, 1e-9) * (sum(ours.values()) / max(1e-9, sum(theirs.values()))) ** w.swarm
