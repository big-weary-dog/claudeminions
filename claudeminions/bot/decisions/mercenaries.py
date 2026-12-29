"""Which companies of mercenaries we hire, what we offer them, and when in the month.

Other parts ask the version of this month: `MERCS(m).first()`.
"""
from __future__ import annotations

from ...dominions import game_tables
from ..questions import army_future, commander_skills, good_parties, land_production, mercenary_value, recruitable_units, unit_strength
from . import choose_soldiers
from .budget import allowance
from .month import Month
from .swappable_parts import Part

LIKELY = 0.6                    # the chance to beat a garrison alone that a company must have: the forecasts are kind to archers
MORE = 0.05, 0.4                # what we add to the price they ask, as a share: others may bid too, and equal bids are drawn lots for

MERCS = Part("mercenaries", "which companies to hire, for how much, and whether before or after our own soldiers", scores="Recruiting")


@MERCS.version("leftover")
class Leftover:
    """After everything else, now and then: whoever is strongest, for about what such soldiers cost elsewhere."""

    def __init__(self, m: Month):
        self.m = m

    def keep(self) -> None:
        """Before soldiers without a leader are dealt out."""

    def first(self) -> None:
        """Before our own soldiers are bought."""

    def last(self) -> None:
        """After them."""
        m, f, v = self.m, self.m.f, self.m.view
        free = [c for c in v.companies if c.employer < 0 and c.troop and c.troops and c.number not in f.bids]
        if free and v.home in v.mine and f.turn >= m.memory.get("no mercs", 0) and m.chance(
                max(m.temper.mercs, 0.95 if f.gold - m.saving > 400 or f.turn < 5 and f.gold > 400 else 0)):
            best = max(free, key=lambda c: c.troops * unit_strength.worth(c.troop))
            price = int(best.troops * max(9, game_tables.gold(best.troop)) * m.dice.uniform(0.8, 1.3))
            if price < f.gold - 100 - m.saving:
                m.do({"do": "bid", "company": best.number, "gold": price, "at": v.home})


@MERCS.version("none")
class Nobody(Leftover):
    """None at all. The test games play this: a company on offer is luck, and hides how well a nation expands by itself."""

    def last(self) -> None:
        """Nobody is hired."""


@MERCS.version("worth")
class Worth(Leftover):
    """Before our own soldiers: the company that brings most beyond what it costs, a little above the price it asks.
    It gets none of our own soldiers, so the war plan has one more party."""

    def keep(self) -> None:
        self.m.apart = {*self.m.apart, *(c.chief for c in mercenary_value.ours(self.m.view) if c.chief)}

    def first(self) -> None:
        m, v = self.m, self.m.view
        at = mercenary_value.arrival(v)
        if at is None or v.home not in v.mine or m.f.turn < m.memory.get("no mercs", 0):
            return
        for c in mercenary_value.ending(v):
            self.offer(c, at)
        if some := [(gain, -c.number, c) for c in mercenary_value.offered(v) if (gain := self.gain(c, c.price)) > 0]:
            self.offer(max(some)[2], at)

    def last(self) -> None:
        """Nothing is left to do."""

    def purse(self) -> int:
        """What we could offer: not what is saved for a building, nor the price of a captain where none is coming."""
        lead = self.lead()
        return self.m.f.gold - self.m.saving - (lead[1] if lead else 0)

    def lead(self) -> tuple[int, int] | None:
        """The captain we would still hire at the capital, as (type, gold)."""
        home = self.m.view.home
        return None if self.m.f.provinces[home].commanders else commander_skills.leader(self.m.view, home)

    def gain(self, c, gold: int) -> float:
        """What hiring them for so much brings beyond its price, in gold. Below 0 if we should not. Soldiers of our own whom we go without count
        with all they would win, for they stay when the company leaves."""
        if gold > self.purse() or (hope := mercenary_value.hope(c.troop, c.men)).win < LIKELY:
            return -1.0
        return good_parties.LAND * hope.lands - gold - (self.m.dials.blood - 1) * self.missed(gold)

    def missed(self, gold: int) -> int:
        """The gold's worth of our own soldiers that we would go without. Where resources run out first, that is less than we pay."""
        m, home = self.m, self.m.view.home
        prices = choose_soldiers.useful(recruitable_units.hiring(m.view, home)["troops"])
        have, lead = land_production.left(m.view, home, land_production.means(m.view, home)), self.lead()
        have = land_production.beside(have, lead[0]) if lead else have

        ours, head = army_future.force(m.view), army_future.chief(m.view)
        likes = army_future.each(ours, prices, head, army_future.foes(m.view, m.dials, ours, head), prices)

        def bought(purse: float) -> int:
            return sum(prices[k] * n for k, n in choose_soldiers.Offer.of(prices, have, likes).lot(purse).items())
        return max(0, bought(allowance(m)) - bought(max(0, allowance(m) - gold)))

    def offer(self, c, at: int) -> None:
        """A little more than they ask, or just that if more is not worth it. Our own company stays where it is."""
        more = int(c.price * (1 + self.m.dice.uniform(*MORE)))
        if gold := next((x for x in (more, c.price) if self.gain(c, x) > 0), 0):
            self.m.do({"do": "bid", "company": c.number, "gold": gold, "at": at})
