"""What soldiers count for in battle, whoever they meet. matchups.py and quick_battle.py look at who meets whom."""
from __future__ import annotations

import math
from collections import Counter
from functools import lru_cache

from ...battles import matchups, quick_battle, unit_roles
from ...dominions import game_tables
from ...dominions.order_file import Commander
from . import fighting_god

LEADER = 34                 # a plain Commander, for leaders that scouts do not describe
FOE_WORTH = 36              # what one ordinary enemy unit counts for, on the scale of `worth`
PER_HEALTH = 3.0            # the same for each point of health, which is what a lost battle tells us
SPECIAL = {"regeneration": 0.3, "fear": 0.4, "awe": 0.4, "heat": 0.3, "cold": 0.3, "poisoncloud": 0.5, "invulnerable": 0.4,
           "damagerev": 0.3, "fireshield": 0.2, "berserk": 0.1, "stormpower": 0.3, "coldpower": 0.3, "iceprot": 0.1}

NATURE = {8: 0.1, 12: 0.3, 73: 0.4}     # flags: cold-blooded or otherworldly kinds, flyers, magic beings


def soft(x: float, width: float = 2.3) -> float:
    """x where it is well above zero, fading to nothing below: dice let a weak blow through good armour now and then."""
    return width * math.log1p(math.exp(max(-30.0, min(30.0, x / width))))


WORTH_OF_GOLD = 3.9             # `worth` for each gold piece: the median of 654 types that nations hire


@lru_cache(None)
def worth(kind: int) -> float:
    """What one of these counts for in battle. A militiaman is about 10, and two of the same count double.

    It asks how many ordinary blows (damage 14) someone can take through their armour, and what their own blows do to ordinary
    armour (12.5), each with the chance to hit, times morale. The numbers were fitted to 214 battles of our own test games. It
    calls 79% of them right. A measure without the armour threshold managed 70%. What is special about them was weighed by eye
    and only checked: on 703 battles, mages and gods included, it made the predictions a little better.
    """
    k = game_tables.kind(kind)
    (armour, shield), (strikes, shot) = k.cover, k.blows
    hit = lambda edge: 1 / (1 + math.exp(-edge / 5.2))                                              # noqa: E731
    lasts = k.endures / max(0.3, soft(14 - armour)) / max(0.05, hit(10 - k.defence - shield))
    deals = max(0.2, soft(strikes - 12.5)) * hit(k.attack - 10) + 0.6 * soft(shot - 12.5) * (shot > 0)
    has = k.abilities
    extra = sum(more for name, more in SPECIAL.items() if has.get(name, 0) > 0) + sum(more for bit, more in NATURE.items() if bit in k.flags)
    return 10 * (lasts * deals) ** 0.425 * max(5, min(20, k.morale)) / 10 * math.exp(extra - 0.3 * ("undisciplined" in has))


def stake(kind: int) -> float:
    """The gold we lose with one of these: what it cost, or for a creature that nobody hires, what a soldier who counts for as much costs."""
    return game_tables.gold(kind) or worth(kind) / WORTH_OF_GOLD


def mounted(kind: int) -> float:
    """The worth of a rider together with the horse and the rest of the crew, who fight and die on their own. Scouts report only the rider."""
    return sum(worth(k) * n for k, n in matchups.riders({kind: 1}).items())


def army(view, team: list[Commander]) -> float:
    return sum(worth(u.kind) for c in team for u in view.orders.army(c)) + sum(worth(k) * n for rank in fighting_god.ranks(view, team) for k, n in rank.items())


def soldiers(view, team: list[Commander], more: Counter = Counter()) -> Counter:
    """Their soldiers by type, and *more* if you like, riders counted once: an order file lists horses and crews as units of their own, those of the
    leaders too. A god without any men is a soldier himself."""
    front, heads = fighting_god.ranks(view, team, more)
    return Counter(matchups.dismounted(front + heads + Counter(u.kind for c in team for u in view.orders.army(c)))) - heads + more


def men(view, team: list[Commander], more: Counter = Counter()) -> int:
    """How many soldiers a forecast counts in an army, with *more* if you like: `soldiers`, and everybody else on a mammoth's back. No beasts,
    no leaders."""
    return round(quick_battle.men([quick_battle.troops(k, n) for k, n in soldiers(view, team, more).items()]))


def bodies(view, team: list[Commander]) -> dict[int, float]:
    """Everyone in this army by type, horses too. Those whose orders win fights by themselves count for more."""
    men = soldiers(view, team)
    _, heads = fighting_god.ranks(view, team)
    return matchups.riders({k: heads[k] + men[k] * unit_roles.counts(k) for k in men.keys() | heads.keys()})
