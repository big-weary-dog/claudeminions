"""Horses and the crews of mammoths are units of their own in the files, but take up no place under a leader: only the rider counts."""
import struct
from collections import Counter
from types import SimpleNamespace

import pytest
from dominions.test_order_files import needs_game, order_file, unit

from claudeminions.battles import matchups, unit_roles
from claudeminions.bot import recruiting_plan
from claudeminions.bot.best_party import Means
from claudeminions.bot.decisions import assign_leaders, choose_soldiers, share_out_soldiers
from claudeminions.bot.questions import commander_skills, land_production, leaderless_soldiers, options, situation, unit_strength
from claudeminions.dominions import game_tables, order_file as o, plain_orders
from claudeminions.dominions.install import find_install

KNIGHT, MAMMOTH, SPEARMAN, CHIEF, ICECLAD, GUARD = 19, 419, 18, 34, 132, 358
HORSE = game_tables.kind(KNIGHT).rides.number if find_install() else 0
pytestmark = needs_game
ALONE, RIDES = 0xFFFFFFFF, 0xFFFFFFFE


def record(number, kind, link):
    b = bytearray(unit(number, kind, 3))
    struct.pack_into("<I", b, o.RIDER, link)
    return bytes(b)


def party(first, rider, *crew):
    """A rider and those who belong to him, numbered one after the other as the game does."""
    return [record(first, rider, RIDES if crew else ALONE), *(record(first + i, k, first) for i, k in enumerate(crew, 1))]


def realm(*parties, chief_horse=True):
    """A commander who leads 50 in land 3, on a horse of his own, and these parties in the garrison."""
    old, body = [unit(50, 114, 3), unit(51, 67, 3), unit(52, 67, 3), unit(60, 67, 9)], order_file()[:-2]
    assert b"".join(old) in body
    chief = [record(50, CHIEF, RIDES), record(49, HORSE, 50)] if chief_horse else [record(50, CHIEF, ALONE)]
    men = [x for i, p in enumerate(parties) for x in party(100 + 10 * i, *p)]
    body = body.replace(b"".join(old), b"".join(chief + men))
    f = o.OrderFile(body + struct.pack("<H", o.checksum(body)))
    return SimpleNamespace(orders=f, mine={3}, gods={}, far=False, near=lambda n: [], links={}, terrain={}, borders={}, blocked=set(), reports={}, holders={}, treaties={})


def tell(view, do, *args):
    d = SimpleNamespace(view=view, f=view.orders, who=lambda n: next(c for c in view.orders.commanders if c.number == n), place=str)
    return do(d, 4, *args)


def crew(kind):
    k = game_tables.kind(kind)
    return (kind, *(x.number for x in ((k.rides,) if k.rides else ()) + k.crew))


def types(units):
    return Counter(u.kind for u in units)


def test_the_file_says_whose_horse_it_is():
    f = realm((KNIGHT, HORSE), (SPEARMAN,)).orders
    assert {n: u.rider for n, u in f.units.items()} == {50: 0, 49: 50, 100: 0, 101: 100, 110: 0}


def test_a_horse_whose_rider_is_gone_belongs_to_nobody():
    body = b"".join([record(100, KNIGHT, RIDES), record(101, HORSE, 100)])
    view = realm((KNIGHT, HORSE))
    data = bytes(view.orders.data())[:-2]
    data = data.replace(body, record(101, HORSE, 100))
    assert o.OrderFile(data + struct.pack("<H", o.checksum(data))).units[101].rider == 0


def test_horses_do_not_wait_for_a_leader():
    view = realm((KNIGHT, HORSE), (KNIGHT, HORSE), (SPEARMAN,))
    assert types(situation.idle_troops(view, 3)) == {KNIGHT: 2, SPEARMAN: 1}
    assert leaderless_soldiers.crowds(view, 3) == {3: 3} and leaderless_soldiers.crowds(view, 4) == {}


