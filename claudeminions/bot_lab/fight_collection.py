"""Fights that part the causes of a wrong forecast. `random_battles.py` stages them and keeps what happened.

    lot = collection(random.Random(1), 100)         # Bouts, a hundred of every group in `GROUPS`
    list(random_battles.spar(Path("out/Forge_Test"), lot, book, times=10))

The groups: soldiers with our bot's orders, the same against garrisons with casters, any order at all, one type against one other so that a single
ability tells, and gods, who are commanders that fight in front. Books of their own hold armies that share an ability (`shared`), that one nation could
hire (`national`) and that the bot led in games (`built`), or stand against every type of mage that leads independents (`mages`).
"""
from __future__ import annotations

import math
import random
from collections.abc import Callable, Sequence
from dataclasses import replace
from functools import lru_cache

from ..battles import matchups, staged_battles, unit_roles
from ..bot.questions import scouting
from ..dominions import game_tables, pretender
from . import army_drills, forecast_check
from .random_battles import CAPTAIN, GOLD, LEADS, MOST, NATIONS, UNEVEN, WET, Bout, basket, draw, soldiers

SPEARMAN = 38                   # for nations without foot soldiers
TRAITS = ("fear", "awe", "berserk", "regeneration", "invulnerable", "ethereal", "extralives", "tramples", "lance", "flies", "shoots", "undisciplined",
          "poisonarmor", "poisoncloud", "fireshield", "heat", "cold", "unsurr", "formationfighter")     # abilities that one type against another is staged for
WAYS = "flies", "tramples", "shoots", "lance"     # those that change how a whole army fights, half of the armies share one of them
DUEL_HEALTH = 60, 500           # health that such a type brings in all
HEALTHS = 100, 170, 280, 450, 700, 1100, 1700, 2600      # and a whole army of several types
STRANGERS = 0.25                # so many types of such an army are strangers to the others
OTHER_NUMBERS = 0.3, 1.4         # so many times as many of a type as the bot had
BIGGEST = 200                   # health from which it is no soldier but a lord of its kind


def _plain(k: game_tables.Kind) -> bool:
    """Whether an ordinary commander can lead it."""
    return not {game_tables.MAGIC_BEING, game_tables.UNDEAD, game_tables.DEMON} & k.flags and not k.magical


@lru_cache(None)
def _led() -> dict[int, tuple[int, ...]]:
    """Nation -> its soldiers whom ordinary commanders can lead, where there are any."""
    out = {n: tuple(k for k in soldiers(n) if _plain(game_tables.kind(k))) for n in NATIONS}
    return {n: kinds for n, kinds in out.items() if kinds}


def _against(dice: random.Random, foe: army_drills.Garrison, group: str) -> Bout:
    """Soldiers of one nation under captains of their own, with our bot's orders, worth about as much as the garrison."""
    nation = dice.choice([n for n in _led() if forecast_check.captains(n)])
    worth = sum(game_tables.gold(k) * n for k, n in foe.troops)
    gold = min(GOLD[1] * 1.5, max(GOLD[0], worth * math.exp(dice.gauss(0, UNEVEN))))
    pool = _led()[nation]
    men, leader = basket(dice, gold, pool), dice.choice(forecast_check.captains(nation))
    many = next(n for n in range(1, 9) if sum(men.values()) <= n * (game_tables.kind(leader).leads - len(men)) and len(men) <= staged_battles.HEAD)
    army = forecast_check.drawn_up(men, (leader,) * many)
    ours = tuple(s for s in army.squads if s.count)
    return Bout(ours, many, tuple(foe.troops), tuple(foe.chiefs), army.leaders, 0, group)


def plain(dice: random.Random) -> Bout:
    return _against(dice, dice.choice([g for g in army_drills.garrisons() if g.troops and not forecast_check.casters(g)]), "plain garrisons")


def casters(dice: random.Random) -> Bout:
    return _against(dice, dice.choice([g for g in army_drills.garrisons() if g.troops and forecast_check.casters(g)]), "garrisons with casters")


@lru_cache(None)
def _with_mages() -> dict[int, tuple[army_drills.Garrison, ...]]:
    """Each type of mage that leads independents -> the garrisons met with one."""
    out: dict[int, list] = {}
    for g in scouting.met():
        whole = army_drills.Garrison(tuple(k for k, n in g.chiefs for _ in range(round(n))), tuple((k, round(n)) for k, n in g.troops))
        for k in {k for k in whole.chiefs if game_tables.kind(k).mage and not WET & set(game_tables.kind(k).abilities)}:
            out.setdefault(k, []).append(whole)
    return {k: tuple(lot) for k, lot in sorted(out.items())}


def mages(dice: random.Random) -> Bout:
    """Every type of mage equally often, however rare. Half of the garrisons are whole, the others lost most of their soldiers or all, as after a fight."""
    foe = dice.choice(_with_mages()[dice.choice(list(_with_mages()))])
    bout, left = _against(dice, foe, "rare mages"), dice.choice((1, 1, 1, dice.uniform(0.05, 0.5), dice.uniform(0.05, 0.5), 0))
    there = sorted(((k, n) for k, many in foe.troops if (n := round(many * left))), key=lambda x: -x[1])
    return replace(bout, theirs=tuple(there[:staged_battles.HEAD * len(foe.chiefs)]))      # the stage's leaders have room for so many types


@lru_cache(None)
def bearers(trait: str) -> tuple[int, ...]:
    """Soldiers with that ability, summoned ones too, whom an ordinary commander can lead."""
    has = {"tramples": lambda k: k.tramples, "lance": lambda k: any(a.charges for a in k.arsenal), "ethereal": lambda k: matchups.ETHEREAL in k.flags,
           "flies": lambda k: k.flies, "shoots": lambda k: matchups.shoots(k.number)}.get(trait, lambda k: k.abilities.get(trait, 0) > 0)
    return tuple(k.number for k in game_tables.kinds()
                 if 0 < k.health < BIGGEST and k.map_move and not k.levels and _plain(k) and not WET & set(k.abilities) and has(k))


