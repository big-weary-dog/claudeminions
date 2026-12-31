"""What mages do besides reading: summon, forge, or search for magic sites, see search_sites.py."""
from __future__ import annotations

from ...dominions import game_tables, order_codes
from ...dominions.order_file import Commander
from ...battles import fort_sieges
from ..questions import fighting_god, mage_value, magic_sites, options, situation, unit_strength
from . import arming, battle_mages, research, search_sites, sieges
from .month import Month
from .swappable_parts import Part


def scholars_item(m: Month, c: Commander) -> bool:
    """Forge something that helps a mage to study, as long as somebody can use one."""
    f = m.f
    if f.why_not(c, order_codes.FORGE):
        return False
    helps = lambda i: i > 0 and "researchbonus" in game_tables.item(i).abilities                            # noqa: E731
    readers = sum(game_tables.kind(x.unit.kind).mage and bool(m.view.reports.get(x.unit.province)) for x in f.commanders)
    have = sum(map(helps, f.treasury)) + sum(helps(i) for x in situation.present(m.view) for i in f.worn(x).values()) + m.memory.get("forging", {}).get(str(f.turn), 0)
    if have >= readers:
        return False
    levels = f.levels(c)
    can = [i for i in game_tables.items() if 0 < i.level <= f.research["Construction"] and not i.nations and i.abilities.get("researchbonus", 0) > 3
           and all(levels.get(p, 0) >= n for p, n in i.needs.items()) and all(f.gems.get(p, 0) >= n for p, n in i.price(f.nation).items())]
    best = max(can, key=lambda i: i.abilities["researchbonus"] / sum(i.price(f.nation).values()), default=None)
    if best and m.do({"do": "forge", "who": c.number, "item": best.number}):
        m.memory["forging"] = {str(f.turn): m.memory.get("forging", {}).get(str(f.turn), 0) + 1}
        return True
    return False


DISTANT_SEARCH = Part("distant_search", "for which paths mages look for magic sites from afar, by a ritual", usual="worth it")


@DISTANT_SEARCH.version("all")
def all_paths(m: Month, c: Commander, spell: game_tables.Spell, land: int) -> bool:
    """Every path in every land, once."""
    return True


@DISTANT_SEARCH.version("worth it")
def worth_it(m: Month, c: Commander, spell: game_tables.Spell, land: int) -> bool:
    """Only if the gems he may find are worth more than the month of study and the gems it takes. A path whose gems lie unused is not."""
    path = next(iter(spell.needs))
    return search_sites.worth(m, land, {path: magic_sites.DEEPEST}) > mage_value.research(game_tables.kind(c.unit.kind)) + spell.gems * search_sites.price(m, path)


def look_from_afar(m: Month, c: Commander) -> bool:
    """Cast a ritual that finds magic sites, once for each path and province."""
    f, v, seen = m.f, m.view, m.memory.setdefault("divined", [])
    if f.why_not(c, order_codes.CAST):
        return False
    levels = f.levels(c)
    for s in f.rituals:
        path = next(iter(s.needs), "")
        if s.name not in research.SEARCHES or any(levels.get(p, 0) < n for p, n in s.needs.items()) or f.gems.get(path, 0) < s.gems + 3:
            continue
        way = v.paths(c.unit.province)
        for n in sorted((n for n in v.mine if way.get(n, (99,))[0] <= s.reach and f"{path} {n}" not in seen), key=lambda n: way[n][0]):
            if DISTANT_SEARCH(m, c, s, n) and m.do({"do": "cast", "who": c.number, "spell": s.number, "to": n}, quiet=True):
                seen.append(f"{path} {n}")
                return True
            break
    return False


