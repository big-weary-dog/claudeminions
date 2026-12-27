"""How the soldiers in a land are dealt out among the commanders there, before the war plan sends anybody anywhere.

An army larger than its fight asks for could be two armies that take two lands. Whether that pays depends on what lies around, so nobody
sets a size for it here: each deal is judged by the plan that the armies would then have, in the gold that `choose_attacks.altogether` counts.
"""
from __future__ import annotations

from collections import Counter
from copy import copy, deepcopy

from ...dominions import game_tables
from ...dominions.order_file import Commander, Unit
from ..questions import commander_skills, leaderless_soldiers, situation, unit_strength
from . import army_moves, assign_leaders, choose_attacks, land_worth, play_out_options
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
    kind = game_tables.kind(u.kind)
    return not kind.undead and not kind.magical and kind.map_move > 0


def dealers(m: Month, armies: Armies) -> dict[int, list[Commander]]:
    """The lands where soldiers could change hands, the largest army first, each with the commanders who could take some: first those who have
    soldiers, then who can lead most. Whoever has their orders is left out with all their soldiers, and so are hired companies."""
    hired = {x.leader for x in m.view.companies if x.employer == m.f.nation}
    out = {}
    for n in m.view.mine:
        heads = [c for c in assign_leaders.heads(m, n) if c.unit.kind not in hired and all(map(plain, armies.get(c.number, ())))]
        if len(heads) > 1 and any(c.number in armies for c in heads):
            out[n] = sorted(heads, key=lambda c: (c.number not in armies, -leaderless_soldiers.room(c), c.number))
    might = lambda n: sum(unit_strength.worth(u.kind) for c in out[n] for u in armies.get(c.number, ()))             # noqa: E731
    return dict(sorted(out.items(), key=lambda x: (-might(x[0]), x[0])))


def dealt(men: list[Unit], heads: list[Commander], shares: tuple[int, ...]) -> Armies | None:
    """These soldiers in lots as strong as the *shares* say, or None if the leaders cannot lead so many. Each type is dealt out by itself, so
    whoever gets archers gets a part of the screen in front of them as well. Horses and crews go with their riders and take no place."""
    lots: Armies = {c.number: [] for c in heads}
    share, room, might = {c.number: s for c, s in zip(heads, shares)}, {c.number: leaderless_soldiers.room(c) for c in heads}, Counter()
    types: Counter = Counter()
    for u in sorted(situation.counted(men), key=lambda u: (-unit_strength.mounted(u.kind), u.kind, u.number)):
        able = [n for n in share if len(lots[n]) < room[n]]
        if not able:
            return None
        who = min(able, key=lambda n: ((types[n, u.kind] + 1) / share[n], might[n] / share[n]))
        lots[who].append(u)
        types[who, u.kind] += 1
        might[who] += unit_strength.mounted(u.kind)
    return {n: situation.saddled(lot, men) for n, lot in lots.items()}


def deals(armies: Armies, heads: list[Commander], men: list[Unit] = ()) -> list[Armies]:
    """A few other ways to deal out the soldiers of these commanders, and *men* whom nobody leads."""
    men, out = [*(u for c in heads for u in armies.get(c.number, ())), *men], []
    seen = [_types({c.number: armies.get(c.number, []) for c in heads})]
    for shares in (*SHARES, *((1,) * k for k in range(3, len(heads) + 1))):
        lots = dealt(men, heads, shares) if len(shares) <= len(heads) else None
        if lots and _types(lots) not in seen:
            seen.append(_types(lots))
            out.append(lots)
    return out


def _types(lots: Armies) -> dict[int, Counter]:
    return {n: Counter(u.kind for u in situation.counted(lot)) for n, lot in lots.items()}


def hand_over(m: Month, heads: list[Commander], lots: Armies) -> None:
    """The orders that make it so. All soldiers of a commander get new places in battle, since they are not the same any more."""
    now = _types({c.number: m.f.army(c) for c in heads})
    changed = [c for c in heads if now[c.number] != _types(lots)[c.number]]
    m.do(*({"do": "dismiss", "who": c.number} for c in changed if now[c.number]),
         *({"do": "gather", "who": c.number, "troops": {str(k): n for k, n in sorted(_types(lots)[c.number].items())}}
           for c in changed if lots[c.number]), quiet=True)
    for c in changed:
        if lots[c.number]:
            army_moves.arrange(m, c)


