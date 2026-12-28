"""The month's soldiers in all our lands, from one purse.

Each land has its own resources, recruitment points and holy points, and they lapse with the month. Only the gold is shared. So a gold piece goes
wherever it buys most: to the capital until its good soldiers run out, then to the people of conquered lands, and to dear soldiers last.

It can also be kept, but only for next month, and only as far as next month's income will not pay for soldiers who are worth more than those that
are left to buy now. So a mammoth in month 1 does not cost us the Warriors of month 2, and later nothing is kept.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace

from ...dominions import game_tables
from ..questions import commander_skills, recruitable_units, situation
from ..questions.borders import quiet
from ..questions.land_production import Means, beside, in_time, income, late, left, means, places
from . import assign_leaders
from .budget import SURE, allowance
from .choose_soldiers import MOST_A_MONTH, Offer, offer, prey
from .month import Month

HALVINGS = 12               # of the worth of gold, until it is known well enough


@dataclass
class Lot:
    """What we could buy in one land, and what it costs with its captain."""
    troops: dict[int, int] = field(default_factory=dict)
    captain: int = 0
    gold: int = 0
    worth: float = 0.0


@dataclass
class Land:
    """A land that can raise soldiers. In a fort they may wait for a captain, elsewhere somebody has to lead them at once."""
    number: int
    offer: Offer
    room: int = MOST_A_MONTH                        # how many could be led there
    waiting: int = 0                                # who stands there without a captain
    fewest: int = 0                                 # soldiers that have to come together, or it is not worth it
    captain: tuple[int, int, int] | None = None     # who could be hired to lead them: (type, gold, how many he leads)
    after: Offer | None = None                      # what is on offer once he is equipped

    def lot(self, purse: float, gold_worth: float) -> Lot:
        """The best for so much gold at most, where a gold piece could bring *gold_worth* elsewhere."""
        ways = [(self.offer, self.room, 0, 0)]
        if self.captain and self.after:
            who, price, leads = self.captain
            ways.append((self.after, self.room + leads, who, price))
        best, gain = Lot(), 0.0
        for on_offer, room, who, price in ways:
            troops = on_offer.lot(purse - price, gold_worth, min(MOST_A_MONTH, room - self.waiting))
            if not troops or sum(troops.values()) + self.waiting < self.fewest:
                continue
            lot = Lot(troops, who, on_offer.gold(troops) + price, on_offer.worth(troops))
            if lot.worth - gold_worth * lot.gold > gain:
                best, gain = lot, lot.worth - gold_worth * lot.gold
        return best


def cost(lots: list[Lot]) -> int:
    return sum(lot.gold for lot in lots)


def worth_of_gold(lands: list[Land], purse: float, least: float = 0.0) -> float:
    """What the last gold piece brings if all these lands share this purse, found by halving. Not below *least*."""
    if not lands or cost([land.lot(purse, least) for land in lands]) <= purse:
        return least
    low, high = least, max(least, *(o.best() for land in lands for o in (land.offer, land.after) if o))
    for _ in range(HALVINGS):
        middle = (low + high) / 2
        if cost([land.lot(purse, middle) for land in lands]) > purse:
            low = middle
        else:
            high = middle
    return high


def share_out(lands: list[Land], purse: float, least: float = 0.0) -> list[Lot]:
    """What to buy in each land, so that all of it together is worth most. A gold piece is worth the same everywhere: as much as the last one
    brings. What is left over by then goes where it still adds most, if that is more than *least* for each gold piece."""
    lots = [land.lot(purse, worth) for worth in [worth_of_gold(lands, purse, least)] for land in lands]
    for _ in lands:
        rest = purse - cost(lots)
        more = [land.lot(lot.gold + rest, least) for land, lot in zip(lands, lots)]
        gains = [new.worth - lot.worth - least * (new.gold - lot.gold) for new, lot in zip(more, lots)]
        i = max(range(len(lands)), key=gains.__getitem__)
        if gains[i] <= 1e-9:
            break
        lots[i] = more[i]
    return lots


def kept_for_next(m: Month, lands: list[Land]) -> float:
    """What a gold piece would bring next month, when the same lands can raise as much again and most of the income has to pay for it."""
    def later(o: Offer, have: Means) -> Offer:
        return replace(o, have=have, likes=[m.dials.patience * like for like in o.likes])
    v, again = m.view, []
    for land in lands:
        have = means(v, land.number)
        again.append(replace(land, offer=later(land.offer, have), after=land.after and later(land.after, beside(have, land.captain[0]))))
    heads = sum(game_tables.gold(k, True) for p in m.f.provinces.values() for k, _ in p.commanders)         # next month wants commanders again
    coming = max(0.0, SURE * income(v) - heads - (SURE * income(v) if m.saving else 0))                     # and a building that we save for takes it all
    return worth_of_gold(lands + again, allowance(m) + coming)


def able(m: Month) -> list[Land]:
    """The lands that can raise soldiers this month."""
    v, out = m.view, []
    for n in sorted(quiet(v), key=lambda n: (n != v.home, n)):
        prices, have = recruitable_units.hiring(v, n)["troops"], left(v, n, means(v, n))
        if not prices or have.arms <= 0 or have.points <= 0:
            continue
        foes = prey(m, n)
        land = Land(n, offer(prices, have, m.elite, foes, m.dials.tailor))
        if not v.reports[n].fort:
            queue = m.f.provinces[n]
            heads = [game_tables.kind(k) for k, _ in queue.commanders]
            land.room = (sum(k.leads for k in heads if k.leads >= commander_skills.CAPTAIN)
                         + sum(max(0, assign_leaders.room(c) - len(situation.led(v, c))) for c in commander_skills.staying(v, n, m.on_site)))
            land.waiting, land.fewest = len(situation.idle_troops(v, n)) + len(queue.troops), m.dials.locals_lot
            if places(v, n) > sum(k.place for k in heads) and (lead := commander_skills.leader(v, n)):
                land.captain, land.after = (*lead, game_tables.kind(lead[0]).leads), offer(prices, beside(have, lead[0]), m.elite, foes, m.dials.tailor)
        out.append(land)
    return out


def soldiers(m: Month) -> None:
    """Buy them, for all the gold that is not kept for a building. Says in `Month.unspent` why gold is left."""
    f, v = m.f, m.view
    forts = [n for n in v.mine if v.reports[n].fort]
    for n in forts:                                                     # whoever would wait for months makes room for others
        if slow := late(v, n):
            m.do({"do": "unhire", "at": n, "troops": {str(k): many for k, many in slow.items()}}, quiet=True)
    lands, purse = able(m), allowance(m)
    lots, kept = share_out(lands, purse, kept_for_next(m, lands)), False
    if cost(lots) < purse:
        kept = cost(share_out(lands, purse)) > cost(lots)
    for land, lot in zip(lands, lots):
        if lot.captain:
            m.do({"do": "hire", "at": land.number, "commanders": {str(lot.captain): 1}})
        if lot.troops:
            m.do({"do": "hire", "at": land.number, "troops": {str(k): many for k, many in lot.troops.items()}})
            f.line_up(land.number, in_time(v, land.number, means(v, land.number)))
    for n in forts:                                                     # how many wait, for `assign_leaders` next month
        have = means(v, n)
        f.line_up(n, in_time(v, n, have))
        m.memory.setdefault("queued", {})[str(n)] = [round(have.arms), round(have.points), len(f.provinces[n].troops)]
    alone = any(not land.captain and land.room <= land.waiting for land in lands)
    m.unspent = ("" if cost(lots) >= purse else "kept for better soldiers next month" if kept else
                 "no captain for more soldiers" if alone else "nobody left to raise")
