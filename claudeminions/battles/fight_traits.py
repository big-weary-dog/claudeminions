"""What a fight looks like in numbers: sums over every pair of types that meet, and no names.

    numbers(ours, theirs, ground)   # as many as NAMES, or None if one side has no soldiers

Each type stays itself until the last step. What a type does to another comes from the game's own tables (matchups.py): how much health it takes in a
round, how much of it with arrows or underfoot, and for how many rounds it stands there itself. Only these results are added up, so ten giants
nobody can hurt do not become twenty half-giants. `learned_fight.py` was taught with these numbers, so a change here means teaching it again.
"""
from __future__ import annotations

import math
from collections import Counter
from collections.abc import Callable
from dataclasses import replace
from functools import lru_cache
from typing import NamedTuple

from ..dominions import game_tables
from . import matchups, quick_battle, unit_roles

HERO = 30                       # courage of those who never run
FAINT, BRAVE = 8, 14            # squads with less than the first run early, those with as much as the second late
HARMLESS = 0.03                 # of an enemy killed in a round: whoever does less does nothing
ROOM = 1.5                      # so many stand around a man, and one more for each point of his size
MOST_PRESSED = 8                # defence lost to a crowd counts no further
LEAST = 0.02                    # health that anybody takes in a round
LONG = 30                       # rounds, for how tired somebody gets: hardly a fight takes longer
FAINTS = 100                    # so tired nobody stands
GIFTS = "fear", "awe", "regeneration", "berserk", "invulnerable", "poisoncloud", "fireshield", "undisciplined"
STATES = "misty", "lucky"
STRONG = 20                     # as much of a gift as counts
HOW = "melee", "lance", "thrown", "shot", "trod"
AGAINST = "men", "health", "kills", *HOW, "stands", "strikes", "hero", "harmless", "usually stands", "tired"      # compared between the two sides too
BODY = ("nerve", "least nerve", "fearless", "size", "flies", "shoots", "largest", "ethereal", "stands up", "magic", "heat or cold", *GIFTS, *STATES,
        "tires", "strongest magic")
HEART = "courage", "least courage", "faint", "brave", "squads"
LEADERS = "leaders", "leaders' health"
PATHS = "fire", "air", "water", "earth", "astral", "death", "nature", "glamour", "blood"
CASTERS = "mages", "leaders' magic", *PATHS
SIDE = *AGAINST, *BODY, *HEART, *LEADERS, *CASTERS
NAMES = ("matchup", "our dominion", *(f"ours: {x}" for x in SIDE), *(f"theirs: {x}" for x in SIDE), *(f"balance: {x}" for x in AGAINST))


class Pair(NamedTuple):
    """One of a type against one of another, for a round."""
    kills: float                # how many of them, by all means together
    harm: float                 # health, never more than he has
    how: tuple[float, ...]      # health by each way in HOW


@lru_cache(None)
def pair(who: int, whom: int, crowd: int = 1) -> Pair:
    """*crowd* is how many stand around the one who is hit: with each more his defence is worse."""
    w = replace(matchups.WEIGHTS, press=min(MOST_PRESSED, max(1, crowd - 1)))
    blows = sum(a.pace for a in game_tables.kind(who).arsenal if not a.far)
    how = matchups._blows(who, whom, w.both, w.press, "wounds" if game_tables.kind(whom).misty else "harm", places=True)
    melee, lance, thrown, shot, trod = how
    does = max(LEAST, melee + w.trample * trod + w.charge * lance + w.thrown * thrown + w.shot * shot)
    has = game_tables.kind(whom).endures
    return Pair(min(has * max(1, blows), does) / has, min(has, does), how)


def crowd(kind: int, his: float, foes: float) -> int:
    """How many stand around one of these, of *his* side against so many foes."""
    return round(min(max(1.0, foes / his), ROOM + game_tables.kind(kind).size))


@lru_cache(None)
def body(kind: int) -> tuple[float, ...]:
    """What of BODY is averaged over an army, in that order without the three that are not."""
    k = game_tables.kind(kind)
    nerve = min(HERO, k.morale)
    return (nerve / 10, float(nerve >= HERO), float(k.size), float(bool(k.flies)), float(matchups.shoots(kind)), float(matchups.ETHEREAL in k.flags),
            float(k.stands_up), float(bool(k.magic)), float(bool({matchups.HEAT, matchups.CHILL} & k.flags)),
            *(min(STRONG, max(0, k.abilities.get(gift, 0))) / 10 for gift in GIFTS), *(float(getattr(k, state)) for state in STATES), k.tires / 5)


@lru_cache(None)
def magic(kind: int) -> float:
    return sum(game_tables.kind(kind).levels.values()) / 5


@lru_cache(20_000)
def _soldiers(side: tuple[quick_battle.Group, ...]) -> dict[int, float]:
    """With the beasts that appear beside somebody, a leader too, when the battle starts."""
    out: Counter = Counter()
    for g in side:
        for other, n in game_tables.kind(g.kind).appearing:
            out[other] += g.count * n
        if not g.chief and g.count > 0:
            out[g.kind] += g.count
    return matchups.riders(out)


def _clash(us: dict[int, float], them: dict[int, float]) -> tuple[list[float], list[float]]:
    """AGAINST for both sides. What a type of theirs does to one of ours counts for both, so every pair is looked up once."""
    men, foes = sum(us.values()), sum(them.values())
    around_us, around_them = {k: crowd(k, men, foes) for k in us}, {k: crowd(k, foes, men) for k in them}
    ours = {k: [pair(k, foe, many) for foe, many in around_them.items()] for k in us}
    theirs = {k: [pair(k, foe, many) for foe, many in around_us.items()] for k in them}
    return _against(us, them, men, foes, ours, theirs), _against(them, us, foes, men, theirs, ours)


