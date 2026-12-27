"""Which spells and items could our mages reach, and which spells can one of them cast already?"""
from __future__ import annotations

from ...dominions import game_tables
from . import mage_value


def _able(levels: dict, needs: dict) -> bool:
    return all(levels.get(p, 0) >= n for p, n in needs.items())


def unresearched(view) -> list:
    """Spells of the schools, not yet known, that somebody of ours has the paths for. In the game's order."""
    f, levels = view.orders, mage_value.reach(view)
    return [s for s in game_tables.spells() if s.school and s.level > f.research.get(s.school, 9) and (not s.nations or f.nation in s.nations)
            and _able(levels, s.needs)]


def unforged(view) -> list:
    """Items that more Construction would open, that somebody of ours has the paths for. In the game's order."""
    f, levels = view.orders, mage_value.reach(view)
    return [i for i in game_tables.items() if i.level > f.research["Construction"] and _able(levels, i.needs)]


def castable(view, who) -> list:
    """The spells of the schools that this mage can cast with what we know now."""
    levels, known = view.orders.levels(who), view.orders.research
    return [s for s in game_tables.spells() if s.school and s.level <= known.get(s.school, -1)
            and (not s.nations or view.orders.nation in s.nations) and _able(levels, s.needs)]
