"""How the soldiers in a land are dealt out among the commanders there, before the war plan sends anybody anywhere.

An army larger than its fight asks for could be two armies that take two lands. Whether that pays depends on what lies around, so nobody
sets a size for it here: each deal is judged by the plan that the armies would then have, in the gold that `war.altogether` counts.
"""
from __future__ import annotations

from collections import Counter
from copy import copy, deepcopy

from .. import gamedata
from ..ask import captains, companies, strength
from ..orders import Commander, Unit
from . import leading, marches, prizes, war
from .month import Month

SHARES = ((1,), (1, 1), (2, 1), (3, 1), (2, 1, 1))      # who gets how much. More than two even shares are tried as far as there are leaders
A_COIN = 1.0                                            # gold. Two plans that differ by less are the same plan, added up in another order

Armies = dict[int, list[Unit]]                          # the number of a commander, and the soldiers


def supposed(m: Month, armies: Armies, recall: dict) -> Month:
    """The same month with the soldiers dealt out like this. The orders stay as they are, and nothing that planning notes shows in *m*.
    *recall* keeps the forecasts, since most armies are the same from one deal to the next."""
    now, view, orders = copy(m), copy(m.view), copy(m.f)
    orders.army = lambda c: armies.get(c.number, [])
    now.view, now.f, view.orders = view, orders, orders
    now.recall = recall
    now.tried, now.memory, now.dice = [], deepcopy(m.memory), deepcopy(m.dice)
    return now


def led(m: Month) -> Armies:
    """Who leads whom now."""
    return {c.number: army for c in m.f.commanders if (army := m.f.army(c))}


def plain(u: Unit) -> bool:
    """Whether any captain can take over this soldier. The undead and magic beings need a gift, and who cannot walk stays."""
    kind = gamedata.kind(u.kind)
    return not kind.undead and not kind.magical and kind.map_move > 0


def dealers(m: Month, armies: Armies) -> dict[int, list[Commander]]:
    """The lands where soldiers could change hands, the largest army first, each with the commanders who could take some: first those who have
    soldiers, then who can lead most. Whoever has their orders is left out with all their soldiers, and so are hired companies."""
    hired = {x.leader for x in m.view.companies if x.employer == m.f.nation}
    out = {}
    for n in m.view.mine:
        heads = [c for c in leading.heads(m, n) if c.unit.kind not in hired and all(map(plain, armies.get(c.number, ())))]
        if len(heads) > 1 and any(c.number in armies for c in heads):
            out[n] = sorted(heads, key=lambda c: (c.number not in armies, -companies.room(c), c.number))
    might = lambda n: sum(strength.worth(u.kind) for c in out[n] for u in armies.get(c.number, ()))             # noqa: E731
    return dict(sorted(out.items(), key=lambda x: (-might(x[0]), x[0])))


def dealt(men: list[Unit], heads: list[Commander], shares: tuple[int, ...]) -> Armies | None:
    """These soldiers in lots as strong as the *shares* say, or None if the leaders cannot lead so many. Each type is dealt out by itself, so
    whoever gets archers gets a part of the screen in front of them as well."""
    lots: Armies = {c.number: [] for c in heads}
    share, room, might = {c.number: s for c, s in zip(heads, shares)}, {c.number: companies.room(c) for c in heads}, Counter()
    types: Counter = Counter()
    for u in sorted(men, key=lambda u: (-strength.worth(u.kind), u.kind, u.number)):
        able = [n for n in share if len(lots[n]) < room[n]]
        if not able:
            return None
        who = min(able, key=lambda n: ((types[n, u.kind] + 1) / share[n], might[n] / share[n]))
        lots[who].append(u)
        types[who, u.kind] += 1
        might[who] += strength.worth(u.kind)
    return lots


def deals(armies: Armies, heads: list[Commander]) -> list[Armies]:
    """A few other ways to deal out the soldiers of these commanders."""
    men, out = [u for c in heads for u in armies.get(c.number, ())], []
    seen = [_types({c.number: armies.get(c.number, []) for c in heads})]
    for shares in (*SHARES, *((1,) * k for k in range(3, len(heads) + 1))):
        lots = dealt(men, heads, shares) if len(shares) <= len(heads) else None
        if lots and _types(lots) not in seen:
            seen.append(_types(lots))
            out.append(lots)
    return out


def _types(lots: Armies) -> dict[int, Counter]:
    return {n: Counter(u.kind for u in lot) for n, lot in lots.items()}


def hand_over(m: Month, heads: list[Commander], lots: Armies) -> None:
    """The orders that make it so. All soldiers of a commander get new places in battle, since they are not the same any more."""
    now = _types({c.number: m.f.army(c) for c in heads})
    changed = [c for c in heads if now[c.number] != _types(lots)[c.number]]
    m.do(*({"do": "dismiss", "who": c.number} for c in changed if now[c.number]),
         *({"do": "gather", "who": c.number, "troops": {str(k): n for k, n in sorted(_types(lots)[c.number].items())}}
           for c in changed if lots[c.number]), quiet=True)
    for c in changed:
        if lots[c.number]:
            marches.arrange(m, c)


@war.DEALING.version("weighed")
def weighed(m: Month, teams: list[list[Commander]]) -> list[list[Commander]]:
    """Land by land, the deal whose plan is worth most. As they stand, if nothing beats that."""
    armies, worth_of, levy, recall = led(m), prizes.PRIZE(m), war.next_levy(m), {}
    free = {c.number for team in teams for c in team}
    if not m.temper.split or not (lands := dealers(m, armies)):         # who keeps armies together does not mind who leads whom
        return teams

    def value(armies: Armies) -> float:
        now = supposed(m, armies, recall)
        people = [c for c in m.f.commanders if c.number in able and armies.get(c.number)]
        return war.altogether(tuple(war.best(war.PLAN(now, war.gathered(now, _by_land(people), levy), worth_of))))
    able = free | {c.number for heads in lands.values() for c in heads}
    top = value(armies)
    as_is, chosen = top, {}
    for n, heads in lands.items():
        for lots in deals(armies, heads):
            if (gold := value(armies | lots)) > top + A_COIN:
                top, chosen[n] = gold, lots
        armies = armies | chosen.get(n, {})
    if chosen:
        m.promised["dealing"] = top - as_is
    for n, lots in chosen.items():
        hand_over(m, lands[n], lots)
    return [t for team in captains.armies(m.view, 1) if (t := [c for c in team if c.number in able])] if chosen else teams


def _by_land(people: list[Commander]) -> list[list[Commander]]:
    return [[c for c in people if c.unit.province == n] for n in sorted({c.unit.province for c in people})]
