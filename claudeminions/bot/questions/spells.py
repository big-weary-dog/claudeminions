"""Which spells and items could our mages reach, and which spells can one of them cast already?"""
from __future__ import annotations

from ...dominions import game_tables
from ...battles import spell_worth
from . import mage_value


def _able(levels: dict, needs: dict) -> bool:
    return all(levels.get(p, 0) >= n for p, n in needs.items())


def unresearched(view) -> list:
    """Spells of the schools, not yet known, that somebody of ours has the paths for. In the game's order."""
    f, levels = view.orders, mage_value.reach(view)
    return [s for s in game_tables.spells() if s.school and s.level > f.research.get(s.school, 9) and s.open_to(f.nation)
            and (_able(levels, s.needs) if s.ritual else spell_worth.gem_bill(s, levels) is not None)]


def unforged(view) -> list:
    """Items that more Construction would open, that somebody of ours has the paths for. In the game's order."""
    f, levels = view.orders, mage_value.reach(view)
    return [i for i in game_tables.items() if i.level > f.research["Construction"] and _able(levels, i.needs)]


def for_battle(view, who) -> list:
    """Those of them that are cast in battle."""
    return [s for s in castable(view, who) if s.needs and not s.ritual]


def castable(view, who) -> list:
    """The spells of the schools that this mage, or anybody with these levels, can cast with what we know now: with what he wears, and in battle
    also with the gems that he has for it."""
    f = view.orders
    levels, gems, known = (who, {}, f.research) if isinstance(who, dict) else (f.skill(who), f.battle_gems(who), f.research)
    return [s for s in game_tables.spells() if s.school and s.level <= known.get(s.school, -1)
            and s.open_to(f.nation) and (_able(levels, s.needs) or _lifted(s, levels, gems))]


def _lifted(s, levels: dict, gems: dict) -> bool:
    """Whether his gems lift him to a battle spell that is a level too high for him."""
    bill = None if s.ritual else spell_worth.gem_bill(s, levels)
    return bill is not None and _able(gems, bill)
