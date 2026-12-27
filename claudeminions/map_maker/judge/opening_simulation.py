"""A toy opening game, played out on the map.

Twelve turns of peaceful land-grab. Every player is the same greedy expander, so
any difference in the outcome is the map's doing (or turn order's, which is why
several orders are played and averaged). It does not model combat, magic or
nations. It exists to catch what static counts miss: dead ends, slow terrain,
being beaten to your own back yard.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..world.model import Border
from .context import SHORE_FACTOR, EvalContext

TURNS = 12
CAPITAL_INCOME = 3.6        # a capital against an average plains province
MARCH = 0.50                # what any nation's starting army takes per turn, however poor
EFFORT = 0.055              # extra conquest per point of income
BASE_COST = 0.80
THRONE_GUARD = 2.5
WINTER = range(9, 12)       # last quarter: passes shut


@dataclass
class Outcome:
    provinces: np.ndarray    # players x turns, averaged over orders
    income: np.ndarray       # players x turns
    boxed: np.ndarray        # fraction of turns with nothing left to take
    thrones: np.ndarray      # thrones taken

    @property
    def final_income(self) -> np.ndarray:
        return self.income[:, -1]


def orders(n: int) -> list[list[int]]:
    base = list(range(n))
    out = [base, base[::-1], base[n // 2:] + base[: n // 2], base[1::2] + base[::2]]
    uniq = []
    for o in out:
        if o not in uniq:
            uniq.append(o)
    return uniq


def simulate(ctx: EvalContext, turns: int = TURNS) -> Outcome:
    n = len(ctx.players)
    runs = [_play(ctx, o, turns) for o in orders(n)] if n else []
    if not runs:
        z = np.zeros((0, turns))
        return Outcome(z, z, np.zeros(0), np.zeros(0))
    return Outcome(*(np.mean([r[k] for r in runs], axis=0) for k in range(4)))


def _play(ctx: EvalContext, order: list[int], turns: int):
    n = len(ctx.players)
    owner = [-1] * ctx.n
    income = [0.0] * n
    budget = [0.0] * n
    count = [1] * n
    thrones, boxed = [0] * n, [0] * n
    frontier: list[dict[int, list[tuple[float, object]]]] = [{} for _ in range(n)]
    worth, throne = ctx.worth.tolist(), set(ctx.thrones)
    wet_home = [q.kind == "water" for q in ctx.players]
    capitals = set(ctx.caps)
    hist_p, hist_i = np.zeros((n, turns)), np.zeros((n, turns))

    def claim(k: int, node: int) -> None:
        owner[node] = k
        for j, kind in ctx.links[node]:
            if owner[j] < 0 and j not in capitals:
                c = ctx.step[node][j] * (1.0 if ctx.wet[j] == wet_home[k] else SHORE_FACTOR)
                frontier[k].setdefault(j, []).append((c, kind))

    for k, q in enumerate(ctx.players):
        claim(k, q.node)
        income[k] = CAPITAL_INCOME

    for t in range(turns):
        winter = t in WINTER
        spin = order[t % n:] + order[: t % n]
        for k in range(n):
            budget[k] += MARCH + EFFORT * income[k]
        active = set(spin)
        stuck = set(spin)
        while active:
            for k in spin:
                if k not in active:
                    continue
                best, key = -1, None
                for j in list(frontier[k]):
                    if owner[j] >= 0:
                        del frontier[k][j]
                        continue
                    ways = [c for c, kind in frontier[k][j]
                            if not (kind is Border.PASS and winter) and not (kind is Border.RIVER and not winter)]
                    if not ways:
                        continue
                    price = BASE_COST * (0.4 + 0.6 * min(ways)) + (THRONE_GUARD if j in throne else 0.0)
                    rank = ((worth[j] + (1.5 if j in throne else 0.0)) / price, -j)
                    if key is None or rank > key:
                        best, key, cost = j, rank, price
                if best < 0:
                    active.discard(k)
                    continue
                stuck.discard(k)
                if cost > budget[k]:
                    active.discard(k)
                    continue
                budget[k] -= cost
                claim(k, best)
                del frontier[k][best]
                income[k] += worth[best]
                count[k] += 1
                thrones[k] += best in throne
        for k in range(n):
            boxed[k] += k in stuck
            budget[k] = min(budget[k], 4.0)      # unused strength does not pile up for ever
            hist_p[k, t], hist_i[k, t] = count[k], income[k]
    return hist_p, hist_i, np.array(boxed) / turns, np.array(thrones, float)
