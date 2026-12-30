"""What would make our god win more fights: arms that somebody forges for him, and spells on himself that we could learn.

    arm(m)          # give him what lies ready, send him home for it, or have a piece forged
    goals(m)        # what research could do for him, for research.py

Everything goes by one number, `prospects`: the lands that a month of his fights wins us, by the forecast of the attack plan, less the danger to his
life. So a cuirass counts for a god who goes alone, and also for one who stays behind men who may lose. A piece is worth what it adds to that for
`MONTHS` months, and it costs the fights he misses while he fetches it.
"""
from __future__ import annotations

from collections import Counter

from ...battles.quick_battle import drawn
from ...dominions import game_tables, order_codes
from ...dominions.order_file import Commander
from ..questions import commander_skills, fight_outcome, fighting_god, situation, spells, unit_strength
from . import god_life, land_worth, win_chances
from .march_range import Range
from .month import Month

MONTHS = 6                      # for so long a piece is reckoned to serve him, a guess: later the easy lands are gone
LEAST = 0.03                    # a smaller rise is not worth gems or a mage's month
VALUE = 50                      # what a land more in a month counts for in research.py, where a good battle spell counts 5 to 10
HANDS = {"shield": 1, "one-handed weapon": 1, "two-handed weapon": 2}


def prospects(m: Month, god: Commander, items: tuple[int, ...] = (), casts: tuple[str, ...] = ()) -> float:
    """How many lands a month of his fights brings, less what it stakes of his life in lands, if he had these *items* and knew these spells, too.
    He does what is best in each land: he goes alone, beside our strongest army, or not at all. We choose his fights, one a month, so only the best
    lands on our border count, one for each month."""
    v, lands, worth_of = m.view, god_life.border(m), land_worth.worth(m)
    him, shielded = (fighting_god.stands(v, god, items, casts, men) for men in (False, True))
    men = next((team for army in commander_skills.armies(v, 1) if (team := [c for c in army if c is not god])), [])
    soldiers, heads = unit_strength.soldiers(v, men), Counter(fighting_god.stands(v, c) for c in men)
    might, size = unit_strength.army(v, men), sum(soldiers.values()) + len(men)
    health = sum(n * game_tables.kind(k).health for k, n in soldiers.items())

    def chance(foe: win_chances.Foe, line: list, many: int, might: float) -> float:
        t = win_chances.against(m, fight_outcome.Army(might, Counter(), line, many), foe)
        return t.curve.chance(t.odds, men=many)

    def by_himself(foe: win_chances.Foe, kind: int) -> tuple[win_chances.Target, float]:
        t = win_chances.against(m, fight_outcome.Army.by_himself(kind), foe)
        return t, t.curve.chance(t.odds, men=1)

    best_of, whole = [], 0.0
    for n in lands:
        foe = win_chances.Foe.of(m, n)
        t, alone = by_himself(foe, him)
        worth, life = worth_of(t), god_life.life(m, god)
        best = max(0.0, alone * worth - fighting_god.dies(alone) * life)
        if soldiers:
            without = chance(foe, drawn(soldiers, heads), size, might)
            beside = chance(foe, drawn(soldiers, heads + Counter({shielded: 1})), size + 1, might + unit_strength.worth(shielded))
            weak = alone if shielded == him else by_himself(foe, shielded)[1]
            best = max(best, (beside - without) * worth - fighting_god.dies(weak, beside, health) * life)
        best_of, whole = [*best_of, best], whole + worth
    fights = sorted(best_of, reverse=True)[:MONTHS]
    return sum(fights) / len(fights) / (whole / len(lands)) if whole else 0.0


def is_arms(item: game_tables.Item) -> bool:
    """Nothing that makes him berserk at once: he would leave his men and run at the enemy, where he falls."""
    return (item.slot in ("armor", "helmet") or item.slot in HANDS) and not item.frenzied


def has_room(god: Commander, carried: list[int], item: game_tables.Item) -> bool:
    slots, used = game_tables.kind(god.unit.kind).slots, Counter()
    for i in [*map(game_tables.item, carried), item]:
        used["hand" if i.slot in HANDS else i.slot] += HANDS.get(i.slot, 1)
    return all(n <= slots.get(slot, 0) for slot, n in used.items())


def pays(rise: float, now: float, away: int) -> bool:
    """Whether a piece brings more lands than the months it takes him out of the war cost."""
    return rise >= LEAST and rise * (MONTHS - away) > now * away


def payable(m: Month, item: game_tables.Item) -> bool:
    return all(m.f.gems.get(p, 0) >= n for p, n in item.price(m.f.nation).items())


