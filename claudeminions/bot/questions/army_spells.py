"""Which battle spells are worth taking a mage along for, who can cast them, and how likely is a hired mage to be able to?"""
from __future__ import annotations

from itertools import product
from math import prod
from typing import NamedTuple

from ...dominions import game_tables
from ...dominions.game_tables import PATHS
from . import recruitable_units, situation, spells

ROUNDS = 5                      # as long as a script goes
ONLY_FRIENDS = 22               # mark of a spell that leaves enemies alone


class Worth(NamedTuple):
    points: int                 # by how much two mages with it raised the attackers' chance to win, in hundredths: docs/bot/findings.md, "Storming a fort"
    once: bool = False          # whether one cast reaches the whole field; each of the others covers some 16 squares
    archers: bool = False       # whether it is for armies that shoot


SPELLS = {
    "Summon Earth Elemental": Worth(22), "Howl": Worth(22, once=True), "Horde of Skeletons": Worth(19), "Flaming Arrows": Worth(18, archers=True),
    "Falling Fires": Worth(16), "Marble Warriors": Worth(15), "Fog Warriors": Worth(15), "Curse of Stones": Worth(15, once=True)}


def casts(spell: game_tables.Spell) -> int:
    """How often one mage is told to cast it. What covers the whole field or protects our own men goes in once, and the rest of the fight is his own choice:
    told again and again, he covers those who are covered already. Creatures and strikes add up: docs/bot/findings.md, "How often to tell a mage a spell"."""
    return 1 if SPELLS[spell.name].once or ONLY_FRIENDS in spell.marks else ROUNDS


def bill(spell: game_tables.Spell) -> tuple[str, int]:
    """The gems that one fight takes: (path, how many)."""
    return next(iter(spell.needs)), spell.gems * (1 if SPELLS[spell.name].once else ROUNDS)


def castable(view, who) -> list[game_tables.Spell]:
    """Those that this mage can cast with what we know now, best first."""
    return sorted((s for s in spells.castable(view, who) if s.name in SPELLS), key=lambda s: -SPELLS[s.name].points)


def open_to(nation: int) -> list[game_tables.Spell]:
    return [s for s in game_tables.spells() if s.name in SPELLS and s.school and not s.ritual and s.open_to(nation)]


def chance(kind: game_tables.Kind, needs: dict[str, int]) -> float:
    """How likely one of them has the paths for it: each of his picks falls on one of its paths, all alike."""
    picks = [([None] if odds < 100 else []) + [p for i, p in enumerate(PATHS[:9]) if mask >> 7 + i & 1] for mask, odds in kind.magic if mask >= 10]
    odds = [min(100, odds) / 100 for mask, odds in kind.magic if mask >= 10]
    share = [{p: (1 - o if p is None else o / sum(x is not None for x in way)) for p in way} for way, o in zip(picks, odds)]
    return sum(prod(s[p] for s, p in zip(share, got)) for got in product(*share)
               if all(kind.levels.get(p, 0) + got.count(p) >= n for p, n in needs.items()))


def hireable(view, province: int, spell: game_tables.Spell) -> tuple[int, int, float] | None:
    """Who costs least here for each caster we get: (type, gold, chance that he is one)."""
    offers = [(k, gold, chance(game_tables.kind(k), spell.needs)) for k, gold in recruitable_units.hiring(view, province)["commanders"].items() if game_tables.kind(k).mage]
    return min((x for x in offers if x[2] >= 0.2), key=lambda x: x[1] / x[2], default=None)


def within_reach(view) -> list[game_tables.Spell]:
    """Those that somebody of ours could cast, or somebody we can hire now, whether we know them yet or not."""
    ours = [view.orders.levels(c) for c in situation.present(view)]
    labs = [n for n in view.mine if view.reports[n].lab]
    return [s for s in open_to(view.orders.nation) if any(all(have.get(p, 0) >= n for p, n in s.needs.items()) for have in ours)
            or any(hireable(view, n, s) for n in labs)]
