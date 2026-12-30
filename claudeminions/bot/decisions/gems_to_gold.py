"""Rituals that turn gems into gold: who casts them this month, and what learning one would bring.

    cast(m)         # every mage in a laboratory who can, as long as the gems last
    goals(m)        # for research.py

The gems leave at once and the gold comes with the next month. A mage's month is worth far less than one such ritual brings.
"""
from __future__ import annotations

from ...dominions import game_tables, order_codes
from ...dominions.game_tables import Spell
from ...dominions.order_file import Commander
from ..questions import fighting_god, situation, spells
from .month import Month

TO_GOLD = 164                   # the effect of these rituals; their amount is the gold
MONTHS = 6                      # for so long a ritual is reckoned to serve us, as arms are in arming.py
GOLD = 60                       # what counts for 1 in research.py: arming.py gives 50 for a land more a month, which is 6 lands of 500 gold in as many months


def path_of(s: Spell) -> str:
    return next(iter(s.needs))


def able(levels: dict[str, int], s: Spell) -> bool:
    return all(levels.get(p, 0) >= n for p, n in s.needs.items())


def kept(m: Month) -> dict[str, int]:
    """The gems for the piece that our research is after."""
    name = (m.memory.get("goal") or [""])[0]
    piece = next((i for i in game_tables.items() if i.name == name), None) if name else None
    return piece.price(m.f.nation) if piece else {}


def cast(m: Month) -> None:
    f, keep = m.f, kept(m)
    known = sorted((s for s in f.rituals if s.effect == TO_GOLD), key=lambda s: -s.amount / s.gems)
    if not known:
        return
    god = fighting_god.awake(m.view)
    free = [c for c in situation.present(m.view) if c is not god and c.number not in m.moved and not f.army(c) and not f.why_not(c, order_codes.CAST)]
    for c in sorted(free, key=lambda c: sum(f.levels(c).values())):         # the least of them first: the others study more
        for s in known:
            path = path_of(s)
            short = s.gems + keep.get(path, 0) - f.gems.get(path, 0)
            if not able(f.levels(c), s) or 2 * max(0, short) > f.gems.get("astral", 0) - keep.get("astral", 0):
                continue
            if short > 0:
                m.do({"do": "alchemy", "path": "astral", "gems": 2 * short, "to_path": path}, quiet=True)
            if m.do({"do": "cast", "who": c.number, "spell": s.number}):
                m.moved.add(c.number)
                break


def income(view) -> dict[str, int]:
    """The gems that the sites we know of give us in a month."""
    out: dict[str, int] = {}
    for n in view.mine:
        for number in view.reports[n].sites:
            for p, k in game_tables.site(number).gems.items():
                out[p] = out.get(p, 0) + k
    return out


def yields(m: Month, known: list[Spell], mages: list[Commander]) -> float:
    """The gold that these rituals would bring in `MONTHS` months, from the gems we have and those to come."""
    f, a_month, gold, casts = m.f, income(m.view), 0.0, max(1, len(mages)) * MONTHS
    have = {p: f.gems.get(p, 0) + MONTHS * a_month.get(p, 0) for p in {"astral", *map(path_of, known)}}
    for s in sorted(known, key=lambda s: -s.amount / s.gems):
        path = path_of(s)
        times = min(casts, int((have[path] + have["astral"] // 2) // s.gems))
        have["astral"] -= 2 * max(0, times * s.gems - have[path])
        have[path] = max(0, have[path] - times * s.gems)
        gold, casts = gold + times * s.amount, casts - times
    return gold


def goals(m: Month) -> list[tuple[str, str, int, float]]:
    """(name, school, level, value) of each such ritual that somebody of ours could cast, by the gold it adds to what we can make already
    and could make with the rituals learnt on the way to it: they use the same gems."""
    new = [s for s in spells.unresearched(m.view) if s.effect == TO_GOLD]
    crew = [c for c in situation.present(m.view) if c is not fighting_god.awake(m.view)]
    known = [s for s in m.f.rituals if s.effect == TO_GOLD]

    def gold(lot: list[Spell]) -> float:
        lot = [s for s in lot if any(able(m.f.levels(c), s) for c in crew)]
        return yields(m, lot, [c for c in crew if any(able(m.f.levels(c), s) for s in lot)]) if lot else 0.0
    out = []
    for s in new:
        before = [*known, *(x for x in new if x.school == s.school and x.level < s.level)]
        more = gold([*before, s]) - gold(before)
        if more > 0:
            out.append((s.name, s.school, s.level, more / GOLD))
    return out
