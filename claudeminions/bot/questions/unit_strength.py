"""What soldiers count for in battle, whoever they meet. matchups.py and quick_battle.py look at who meets whom."""
from __future__ import annotations

from collections import Counter

from ...battles import matchups, quick_battle, unit_roles
from ...battles.soldier_worth import WORTH_OF_GOLD, stake, worth  # noqa: F401 - whoever asks for strength finds these here
from ...dominions import game_tables
from ...dominions.order_file import Commander
from . import fighting_god

LEADER = 34                 # a plain Commander, for leaders that scouts do not describe
FOE_WORTH = 36              # what one ordinary enemy unit counts for, on the scale of `worth`
PER_HEALTH = 3.0            # the same for each point of health, which is what a lost battle tells us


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