def test_forty_knights_and_their_horses_go_with_one_commander():
    """As the game hosted it: he may lead 50, and before this he took 40 horses and 10 knights, and 30 knights stayed at home."""
    view = realm(*[(KNIGHT, HORSE)] * 40)
    c, = view.orders.commanders
    assert situation.leads(view, c) == 50
    assert tell(view, plain_orders._gather).startswith("40 troops join")
    assert types(view.orders.army(c)) == {KNIGHT: 40, HORSE: 40} and len(situation.led(view, c)) == 40
    assert view.orders.units[49].squad == -1                                                # his own horse is no soldier


def test_a_full_commander_takes_no_more_riders_and_the_rest_keep_their_mounts():
    view = realm(*[crew(MAMMOTH)] * 60)
    c, = view.orders.commanders
    tell(view, plain_orders._gather)
    army = view.orders.army(c)
    assert len(situation.led(view, c)) == 50 and len(army) == 50 * len(crew(MAMMOTH))
    assert {u.rider or u.number for u in army} == {u.number for u in situation.counted(army)}
    with pytest.raises(plain_orders.BadAction, match="can lead no more"):
        tell(view, plain_orders._gather)


def test_riders_asked_for_by_type_bring_their_own_horses():
    view = realm(*[(KNIGHT, HORSE)] * 5, (SPEARMAN,))
    c, = view.orders.commanders
    tell(view, plain_orders._gather, {str(KNIGHT): 2})
    army = view.orders.army(c)
    assert types(army) == {KNIGHT: 2, HORSE: 2} and {u.rider for u in army if u.rider} == {u.number for u in army if not u.rider}
    tell(view, plain_orders._dismiss)
    assert not view.orders.army(c)


def test_places_left_are_counted_in_riders_everywhere(monkeypatch):
    monkeypatch.setattr(options, "_here", lambda view, c, name: "no")                      # nothing else he could do matters here
    view = realm(*[(KNIGHT, HORSE)] * 30, *[(SPEARMAN,)] * 30)
    c, = view.orders.commanders
    tell(view, plain_orders._gather, {str(KNIGHT): 30})
    assert next(x for x in options.commander_options(view, c)["can"] if x["do"] == "gather")["room"] == 20
    assert assign_leaders.muster(view) == [{"do": "gather", "who": 4}]
    assert commander_skills.armies(view, 30) and not commander_skills.armies(view, 31)


def test_dealing_soldiers_out_anew_keeps_riders_and_horses_together():
    view = realm(*[(KNIGHT, HORSE)] * 40)
    chief, = view.orders.commanders
    men = [u for u in view.orders.units.values() if u.number >= 100]
    other = SimpleNamespace(number=5, unit=chief.unit)
    alone, both = share_out_soldiers.dealt(men, [chief], (1,)), share_out_soldiers.dealt(men, [chief, other], (1, 1))
    assert len(alone[4]) == 80                                                              # 40 places, and not 80
    for lot in both.values():
        assert types(lot) == {KNIGHT: 20, HORSE: 20} and {u.rider for u in lot if u.rider} == {u.number for u in lot if not u.rider}
    assert share_out_soldiers._types(both) == {4: {KNIGHT: 20}, 5: {KNIGHT: 20}}


def test_soldiers_on_foot_are_counted_as_ever():
    view = realm(*[(SPEARMAN,)] * 60, chief_horse=False)
    c, = view.orders.commanders
    tell(view, plain_orders._gather)
    assert len(view.orders.army(c)) == len(situation.led(view, c)) == 50
    assert situation.saddled(men := situation.idle_troops(view, 3), men) == men


