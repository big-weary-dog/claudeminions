"""Which companies of mercenaries we hire, what we offer them, and when in the month.

Other parts ask the version of this month: `MERCS(m).first()`.
"""
from __future__ import annotations

from .. import gamedata
from ..ask import captains, hired, hiring, means, parties, strength
from . import buying
from .month import Month
from .parts import Part
from .purse import allowance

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
            best = max(free, key=lambda c: c.troops * strength.worth(c.troop))
            price = int(best.troops * max(9, gamedata.gold(best.troop)) * m.dice.uniform(0.8, 1.3))
            if price < f.gold - 100 - m.saving:
                m.do({"do": "bid", "company": best.number, "gold": price, "at": v.home})


@MERCS.version("worth")
class Worth(Leftover):
    """Before our own soldiers: the company that brings most beyond what it costs, a little above the price it asks.
    It gets none of our own soldiers, so the war plan has one more party."""

    def keep(self) -> None:
        self.m.apart = {*self.m.apart, *(c.chief for c in hired.ours(self.m.view) if c.chief)}

    def first(self) -> None:
        m, v = self.m, self.m.view
        at = hired.arrival(v)
        if at is None or v.home not in v.mine or m.f.turn < m.memory.get("no mercs", 0):
            return
        for c in hired.ending(v):
            self.offer(c, at)
        if some := [(gain, -c.number, c) for c in hired.offered(v) if (gain := self.gain(c, c.price)) > 0]:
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
        return None if self.m.f.provinces[home].commanders else captains.leader(self.m.view, home)

    def gain(self, c, gold: int) -> float:
        """What hiring them for so much brings beyond its price, in gold. Below 0 if we should not."""
        if gold > self.purse() or (hope := hired.hope(c.troop, c.men)).win < LIKELY:
            return -1.0
        return parties.LAND * hope.lands - gold - (self.m.dials.blood - 1) * self.missed(gold)

    def missed(self, gold: int) -> int:
        """The gold's worth of our own soldiers that we would go without. Where resources run out first, that is less than we pay."""
        m, home = self.m, self.m.view.home
        prices, foes = hiring.hiring(m.view, home)["troops"], buying.prey(m, home)
        have, lead = means.left(m.view, home, means.means(m.view, home)), self.lead()
        have = means.beside(have, lead[0]) if lead else have

        def bought(purse: float) -> int:
            return sum(prices[k] * n for k, n in buying.raised(prices, purse, have, m.elite, foes, m.dials.tailor).items())
        return max(0, bought(allowance(m)) - bought(max(0, allowance(m) - gold)))

    def offer(self, c, at: int) -> None:
        """A little more than they ask, or just that if more is not worth it. Our own company stays where it is."""
        more = int(c.price * (1 + self.m.dice.uniform(*MORE)))
        if gold := next((x for x in (more, c.price) if self.gain(c, x) > 0), 0):
            self.m.do({"do": "bid", "company": c.number, "gold": gold, "at": at})