def _against(us: dict[int, float], them: dict[int, float], men: float, foes: float, ours: dict[int, list[Pair]], theirs: dict[int, list[Pair]]) -> list[float]:
    """*ours* is what each type of us does to each of them, in their order, and *theirs* the other way round."""
    log = math.log
    health = max(1.0, sum(n * game_tables.kind(k).endures for k, n in them.items()))
    shares = [m / foes for m in them.values()]
    melee = lance = thrown = shot = trod = kills = harmless = 0.0
    each, struck = [], list(theirs.values())
    for at, (k, n) in enumerate(us.items()):
        does = takes = 0.0
        for share, there, back in zip(shares, ours[k], struck):
            does, takes, whole = does + share * there.kills, takes + share * back[at].harm, n * share
            a, b, c, d, e = there.how
            melee, lance, thrown, shot, trod = melee + whole * a, lance + whole * b, thrown + whole * c, shot + whole * d, trod + whole * e
        kills, harmless = kills + n * does, harmless + n * (does < HARMLESS)
        kind = game_tables.kind(k)
        around = min(foes, ROOM + kind.size)
        hurt = max(LEAST, takes) * max(0.5, around)                    # by all who reach him; of that he regrows a share of his health
        hurt = max(LEAST, hurt - kind.value(game_tables.REGENERATES) / 100 * kind.health)
        each.append((kind.endures / hurt, does, n))
    stands, strikes, _ = max(each)
    rounds = min(LONG, foes / max(0.01, kills))                         # till all of them have fallen, if ours go on like that
    tired = sum(n * min(2.0, game_tables.kind(k).tires * rounds / FAINTS) for k, n in us.items()) / men
    return [log(1 + men), log(1 + sum(n * game_tables.kind(k).endures for k, n in us.items())), log(0.01 + kills / max(1, foes)),
            *(log(0.003 + x / health) for x in (melee, lance, thrown, shot, trod)), log(0.01 + stands), log(0.01 + strikes), log(1 + 1.5 * stands * strikes), harmless / men,
            sum(n * log(0.02 + lasts) for lasts, _, n in each) / men, tired]


def _body(us: dict[int, float]) -> list[float]:
    men = sum(us.values())
    nerve, fearless, size, flies, shoots, ethereal, *rest = (sum(n * x for x, n in zip(column, us.values())) / men for column in zip(*map(body, us)))
    kinds = [game_tables.kind(k) for k in us]
    return [nerve, min(min(HERO, k.morale) for k in kinds) / 10, fearless, size, flies, shoots, max(k.endures for k in kinds) / 50, ethereal, *rest,
            max(map(magic, us))]


def _heart(side: quick_battle.Force, ground: quick_battle.Ground, defending: bool) -> list[float]:
    """The courage that squads have under these leaders and beside these comrades (squad_morale.py)."""
    brave = quick_battle.morale(side, ground, defending)
    each = [(min(HERO, brave[g.kind, False]), g.count) for g in side if not g.chief and g.count > 0]
    men = sum(n for _, n in each)

    def share(which: Callable[[float], bool]) -> float:
        return sum(n for x, n in each if which(x)) / men
    return [sum(x * n for x, n in each) / men / 10, min(x for x, _ in each) / 10, share(lambda x: x < FAINT), share(lambda x: x >= BRAVE), len(each) / 4]


def _leaders(side: quick_battle.Force) -> list[float]:
    heads = [g for g in side if g.chief]
    return [math.log(1 + sum(g.count for g in heads)), math.log(1 + sum(g.count * game_tables.kind(g.kind).endures for g in heads))]


def _casters(side: quick_battle.Force) -> list[float]:
    heads = [g for g in side if g.chief]
    return [sum(g.count for g in heads if game_tables.kind(g.kind).mage), max((magic(g.kind) for g in heads), default=0.0),
            *(sum(g.count * game_tables.kind(g.kind).levels.get(path, 0) for g in heads) / 5 for path in PATHS)]


@lru_cache(20_000)
def _alone(side: tuple[quick_battle.Group, ...], ground: quick_battle.Ground, defending: bool) -> tuple[float, ...]:
    """What is asked of one side whoever the other is. The same garrisons are met by army after army."""
    return *_body(_soldiers(side)), *_heart(side, ground, defending), *_leaders(side), *_casters(side)


def numbers(ours: quick_battle.Force, theirs: quick_battle.Force, ground: quick_battle.Ground = quick_battle.GROUND) -> list[float] | None:
    """Ours attack independents. *ground* says whose dominion the land has, which moves the courage of both."""
    ours, theirs = tuple(ours), tuple(theirs)
    if not _soldiers(theirs):                   # mages alone still conjure and fight
        theirs = *theirs, *(g._replace(chief=False) for g in theirs if g.chief and game_tables.kind(g.kind).mage)
    a, b = _soldiers(ours), _soldiers(theirs)
    if not a or not b:
        return None
    counted = {k: n * unit_roles.counts(k) for k, n in a.items()}
    we, they = _clash(a, b)
    return [math.log(max(0.01, matchups.margin(counted, b))), float(ground.dominion > 0), *we, *_alone(ours, ground, False),
            *they, *_alone(theirs, ground, True), *(x - y for x, y in zip(we, they))]