def craftsmen(m: Month, *spared: Commander) -> list[Commander]:
    """Who could forge something this month, without those *spared*."""
    away = {c.number for c in spared}
    return [c for c in situation.present(m.view) if c.number not in away | m.moved and not m.f.army(c) and not m.f.why_not(c, order_codes.FORGE)]


def forges(m: Month, c: Commander, item: game_tables.Item) -> bool:
    return all(m.f.levels(c).get(p, 0) >= n for p, n in item.needs.items())


def smith_for(m: Month, item: game_tables.Item, smiths: list[Commander]) -> Commander | None:
    """Who has the paths for it and the least other magic."""
    return min((c for c in smiths if forges(m, c, item)), key=lambda c: sum(m.f.levels(c).values()), default=None)


def best_piece(m: Month, god: Commander, ready: list[int], lot: list[game_tables.Item]) -> tuple[float, game_tables.Item | None]:
    """How much the best of *lot* adds to his prospects, beside what he wears and what lies *ready* for him."""
    carried = [*m.f.worn(god).values(), *ready]
    lot = [i for i in lot if has_room(god, carried, i)]
    now = prospects(m, god, tuple(ready)) if lot else 0.0
    return max(((prospects(m, god, (*ready, i.number)) - now, i) for i in lot), key=lambda x: x[0], default=(0.0, None))


def ready_for(m: Month, god: Commander) -> list[int]:
    """The arms in the treasury that he can use, each beside those before it."""
    out, now = [], prospects(m, god)
    for i in m.f.treasury:
        if is_arms(game_tables.item(i)) and has_room(god, [*m.f.worn(god).values(), *out], game_tables.item(i)):
            if (then := prospects(m, god, (*out, i))) > now:
                out, now = [*out, i], then
    return out


def arm(m: Month) -> None:
    f, v = m.f, m.view
    god = fighting_god.awake(v)
    if not god or god.number in m.moved or f.army(god) or not god_life.border(m):
        return
    here, go = god.unit.province, Range(m)
    ready = ready_for(m, god)
    if v.reports[here].lab:
        for i in ready:
            m.do({"do": "equip", "who": god.number, "item": i})
        ready = []
    ways = [(go.paths(n, [god])[here], n) for n in v.mine if v.reports[n].lab and here in go.paths(n, [god])]
    if not ways:
        return
    (steps, first), _ = min(ways)
    away, now = max(0, 2 * steps - 1), prospects(m, god)                  # home, and back to the border, where the last step is an attack
    fetch = bool(ready) and pays(prospects(m, god, tuple(ready)) - now, now, away)
    known = [i for i in game_tables.items() if is_arms(i) and 0 < i.level <= f.research["Construction"] and (not i.nations or f.nation in i.nations) and payable(m, i)]
    smiths = craftsmen(m, god)
    rise, piece = best_piece(m, god, ready, [i for i in known if any(forges(m, c, i) for c in smiths)])
    if piece and pays(rise, now, 0 if fetch else away):
        smith = smith_for(m, piece, smiths)
        if m.do({"do": "forge", "who": smith.number, "item": piece.number}):
            m.moved.add(smith.number)
    elif not fetch:                                                         # nobody else can: he forges it himself, which takes one month more
        rise, piece = best_piece(m, god, ready, [i for i in known if forges(m, god, i) and not any(forges(m, c, i) for c in smiths)])
        if piece and pays(rise, now, away + 1):
            if not steps:
                if m.do({"do": "forge", "who": god.number, "item": piece.number}):
                    m.moved.add(god.number)
                return
            fetch = True
    if fetch and steps:
        m.all([god], "move", to=first)


def goals(m: Month) -> list[tuple[str, str, int, float]]:
    """(name, school, level, value) of whatever research would make him win more, as far as somebody can use it now."""
    f, god = m.f, fighting_god.awake(m.view)
    if not god or not god_life.border(m):
        return []
    out, now = [], prospects(m, god)
    ready = ready_for(m, god)
    best: dict[int, tuple[float, game_tables.Item | None]] = {}
    lot = [i for i in spells.unforged(m.view) if is_arms(i) and (not i.nations or f.nation in i.nations) and payable(m, i)]
    for level in sorted({i.level for i in lot}):
        best[level] = best_piece(m, god, ready, [i for i in lot if i.level == level])
    out += [(i.name, "Construction", level, VALUE * rise) for level, (rise, i) in best.items() if i and rise >= LEAST]
    for s in spells.unresearched(m.view):
        if s.name in fighting_god.ON_HIMSELF and all(f.levels(god).get(p, 0) >= n for p, n in s.needs.items()):
            if (rise := prospects(m, god, casts=(s.name,)) - now) >= LEAST:
                out.append((s.name, s.school, s.level, VALUE * rise))
    return out
