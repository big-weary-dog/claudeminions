"""The month's soldiers in all our lands, from one purse, chosen for the armies that they make together with the soldiers we have.

Each land has its own resources, recruitment points and holy points, and they lapse with the month. Only the gold is shared. What one more soldier of
a type is worth is asked of the whole force: the lands it wins in the months to come with him and without him (questions/army_future.py). That
depends on who else is bought, so the answer is asked for again with half of the last purchase in the ranks, and the purchase with which the force
wins most is made.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ...battles import fort_sieges
from ...dominions import game_tables
from ...dominions.order_file import Commander
from ..questions import army_future, commander_skills, recruitable_units, situation, soldiers_needed
from ..questions.land_production import beside, in_time, late, left, means, places
from . import assign_leaders, sieges
from .budget import allowance
from .choose_soldiers import MOST_A_MONTH, Offer, useful
from .many_mages import MAGES, YEAR
from .march_range import Range
from .month import Month
from .swappable_parts import Part

RESTLESS = 30               # unrest from which nobody is raised in a land without a fort
HALVINGS = 12               # of the worth of gold, until it is known well enough
ROUNDS = 3                  # how often the purchase is thought over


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


def worth_of_gold(lands: list[Land], purse: float) -> float:
    """What the last gold piece brings if all these lands share this purse, found by halving. Nothing if there is enough for all."""
    if not lands or cost([land.lot(purse, 0.0) for land in lands]) <= purse:
        return 0.0
    low, high = 0.0, max(o.best() for land in lands for o in (land.offer, land.after) if o)
    for _ in range(HALVINGS):
        middle = (low + high) / 2
        if cost([land.lot(purse, middle) for land in lands]) > purse:
            low = middle
        else:
            high = middle
    return high


def share_out(lands: list[Land], purse: float) -> list[Lot]:
    """What to buy in each land, so that all of it together is worth most. A gold piece is worth the same everywhere: as much as the last one
    brings. What is left over by then goes where it still adds most."""
    lots = [land.lot(purse, worth) for worth in [worth_of_gold(lands, purse)] for land in lands]
    for _ in lands:
        rest = purse - cost(lots)
        more = [land.lot(lot.gold + rest, 0.0) for land, lot in zip(lands, lots)]
        gains = [new.worth - lot.worth for new, lot in zip(more, lots)]
        i = max(range(len(lands)), key=gains.__getitem__)
        if gains[i] <= 1e-9:
            break
        lots[i] = more[i]
    return lots


def without_work(m: Month) -> list[Commander]:
    """Captains on our land who lead nobody."""
    f = m.f
    return [c for c in f.commanders if c.unit.province in m.view.mine and not f.army(c) and c.number not in m.on_site and c.number != m.memory.get("mason")
            and not game_tables.kind(c.unit.kind).mage and game_tables.kind(c.unit.kind).leads >= commander_skills.CAPTAIN and c.name != m.view.gods.get(f.nation)]


def nearest(m: Month, idle: list[Commander], land: int) -> Commander | None:
    """Who of them can be in this *land* soonest, if within `assign_leaders.NEAR` months from where he is this month."""
    go = Range(m)
    months = {c.number: go.paths(land, [c]).get(c.unit.province, (99,))[0] for c in idle}
    return min((c for c in idle if months[c.number] <= assign_leaders.NEAR), key=lambda c: (months[c.number], c.number), default=None)


def able(m: Month) -> list[Land]:
    """The lands that can raise soldiers this month. What they are worth is not in it yet."""
    v, out = m.view, []
    idle = without_work(m) if MAGES(m) else []
    for n in sorted(v.mine, key=lambda n: (n != v.home, n)):
        now = v.reports[n]
        if now.fort_holder != m.f.nation or not now.fort and (now.unrest or 0) >= RESTLESS:
            continue
        prices, have = useful(recruitable_units.hiring(v, n)["troops"]), left(v, n, means(v, n))
        if not prices or have.arms <= 0 or have.points <= 0:
            continue
        nothing = dict.fromkeys(prices, 0.0)
        land = Land(n, Offer.of(prices, have, nothing))
        if not now.fort:
            queue = m.f.provinces[n]
            heads = [game_tables.kind(k) for k, _ in queue.commanders]
            land.room = (sum(k.leads for k in heads if k.leads >= commander_skills.CAPTAIN)
                         + sum(max(0, assign_leaders.room(c) - len(situation.led(v, c))) for c in commander_skills.staying(v, n, m.on_site)))
            land.waiting, land.fewest = len(situation.idle_troops(v, n)) + len(queue.troops), m.dials.locals_lot
            if land.room <= land.waiting and (near := nearest(m, idle, n)):
                idle.remove(near)                       # he is sent for them next month: see `assign_leaders.walk`
                land.room += assign_leaders.room(near)
            elif places(v, n) > sum(k.place for k in heads) and (lead := commander_skills.leader(v, n, allowance(m))):
                land.captain, land.after = (*lead, game_tables.kind(lead[0]).leads), Offer.of(prices, beside(have, lead[0]), nothing)
        out.append(land)
    return out


def purchase(m: Month, lands: list[Land], purse: int) -> list[Lot]:
    """What to raise in each land. In a war the best fighter for his gold is worth `Month.soldier_worth`, the others in proportion, and whoever tears
    down walls brings the fall of the rival's fort nearer besides: what that is worth campaign.py has said, less the more of them there are."""
    prices = {k.number: price for land in lands for k, price in zip(land.offer.kinds, land.offer.prices)}
    ours, head = army_future.force(m.view), army_future.chief(m.view)
    lines = army_future.foes(m.view, m.dials, ours, head)
    walls: dict[str, list[float]] = m.memory.get("sappers", {})
    best, most, half, pulled, scale = [Lot() for _ in lands], -1.0, dict(ours), 0.0, 0.0
    for _ in range(ROUNDS):
        fights = army_future.each(half, prices, head, lines, prices)
        scale = scale or m.soldier_worth / max(1e-9, max((fights[k] / max(1, price) for k, price in prices.items()), default=1.0))
        falls = [steps[min(int(pulled / 2 / sieges.PULLS), len(steps) - 1)] if (steps := walls.get(str(land.number))) else 0.0 for land in lands]
        for land, fall in zip(lands, falls):
            for on_offer in filter(None, (land.offer, land.after)):
                on_offer.likes = [fights[k.number] * scale + fall * fort_sieges.pull({k.number: 1}) for k in on_offer.kinds]
        lots = share_out(lands, purse)
        more: dict[int, float] = dict(ours)
        for lot in lots:
            for k, n in lot.troops.items():
                more[k] = more.get(k, 0) + n
        torn = [fort_sieges.pull(lot.troops) for lot in lots]
        if (wins := army_future.lands(more, head, lines) * scale + sum(x * fall for x, fall in zip(torn, falls))) > most:
            best, most = lots, wins
        half, pulled = {k: (half.get(k, 0) + n) / 2 for k, n in more.items()}, sum(torn)
    return best