def hand_out(m: Month) -> None:
    """Scholars' items go to mages who sit in a laboratory without one."""
    f = m.f
    spare = [i for i in f.treasury if i > 0 and game_tables.item(i).abilities.get("researchbonus", 0) > 0]
    for c in f.commanders:
        if not spare:
            break
        if game_tables.kind(c.unit.kind).mage and not f.army(c) and not any(game_tables.item(i).abilities.get("researchbonus") for i in f.worn(c).values() if i > 0):
            if m.do({"do": "equip", "who": c.number, "item": spare[0]}, quiet=True):
                spare.pop(0)


MAGIC = Part("magic", "rituals and forging", keeps=("divined", "forging"))


@MAGIC.version("eager")
def magic(m: Month) -> None:
    """Everyone's `works`, but not a god's who may go to war: the attack plan has him first, and `errands` lets him work if it needs him nowhere."""
    arming.arm(m)
    fighter = fighting_god.awake(m.view)
    for c in m.f.commanders:
        if c is not fighter:
            works(m, c)


def summoned(spell: game_tables.Spell, levels: dict[str, int]) -> dict[int, int]:
    """Whom this ritual brings to a caster of these levels: from 500 on half a one more for each level, from 1000 on so many thousands more for each."""
    path, many = next(iter(spell.needs), ""), spell.shots
    level = levels.get(path, 0)
    if many >= 1000:
        many = many % 1000 + many // 1000 * level
    elif many >= 500:
        many = many - 500 + level // 2
    return {spell.amount: max(1, many)}


def gain(m: Month, spell: game_tables.Spell, c: Commander) -> float:
    """What a summoning brings, on the scale of the war plan: how the creatures fight, and how much sooner a rival's walls fall to them. Off go the
    gems and the mage's month, both counted as research. Beings that he could not lead himself are worth nothing."""
    creatures = summoned(spell, m.f.levels(c))
    kind, study = game_tables.kind(spell.amount), mage_value.research(game_tables.kind(c.unit.kind))
    if not kind.map_move or kind.needs_leader_for and not kind.leads and situation.leads_summoned(m.view, c, kind.needs_leader_for) < sum(creatures.values()):
        return -1.0
    fights = sum(unit_strength.worth(k) * n for k, n in creatures.items()) / unit_strength.WORTH_OF_GOLD * m.soldier_worth
    walls = sieges.worth_at_walls(m, c.unit.province, fort_sieges.pull(creatures))
    month = game_tables.gold(c.unit.kind, True) * battle_mages.STUDY / m.dials.months
    gems = spell.gems * search_sites.price(m, next(iter(spell.needs))) / max(1, study) * month
    return fights + walls - gems - month


def summon(m: Month, c: Commander) -> bool:
    """The ritual that brings the most, if it is worth his month and the gems."""
    if m.f.why_not(c, order_codes.CAST):
        return False
    known = next((r["spells"] for r in options.commander_options(m.view, c)["can"] if r["do"] == "cast"), [])
    calls = [s for s in map(lambda s: game_tables.spell(s["id"]), known) if s.reach == 0 and s.effect == research.SOLDIERS and s.needs and s.amount > 0]
    best = max(calls, key=lambda s: gain(m, s, c), default=None)
    if not best or gain(m, best, c) <= 0 or not m.do({"do": "cast", "who": c.number, "spell": best.number}):
        return False
    if m.memory.get("sappers"):                  # those who are bought after them find less to do
        m.memory["sappers"] = {n: steps[round(fort_sieges.pull(summoned(best, m.f.levels(c))) / sieges.PULLS):] or [0.0]
                               for n, steps in m.memory["sappers"].items()}
    return True


def works(m: Month, c: Commander) -> None:
    """A summoning if it is worth it, else an item or a ritual in the laboratory, else a look around for magic sites."""
    here = c.unit.province
    if c.number in m.moved or m.f.army(c) or here not in m.view.mine or set(m.f.levels(c)) <= {"holy"}:
        return
    if summon(m, c) or m.view.reports[here].lab and (scholars_item(m, c) or look_from_afar(m, c)):
        m.moved.add(c.number)
        return
    search_sites.SITE_SEARCH(m, c)