def duel(dice: random.Random) -> Bout:
    """One type of a nation against one type with a certain ability, in numbers that today's forecast calls open."""
    trait = dice.choice(TRAITS)
    theirs = dice.choice(bearers(trait))
    ours = dice.choice(dice.choice(list(_led().values())))
    many = max(1, min(MOST, round(dice.uniform(*DUEL_HEALTH) / game_tables.kind(theirs).endures)))
    foe, goal = army_drills.Garrison((CAPTAIN,), ((theirs, many),)), dice.random()
    said = {n: forecast_check.said(forecast_check.drawn_up({ours: n}, (CAPTAIN,)), foe) for n in (2, 3, 5, 8, 12, 18, 26, 36, LEADS)}
    army = forecast_check.drawn_up({ours: min(said, key=lambda n: abs(said[n] - goal))}, (CAPTAIN,))
    return Bout(army.squads, 1, foe.troops, foe.chiefs, army.leaders, 0, f"one type: {trait}")


def shared(dice: random.Random) -> Bout:
    """Types that mostly share an ability, against a garrison. Armies of one nation are like that, and types drawn at random never are."""
    trait = _some_trait(dice)
    return _mixed(dice, bearers(trait), bearers(_some_trait(dice)), f"shared ability: {trait}")


def national(dice: random.Random) -> Bout:
    """Soldiers of one nation, and now and then some who are hired from independents."""
    return _mixed(dice, dice.choice(list(_led().values())), _locals(), "one nation")


def built(dice: random.Random, men: dict[int, int], captains: Sequence[int]) -> Bout:
    """An army that the bot led in a game, with some more or fewer of each type, against any garrison but its own. Random armies are seldom as
    well mixed as these. The garrison has to be random: the bot's own choice says what today's forecast likes."""
    foe = dice.choice([g for g in army_drills.garrisons() if g.troops])
    many = {k: n for k, n in ((k, min(MOST, round(n * dice.uniform(*OTHER_NUMBERS)))) for k, n in men.items()) if n} or men
    army = forecast_check.drawn_up(many, captains)
    return Bout(tuple(s for s in army.squads if s.count), len(captains), tuple(foe.troops), tuple(foe.chiefs), tuple(captains), 0, "built by the bot")


@lru_cache(None)
def _locals() -> tuple[int, ...]:
    return tuple(sorted({k for g in army_drills.garrisons() for k, _ in g.troops if game_tables.gold(k) > 0}))


def _mixed(dice: random.Random, alike: Sequence[int], others: Sequence[int], group: str) -> Bout:
    """Two to five types, with more fights that we would think of than hopeless ones."""
    foe = dice.choice([g for g in army_drills.garrisons() if g.troops])
    kinds = {dice.choice(others if dice.random() < STRANGERS else alike) for _ in range(dice.randint(2, 5))}
    parts = {k: dice.expovariate(1) for k in kinds}
    armies = [_led_by_plain({k: max(1, min(MOST, round(health * p / sum(parts.values()) / game_tables.kind(k).endures))) for k, p in parts.items()})
              for health in HEALTHS]
    goal = math.sqrt(dice.random())
    army = min(armies, key=lambda a: abs(forecast_check.said(a, foe) - goal))
    return Bout(tuple(s for s in army.squads if s.count), len(army.leaders), tuple(foe.troops), tuple(foe.chiefs), army.leaders, 0, group)


def _some_trait(dice: random.Random) -> str:
    return dice.choice(WAYS if dice.random() < 0.5 else TRAITS)


def _led_by_plain(men: dict[int, int]) -> army_drills.Army:
    many = next(n for n in range(1, 99) if sum(men.values()) <= n * (LEADS - len(men)))
    return forecast_check.drawn_up(men, (CAPTAIN,) * many)


@lru_cache(None)
def gods() -> tuple[int, ...]:
    """The forms of gods who can walk to a neighbour."""
    return tuple(sorted({k.number for n in NATIONS for k in pretender.forms(n) if k.map_move >= pretender.MOVES and not WET & set(k.abilities)}))


def god(dice: random.Random) -> Bout:
    """A god alone, or before 20 or 40 foot soldiers. The stage gives them the body and the paths of their form, and no more health for dominion."""
    foe = dice.choice([g for g in army_drills.garrisons() if g.troops])
    form, men = dice.choice(gods()), dice.choice((0, 0, 20, 40))
    foot = [k for k in dice.choice(list(_led().values())) if unit_roles.role(k) == "line"] or [SPEARMAN]
    army = forecast_check.drawn_up({dice.choice(foot): men}, (CAPTAIN,)) if men else None
    ours = tuple(replace(s, y=0) for s in army.squads) if army else ()
    return Bout(ours, 1 + bool(men), tuple(foe.troops), tuple(foe.chiefs), (*(CAPTAIN,) * bool(men), form), 1, "god with men" if men else "god alone")


GROUPS = {"plain garrisons": plain, "garrisons with casters": casters, "any orders": lambda dice: draw(dice, 1)[0], "one type": duel, "gods": god}


def collection(dice: random.Random, each: int) -> list[Bout]:
    """So many of every group, in turn, so that a part of them is as evenly spread as all."""
    return [make(dice) for _ in range(each) for make in GROUPS.values()]


def armies(dice: random.Random, many: int, make: Callable[[random.Random], Bout]) -> list[Bout]:
    """A book of its own beside `collection`, of `shared` or `national`."""
    return [make(dice) for _ in range(many)]