def test_a_rider_is_bought_for_the_beast_and_its_crew_too():
    """Before anybody has looked around, recruiting saw only the man on the mammoth, who is worth a sixth of all of them."""
    prices, foes = {MAMMOTH: 120, SPEARMAN: 10}, {SPEARMAN: 30.0}
    everybody = sum(unit_strength.worth(k) for k in crew(MAMMOTH))
    assert everybody > 3 * unit_strength.worth(MAMMOTH)
    assert choose_soldiers.liked(prices)[1][MAMMOTH] == pytest.approx(everybody)
    known = unit_roles.counts(MAMMOTH) * matchups.merit(MAMMOTH, foes)           # this has all of them in it already, so they are not added again
    assert choose_soldiers.liked(prices, foes)[1][MAMMOTH] == pytest.approx(known)
    assert choose_soldiers.liked(prices, foes, 0.5)[1][MAMMOTH] == pytest.approx((everybody * known) ** 0.5)


def test_the_crew_has_to_be_equipped_as_well():
    k = game_tables.kind(MAMMOTH)
    assert k.crew and k.arms > k.resources + sum(c.arms for c in k.crew)


def test_commanders_in_the_queue_take_resources_but_no_points():
    here = SimpleNamespace(troops=[(SPEARMAN, 0)] * 2, commanders=[(CHIEF, 0)])
    view = SimpleNamespace(orders=SimpleNamespace(provinces={3: here}))
    left, man = land_production.left(view, 3, Means(100, 100, 1)), game_tables.kind(SPEARMAN)
    assert left.arms == 100 - 2 * man.arms - game_tables.kind(CHIEF).arms and left.points == 100 - 2 * man.points
    here.troops = [(SPEARMAN, 0)]
    assert land_production.late(view, 3, Means(man.arms / 2, 100, 1)) == {SPEARMAN: 1}            # alone he would just have come in time


def test_who_cannot_be_equipped_this_month_stands_behind_those_who_can():
    man, beast = game_tables.kind(SPEARMAN), game_tables.kind(MAMMOTH)
    queue = [(MAMMOTH, 120), (SPEARMAN, 10), (SPEARMAN, 11)]
    view = SimpleNamespace(orders=SimpleNamespace(provinces={3: SimpleNamespace(troops=queue, commanders=[])}))
    have = Means(beast.arms - 1 + man.arms, 100, 1)
    assert land_production.in_time(view, 3, have) == [MAMMOTH, SPEARMAN, SPEARMAN]                    # the beast fits, so nobody goes ahead of it
    have.arms = beast.arms - 1
    assert land_production.in_time(view, 3, have) == [SPEARMAN, SPEARMAN, MAMMOTH]


def test_a_commander_is_equipped_before_the_soldiers_he_is_hired_for():
    have = land_production.beside(Means(100, 50, 1), CHIEF)
    assert (have.arms, have.points, have.holy) == (100 - game_tables.kind(CHIEF).arms, 50, 1)
    shop = recruiting_plan.Shop(3, {SPEARMAN: 10}, {CHIEF: 30}, Means(5 * game_tables.kind(SPEARMAN).arms + game_tables.kind(CHIEF).arms, 1000, 1))
    seen = []
    recruiting_plan.recruit([shop], recruiting_plan.Need(500, []), lambda prices, gold, about, chief, foes: seen.append(about.arms) or {})
    assert seen == [pytest.approx(recruiting_plan.MONTHS * 5 * game_tables.kind(SPEARMAN).arms)]


def test_the_best_basket_leaves_no_gold_where_one_by_one_does():
    """One by one, whoever is cheap in gold takes the resources that a dearer and better one would need."""
    prices, have = {ICECLAD: 15, MAMMOTH: 120, GUARD: 20}, Means(4 * game_tables.kind(MAMMOTH).arms + game_tables.kind(GUARD).arms, 200, 3)
    one_by_one, (lots, _) = choose_soldiers.raised(prices, 500, have), choose_soldiers.fullest([(prices, have, None)], 500)
    assert lots[0] == {MAMMOTH: 4, GUARD: 1}
    assert one_by_one.get(MAMMOTH, 0) < 4
