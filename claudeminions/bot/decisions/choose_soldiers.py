"""Which soldiers to buy with what a land can raise."""
from __future__ import annotations

from dataclasses import dataclass

from ...battles import matchups, unit_roles
from ...dominions import game_tables
from ..questions import garrisons, good_parties, land_production, recruitable_units, unit_strength
from ..questions.land_production import Means
from .month import Month

MOST_A_MONTH = 120          # soldiers from one province
BATTLES, BATTLES_ONCE = 3.4, 1.2        # battles that a soldier fights by month 13, counted on 17,772 and 2,162 soldiers bought in months 2 to 6 of 216
                                        # recorded games: most, and those who go home after one (`good_parties.single_use`)


def best_lot(view, province: int, purse: int, taste: float = 0.0, have: Means | None = None,
             foes: matchups.Army | None = None, tailor: float = 1.0) -> dict[int, int]:
    """The lot worth most for its gold that this province can really raise this month, beside those in its queue: {type: number}."""
    free = land_production.left(view, province, have or land_production.means(view, province))
    return raised(recruitable_units.hiring(view, province)["troops"], purse, free, taste, foes, tailor)


def liked(prices: dict[int, int], foes: matchups.Army | None = None, tailor: float = 1.0) -> tuple[list, dict[int, float]]:
    """Whom it is worth raising from *prices*, as (kind, gold), and how much each is liked. *foes* are who they will meet: against
    archers a shield is worth its price, against giants a pike is. *tailor* says how much that counts, from 0 to 1. Whoever rides counts
    with the beast and the rest of its crew either way: `mounted` and `merit` both have them in."""
    can = [(game_tables.kind(k), price) for k, price in prices.items()
           if game_tables.kind(k).map_move and "poisoncloud" not in game_tables.kind(k).abilities]        # a hydra poisons whoever stands beside it
    tailor *= bool(foes)
    good = {k.number: unit_strength.mounted(k.number) ** (1 - tailor) * ((unit_roles.counts(k.number) * matchups.merit(k.number, foes)) ** tailor if tailor else 1) for k, _ in can}
    best = max(good.values(), default=0)
    return [x for x in can if good[x[0].number] > 0.06 * best], good         # who only gets in the way is left out


@dataclass
class Offer:
    """Whom a land can raise this month: the types, what each costs and is worth to us, and the means they share."""
    kinds: list[game_tables.Kind]
    prices: list[int]
    likes: list[float]
    have: Means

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
        """The most worth that a gold piece can buy here."""
        return max((like / max(1, price) for like, price in zip(self.likes, self.prices)), default=0.0)


def offer(prices: dict[int, int], have: Means, taste: float = 0.0, foes: matchups.Army | None = None, tailor: float = 1.0) -> Offer:
    """What *prices*, {type: gold}, and these means offer.

    *taste*, from 0 to 1, shifts it towards few and good. *foes* and *tailor* are as for `liked`.
    Whoever goes home after one battle is worth that one battle, against the several that the others fight for the same gold.
    """
    can, good = liked(prices, foes, tailor)
    # the rule of one battle was lost once when this line was rewritten: see "one-battle" in docs/bot/findings.md
    likes = [good[k.number] ** (1 + 0.4 * taste) * (BATTLES_ONCE / BATTLES if good_parties.single_use(k.number) else 1) for k, _ in can]
    return Offer([k for k, _ in can], [price for _, price in can], likes, have)


def raised(prices: dict[int, int], purse: float, have: Means, taste: float = 0.0, foes: matchups.Army | None = None, tailor: float = 1.0) -> dict[int, int]:
    """The lot worth most that this gold and these means can raise, from *prices*: {type: gold}.

    Gold is the only price. Resources, recruitment points and holy points lapse with the month, so they are limits and cost nothing:
    whoever needs much of them is only passed over where they raise something better for others.
    No more than half of them shoot, because somebody has to stand in front, wherever somebody who does can be raised.
    What gold could buy in another land instead is weighed in raise_soldiers.py.
    """
    return offer(prices, have, taste, foes, tailor).lot(purse)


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


def prey(m: Month, n: int) -> dict[int, float]:
    """Who soldiers from here are likely to meet: those whom the plan that waits for them attacks, or else those we gather for elsewhere."""
    return garrisons.prey(m.view, n, m.awaited.get(n) or (m.memory.get("massing") or [0])[0])
