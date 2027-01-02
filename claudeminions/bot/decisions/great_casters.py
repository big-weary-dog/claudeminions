"""Which of our mages can cast a great spell in the next battle, what that is worth, and what they need for it: gems, boosters, a place and a script.

    worth(m, c)                 # gold in soldiers that he is as good as by the best of them, 0 if he can cast none
    equip(m, c)                 # puts on him what lies in the treasury for it, and gives him the gems
    script(m, c)                # (the numbers of the spells, how far forward), None if he is not to be told
    forge(m, c)                 # has a smith make what still misses

The spells and what they did in staged fights: `questions/great_spells.py`.
"""
from __future__ import annotations

from collections import Counter

from ...dominions import game_tables, order_codes
from ...dominions.order_file import Commander
from ..questions import great_spells, situation
from ..questions.great_spells import CASTERS, TESTED, Way
from .month import Month


def at_home(m: Month, c: Commander) -> bool:
    here = c.unit.province
    return here in m.view.mine and bool(m.view.reports[here].lab)


def known(m: Month) -> list[game_tables.Spell]:
    """The great spells that we have learnt, the strongest first."""
    f = m.f
    return sorted((s for s in great_spells.tested() if s.open_to(f.nation) and s.level <= f.research.get(s.school, -1)), key=lambda s: -TESTED[s.name].times)


def way(m: Month, c: Commander, spell: game_tables.Spell, smiths: list[dict[str, int]] = ()) -> Way | None:
    """With what he wears, and what lies in the treasury if he stands where he can take it."""
    f = m.f
    worn = [game_tables.item(i) for i in f.worn(c).values() if i > 0]
    stored = [game_tables.item(i) for i in f.treasury if i > 0] if at_home(m, c) else []
    return great_spells.cheapest_way(spell, game_tables.kind(c.unit.kind), f.skill(c), smiths, worn, stored)


def gems(w: Way) -> Counter:
    """For all the casts that he is told, or for one."""
    casts = max(1, TESTED[w.spell.name].casts)
    return Counter({p: n * casts for p, n in w.gems_to_cast.items() if n})


def has_gems(m: Month, c: Commander, w: Way) -> bool:
    """Whether he carries enough, or finds it at home when others want as much."""
    own, stored = m.f.battle_gems(c), m.f.gems if at_home(m, c) else {}
    return all(own.get(p, 0) + stored.get(p, 0) // CASTERS >= n for p, n in gems(w).items())


def best(m: Month, c: Commander) -> Way | None:
    """The strongest that he could cast now."""
    kept = m.__dict__.setdefault("great ways", {})
    key = c.number, len(m.given)
    if key not in kept:
        kept[key] = next((w for s in known(m) if (w := way(m, c, s)) and has_gems(m, c, w)), None)
    return kept[key]


def worth(m: Month, c: Commander) -> float:
    w = best(m, c)
    return TESTED[w.spell.name].gold if w else 0.0


def equip(m: Month, c: Commander) -> None:
    w = best(m, c) if at_home(m, c) else None
    if not w:
        return
    for i in w.boosters:
        m.do({"do": "equip", "who": c.number, "item": i.number}, quiet=True)
    own = m.f.battle_gems(c)
    for path, n in gems(w).items():
        if (more := min(n - own.get(path, 0), m.f.gems.get(path, 0))) > 0:
            m.do({"do": "give gems", "who": c.number, "path": path, "gems": more}, quiet=True)


def script(m: Month, c: Commander) -> tuple[list[int], int] | None:
    w = best(m, c)
    if not w or not TESTED[w.spell.name].casts:
        return None
    return [w.spell.number] * TESTED[w.spell.name].casts, great_spells.place(w.spell)


def forge(m: Month, smith: Commander) -> bool:
    """A booster with which one more of our mages would cast a stronger great spell than he can now, as long as we have fewer casters than were ever tried."""
    f = m.f
    if not known(m) or f.why_not(smith, order_codes.FORGE):
        return False
    able, mages = f.skill(smith), [c for c in situation.present(m.view) if game_tables.kind(c.unit.kind).mage]
    lying = m.memory.get("boosters", {}).get(str(f.turn), [])                       # what others make this month
    for spell in known(m):
        ways = [w for c in mages if (w := way(m, c, spell, [able]))]
        ready = sum(not w.to_forge for w in ways)
        if ready >= CASTERS:
            return False
        for w in sorted((w for w in ways if w.to_forge), key=lambda w: sum(w.gems_to_forge.values())):
            for i in w.to_forge:
                if i.number in lying or i.level > f.research["Construction"] or any(able.get(p, 0) < n for p, n in i.needs.items()):
                    continue
                left = Counter(f.gems) - Counter(i.price(f.nation))
                if all(f.gems.get(p, 0) >= n for p, n in i.price(f.nation).items()) and all(left[p] >= n for p, n in gems(w).items()):
                    if m.do({"do": "forge", "who": smith.number, "item": i.number}):
                        m.memory["boosters"] = {str(f.turn): [*lying, i.number]}
                        return True
    return False
