"""Which soldiers one land raises with its means, once it is known what each of them adds to our armies (questions/army_future.py)."""
from __future__ import annotations

from dataclasses import dataclass

from ...battles import matchups
from ...dominions import game_tables
from ..questions.land_production import Means

MOST_A_MONTH = 120          # soldiers from one province


def useful(prices: dict[int, int]) -> dict[int, int]:
    """Who can go to war beside others: a hydra poisons whoever stands beside it, and some never leave their land."""
    return {k: price for k, price in prices.items() if game_tables.kind(k).map_move and "poisoncloud" not in game_tables.kind(k).abilities}


@dataclass
class Offer:
    """Whom a land can raise this month: the types, what each costs and adds, and the means they share. Gold is the only price: resources,
    recruitment points and holy points lapse with the month, so they are limits and cost nothing."""
    kinds: list[game_tables.Kind]
    prices: list[int]
    likes: list[float]
    have: Means

    @classmethod
    def of(cls, prices: dict[int, int], have: Means, likes: dict[int, float]) -> Offer:
        """*prices* as {type: gold}, *likes* as {type: what one more adds}."""
        some = useful(prices)
        return cls([game_tables.kind(k) for k in some], list(some.values()), [likes[k] for k in some], have)

    def lot(self, purse: float, gold_worth: float = 0.0, most: int = MOST_A_MONTH) -> dict[int, int]:
        """The lot that adds most, {type: number}, where each gold piece could bring *gold_worth* elsewhere. At most so many soldiers."""
        now = {"gold": purse, "resources": self.have.arms, "points": self.have.points, "holy": self.have.holy}
        needs = [{"gold": price, "resources": k.arms, "points": k.points, "holy": k.holy} for k, price in zip(self.kinds, self.prices)]
        gains = [like - gold_worth * price for like, price in zip(self.likes, self.prices)]
        can = [i for i, need in enumerate(needs) if all(x <= max(0, now[what]) for what, x in need.items())]
        use = [i for i in can if gains[i] > 0]
        if not use or most < 1:
            return {}
        if any(matchups.shoots(self.kinds[i].number) for i in use):             # somebody has to stand in front of them, even if he does not pay alone
            use = [i for i in can if gains[i] > 0 or not matchups.shoots(self.kinds[i].number)]
        kinds = [self.kinds[i] for i in use]
        rows = [([needs[i][what] for i in use], max(0, has)) for what, has in now.items()] + [([1] * len(use), most)]
        rows += [([int(k is one) for k in kinds], limit) for one in kinds if (limit := one.value(game_tables.LIMIT)) > 0]
        if not all(matchups.shoots(k.number) for k in kinds):
            rows.append(([1 if matchups.shoots(k.number) else -1 for k in kinds], 0))
        return {k.number: n for k, n in zip(kinds, whole([gains[i] for i in use], rows)) if n}

    def gold(self, lot: dict[int, int]) -> int:
        return sum(price * lot.get(k.number, 0) for k, price in zip(self.kinds, self.prices))

    def worth(self, lot: dict[int, int]) -> float:
        return sum(like * lot.get(k.number, 0) for k, like in zip(self.kinds, self.likes))

    def best(self) -> float:
        """The most that a gold piece can bring here."""
        return max((like / max(1, price) for like, price in zip(self.likes, self.prices)), default=0.0)


Rows = list[tuple[list[float], float]]          # limits: what one of each type takes, and how much there is


def mixture(gains: list[float], rows: Rows) -> list[float]:
    """How many of each type gain most within all limits, if soldiers came in parts: the simplex method."""
    many, own = len(gains), range(len(rows))
    table = [[float(need) for need in needs] + [float(i == j) for j in own] + [float(has)] for i, (needs, has) in enumerate(rows)]
    price, inside = [-gain for gain in gains] + [0.0] * (len(rows) + 1), [many + i for i in own]
    for _ in range(20 * (many + len(rows))):                                    # it takes about as many steps as there are limits
        come = min(range(many + len(rows)), key=lambda j: price[j])
        tight = min(((line[-1] / line[come], i) for i, line in enumerate(table) if line[come] > 1e-9), default=None)
        if price[come] > -1e-9 or tight is None:
            break
        go = tight[1]
        inside[go], table[go] = come, [x / table[go][come] for x in table[go]]
        for line in [line for i, line in enumerate(table) if i != go] + [price]:
            if times := line[come]:
                line[:] = [x - times * y for x, y in zip(line, table[go])]
    found = dict(zip(inside, (line[-1] for line in table)))
    return [found.get(i, 0.0) for i in range(many)]


def whole(gains: list[float], rows: Rows) -> list[int]:
    """The same in whole soldiers: the mixture rounded down, and then up to two of one type make room for as many as fit of another, as long as
    that gains. On recorded purchases this finds 99.9% of the best there is."""
    lot = [int(n + 1e-6) for n in mixture(gains, rows)]
    for needs, has in rows:                                                     # half a man less in front can be a shooter too many
        while sum(need * n for need, n in zip(needs, lot)) > has + 1e-6:
            lot[next(i for i, need in enumerate(needs) if need > 0 and lot[i])] -= 1
    while True:
        free = [has + 1e-6 - sum(need * n for need, n in zip(needs, lot)) for needs, has in rows]
        best, change = 1e-9, None
        for go, some in [(0, 0)] + [(i, n) for i, there in enumerate(lot) for n in range(1, min(2, there) + 1)]:
            room = [has + some * needs[go] for has, (needs, _) in zip(free, rows)]
            for come, gain in enumerate(gains):
                fit = min(has // needs[come] for has, (needs, _) in zip(room, rows) if needs[come] > 0)
                gained = fit * gain - some * gains[go]
                if fit > 0 and gained > best and all(has >= fit * needs[come] for has, (needs, _) in zip(room, rows)):
                    best, change = gained, (go, some, come, int(fit))
        if change is None:
            return lot
        go, some, come, fit = change
        lot[go] -= some
        lot[come] += fit