SOLDIER_GOLD = Part("soldier_gold", "how much of the gold may go to soldiers")


@SOLDIER_GOLD.version("all")
def all_gold(m: Month) -> int:
    """All that is not kept for a building."""
    return allowance(m)


@SOLDIER_GOLD.version("foes in reach")
def for_foes(m: Month) -> int:
    """From the second year on no more than it takes to beat everybody whom our armies can get at. The rest is there for forts and mages."""
    return allowance(m) if m.f.turn <= YEAR else min(allowance(m), round(soldiers_needed.lacking(m.view, m.dials)))


def soldiers(m: Month) -> None:
    """Buy them, for the gold that `SOLDIER_GOLD` gives. Says in `Month.unspent` why gold is left."""
    f, v = m.f, m.view
    forts = [n for n in v.mine if v.reports[n].fort]
    for n in forts:                                                     # whoever would wait for months makes room for others
        if slow := late(v, n):
            m.do({"do": "unhire", "at": n, "troops": {str(k): many for k, many in slow.items()}}, quiet=True)
    lands, purse = able(m), SOLDIER_GOLD(m)
    lots = purchase(m, lands, purse) if lands else []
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
    m.unspent = "enough soldiers" if purse < allowance(m) else "" if cost(lots) >= purse else "no captain for more soldiers" if alone else "nobody left to raise"