class Table:
    """What the versions below share: the plan that the armies would have after a deal."""

    def __init__(self, m: Month, teams: list[list[Commander]]):
        self.m, self.armies, self.lands = m, led(m), {}
        self.worth_of, self.levy, self.recall = land_worth.PRIZE(m), choose_attacks.next_levy(m), {}
        if m.temper.split:                                              # who keeps armies together does not mind who leads whom
            self.lands = dealers(m, self.armies)
        self.able = {c.number for team in teams for c in team} | {c.number for heads in self.lands.values() for c in heads}

    def plan(self, armies: Armies) -> tuple[Month, list[choose_attacks.Party], list[choose_attacks.Play]]:
        now = supposed(self.m, armies, self.recall)
        people = [c for c in self.m.f.commanders if c.number in self.able and armies.get(c.number)]
        parties = choose_attacks.gathered(now, _by_land(people), self.levy)
        return now, parties, choose_attacks.WAITING(now, choose_attacks.PLAN(now, parties, self.worth_of))

    def course(self, armies: Armies) -> play_out_options.Course:
        """How the coming months go on paper after this deal."""
        now, parties, plan = self.plan(armies)
        view = self.m.view
        captain = commander_skills.leader(view, view.home) if view.home in view.mine else None
        spare = sum(not armies.get(c.number) for n in view.mine for c in assign_leaders.heads(self.m, n))          # captains who have nobody to lead
        return play_out_options.Course(now, parties, plan, self.worth_of, spare, captain[1] if captain else 0)

    def settle(self, teams: list[list[Commander]], chosen: dict[int, Armies], gold: float) -> list[list[Commander]]:
        """The orders for these deals, and the teams that come of them. *gold* is what they promise."""
        if not chosen:
            return teams
        self.m.promised["dealing"] = gold
        for n, lots in chosen.items():
            hand_over(self.m, self.lands[n], lots)
        return [t for team in commander_skills.armies(self.m.view, 1) if (t := [c for c in team if c.number in self.able])]


@choose_attacks.DEALING.version("weighed")
def weighed(m: Month, teams: list[list[Commander]]) -> list[list[Commander]]:
    """Land by land, the deal whose plan is worth most. As they stand, if nothing beats that."""
    table = Table(m, teams)
    if not table.lands:
        return teams
    armies, chosen = table.armies, {}
    top = as_is = choose_attacks.altogether(tuple(table.plan(armies)[2]))
    for n, heads in table.lands.items():
        for lots in deals(armies, heads):
            if (gold := choose_attacks.altogether(tuple(table.plan(armies | lots)[2]))) > top + A_COIN:
                top, chosen[n] = gold, lots
        armies = armies | chosen.get(n, {})
    return table.settle(teams, chosen, top - as_is)


@choose_attacks.DEALING.version("tested")
def tested(m: Month, teams: list[list[Commander]]) -> list[list[Commander]]:
    """Land by land, the deal that brings most when the next months are played through on paper, and only if it surely beats leaving things
    as they are: see play_out_options.py. In recorded turns nearly all that `weighed` hoped for lay in lands to be taken later, and it did not come."""
    table = Table(m, teams)
    if not table.lands:
        return teams
    armies, chosen, gold = table.armies, {}, 0.0
    for n, heads in table.lands.items():
        if not (some := deals(armies, heads)):
            continue
        if found := play_out_options.better(m, table.course(armies), [table.course(armies | lots) for lots in some]):
            chosen[n] = some[found[0]]
            armies, gold = armies | chosen[n], gold + found[1]
    return table.settle(teams, chosen, gold)


def _by_land(people: list[Commander]) -> list[list[Commander]]:
    return [[c for c in people if c.unit.province == n] for n in sorted({c.unit.province for c in people})]
