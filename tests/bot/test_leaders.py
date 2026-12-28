"""Who is a captain, who is a scout, and how soldiers and those who lead them come together."""
from collections import Counter
from types import SimpleNamespace

import pytest

from claudeminions.bot.decisions import assign_leaders, idle_commanders
from claudeminions.bot.questions import commander_skills, land_production, recruitable_units
from claudeminions.dominions import game_tables, order_codes
from claudeminions.dominions.install import find_install

pytestmark = pytest.mark.skipif(find_install() is None, reason="reads the installed game")


def someone(number, kind, land, order=order_codes.DEFEND):
    return SimpleNamespace(number=number, name=f"No. {number}", order=order, unit=SimpleNamespace(kind=kind, province=land, number=1000 + number))


def realm(*people, idle=None, nation=52):
    """Lands 1 to 5 in a row are ours and 1 is the capital; 6, at the end, is free. *idle* says how many wait for a leader in each land."""
    why_not = lambda c, what: "" if what == order_codes.PREACH and game_tables.kind(c.unit.kind).priest else "no"             # noqa: E731
    soldiers = {n: SimpleNamespace(number=n, province=land, squad=-1, owner=nation, kind=18, rider=0)
                for n, land in enumerate(land for land, many in (idle or {}).items() for _ in range(many))}
    f = SimpleNamespace(turn=5, nation=nation, gold=200, provinces={n: SimpleNamespace(commanders=[]) for n in range(1, 7)}, commanders=list(people), units=soldiers, army=lambda c: [], why_not=why_not, levels=lambda c: {})
    mine = {1, 2, 3, 4, 5}
    reports = {n: SimpleNamespace(fort=n == 1, fort_holder=nation) for n in range(1, 7)}
    return SimpleNamespace(orders=f, mine=mine, reports=reports, home=1, silent=set(), gods={}, borders={}, near=lambda n: [m for m in (n - 1, n + 1) if 1 <= m <= 6],
                           paths=lambda to: {p: (abs(p - to), p + (to > p) - (to < p)) for p in mine})


@pytest.mark.parametrize("nation, captain", [(52, 2118), (61, 148), (70, 2467), (80, 283)])
def test_a_captain_who_can_hide_is_no_scout(nation, captain):
    kind = game_tables.kind(captain)
    assert kind.stealthy and kind.leads >= 40
    view = realm(someone(1, captain, 4), nation=nation)
    assert idle_commanders.household(view, {}) == []                    # and so _errands sends them for soldiers


@pytest.mark.parametrize("nation, captain", [(80, 437), (69, 792), (76, 883), (70, 1398)])
def test_a_captain_who_lives_is_worth_his_price(nation, captain, monkeypatch):
    """A Jotun Herse, not the cheaper Chief who is shot or cut down, and then everybody runs. The same for three other nations."""
    mine, view = game_tables.nation(nation), realm(nation=nation)
    view.orders.provinces[1].troops = []
    can = {k: game_tables.gold(k, True) for k in mine.open_commanders + mine.commanders + mine.home_commanders}
    monkeypatch.setattr(recruitable_units, "hiring", lambda view, n: {"commanders": can, "troops": {}})
    assert commander_skills.leader(view, 1) == (captain, can[captain])


@pytest.mark.parametrize("gold", [70, 104])
def test_who_cannot_pay_for_the_better_captain_takes_the_other(monkeypatch, gold):
    view = realm(nation=80)
    view.orders.provinces[1].troops, view.orders.gold = [], gold
    monkeypatch.setattr(recruitable_units, "hiring", lambda view, n: {"commanders": {283: 65, 437: 105}, "troops": {}})
    assert commander_skills.leader(view, 1) == (283, 65)
    view.orders.gold = 200
    assert commander_skills.leader(view, 1) == (437, 105) and commander_skills.leader(view, 1, purse=80) == (283, 65)


def test_a_captain_does_not_hold_up_the_soldiers_who_wait(monkeypatch):
    """C'tis: the Lizard Lord marches 8 and leads best, the Commander of C'tis marches 10. Soldiers who march 10 wait here."""
    view = realm(nation=75)
    view.orders.provinces[1].troops = []
    monkeypatch.setattr(recruitable_units, "hiring", lambda view, n: {"commanders": {162: 95, 163: 55}, "troops": {}})
    assert commander_skills.leader(view, 1)[0] == 162
    kind = next(k for k in game_tables.nation(75).troops if game_tables.kind(k).march() == 10)
    view.orders.provinces[1].troops = [(kind, 1)]
    assert commander_skills.leader(view, 1)[0] == 163


@pytest.mark.parametrize("scout", [430, 426, 1963, 786])
def test_scouts_still_look_around(scout):
    order, = idle_commanders.household(realm(someone(1, scout, 5)), {})
    assert (order["do"], order["to"]) == ("sneak", 6)


def test_harpies_who_lead_a_handful_count_as_scouts():
    """Pangaea hired one harpy after another, since nobody who can lead was counted."""
    view = realm(someone(1, 430, 5), someone(2, 2118, 2), someone(3, 429, 3))
    assert commander_skills.spies(view) == 2                                       # the harpy and the assassin


def test_captains_are_not_hired_as_scouts(monkeypatch):
    monkeypatch.setattr(commander_skills.recruitable_units, "hiring", lambda view, n: {"commanders": {2118: 30, 430: 35}, "troops": {}})
    assert commander_skills.scout(None, 1) == (430, 35)


@pytest.fixture
def nobody_to_hire(monkeypatch):
    monkeypatch.setattr(commander_skills, "leader", lambda view, n: None)


def went(view, moved=frozenset(), mason=0):
    go = SimpleNamespace(paths=lambda to, who: view.paths(to))              # everybody walks one land a month
    trips, coming = assign_leaders.fetch(view, go, moved, mason)
    return {a["who"]: a["to"] for a in trips}, dict(coming)


def test_captains_next_door_fetch_the_soldiers(nobody_to_hire):
    """282 satyrs stood in the capital of Pangaea from month 5 to 12 while these two sat idle a march away."""
    view = realm(someone(13, 2118, 2), someone(274, 2118, 2), idle={1: 282})
    assert went(view) == ({13: 1, 274: 1}, {1: 100})
    assert went(view, moved={13}, mason=274) == ({}, {})


def test_nobody_comes_from_afar_where_a_captain_can_be_hired(monkeypatch):
    view = realm(someone(1, 2118, 4), someone(2, 2118, 2), idle={1: 200})
    monkeypatch.setattr(commander_skills, "leader", lambda view, n: (2118, 60))
    assert went(view) == ({2: 1}, {1: 50})
    monkeypatch.setattr(commander_skills, "leader", lambda view, n: (2118, 600))                          # too dear
    assert went(view) == ({2: 1, 1: 3}, {1: 50})


def test_no_more_captains_go_than_there_are_soldiers(nobody_to_hire):
    assert went(realm(someone(1, 2118, 2), someone(2, 2118, 2), idle={1: 40, 3: 20})) == ({1: 1, 2: 3}, {1: 50, 3: 50})
    assert went(realm(someone(1, 2118, 2), idle={1: 5})) == ({}, {})
    assert went(realm(someone(1, 2118, 1), idle={3: 60})) == ({}, {})                            # one stays for the recruits


def test_a_local_captain_is_hired_unless_one_is_about_to_come(monkeypatch):
    monkeypatch.setattr(commander_skills, "leader", lambda view, n: (2118, 60))
    view = realm(idle={1: 60, 3: 60})
    assert assign_leaders.hires(view, Counter()) == [{"do": "hire", "at": 3, "commanders": {"2118": 1}}]    # the fort at 1 hires for itself
    assert assign_leaders.hires(view, Counter({3: 80})) == []
    view.orders.gold, view.reports[1].fort = 100, False
    assert len(assign_leaders.hires(view, Counter())) == 1                                              # there is gold for one


def soldiers(*kinds):
    return [SimpleNamespace(kind=k) for k in kinds]


def test_a_big_army_is_shared_out_among_the_captains_beside_it():
    big, idle = someone(1, 34, 2), someone(2, 34, 2)
    got = assign_leaders.share([(big, soldiers(*[38] * 40, *[17] * 20)), (idle, [])], band=200)
    assert got[0] == {"do": "dismiss", "who": 1}
    assert [a["troops"] for a in got[1:]] == [{"38": 20, "17": 10}] * 2


def test_what_makes_only_one_party_stays_together():
    assert not assign_leaders.share([(someone(1, 34, 2), soldiers(*[38] * 10)), (someone(2, 34, 2), [])], band=2000)


def test_the_builder_of_forts_and_whoever_has_an_army_do_not_become_prophets():
    from claudeminions.bot.decisions import prophets_and_thrones
    m = SimpleNamespace(f=SimpleNamespace(turn=9, army=lambda c: [1] if c.number == 1 else []), memory={"mason": 2})
    assert [prophets_and_thrones.at_leisure(m, someone(n, 34, 2)) for n in (1, 2, 3)] == [False, False, True]


@pytest.mark.parametrize("turn, orders, chosen", [
    (1, (order_codes.DEFEND, order_codes.MOVE), 1), (1, (order_codes.MOVE, order_codes.DEFEND), 2), (1, (order_codes.MOVE, order_codes.MOVE), None),
    (2, (order_codes.DEFEND, order_codes.DEFEND), None)])
def test_in_month_1_whoever_stays_becomes_the_prophet_even_with_an_army(turn, orders, chosen):
    """The war plan has dealt with both. One of its armies waits, or both march."""
    from claudeminions.bot.decisions import prophets_and_thrones
    view, given = realm(*(someone(n, 437, 1, order) for n, order in enumerate(orders, 1)), nation=80), []
    view.orders.turn, view.orders.army = turn, lambda c: [1] * 12
    m = SimpleNamespace(f=view.orders, view=view, memory={}, moved={1, 2}, taken=set(), apart=set(), do=lambda a: given.append(a) or True)
    prophets_and_thrones.first(m)
    assert given == ([{"do": "become prophet", "who": chosen}] if chosen else [])
    assert m.memory.get("prophet") == chosen and m.moved == {1, 2}


def test_gods_mages_those_who_hide_the_builder_and_those_whom_a_person_leads_or_ordered_become_no_prophet_in_month_1():
    from claudeminions.bot.decisions import prophets_and_thrones
    view, given = realm(someone(1, 437, 1), someone(2, 3397, 1), someone(3, 283, 1), someone(4, 437, 1), someone(5, 437, 1), someone(6, 437, 1), nation=80), []
    view.orders.turn, view.gods = 1, {80: "No. 1"}
    prophets_and_thrones.first(SimpleNamespace(f=view.orders, view=view, memory={"mason": 6}, moved=set(), taken={5}, apart={4}, do=given.append))
    assert given == []


def test_whoever_marches_off_leads_nobody_here():
    view = realm(someone(1, 34, 2, order_codes.MOVE), someone(2, 34, 3))
    assert [len(commander_skills.staying(view, n, set())) for n in (2, 3)] == [0, 1]


def fort(monkeypatch, win=0.9, claimed=(), room=0, sent=None):
    """Whether the capital hires a captain in month 6 for three mammoths, whom nobody could lead, with a land beside it won so often."""
    from claudeminions.bot.decisions import choose_soldiers, hire_commanders, win_chances, land_worth
    from claudeminions.bot.decisions.month import Month
    from claudeminions.bot.decisions.temperament import STEWARD, tuned
    view = realm(nation=71)
    view.orders.turn, view.orders.provinces[1] = 6, SimpleNamespace(commanders=[], troops=[])
    monkeypatch.setattr(commander_skills, "leader", lambda view, n: (34, 60))
    monkeypatch.setattr(land_production, "means", lambda view, n: land_production.Means(200, 100, 1))
    monkeypatch.setattr(choose_soldiers, "BUYER", lambda m, n, gold, elite, have: {419: 3})
    monkeypatch.setattr(land_worth, "PRIZE", lambda m: lambda t: 500.0)
    monkeypatch.setattr(hire_commanders, "room", lambda m, n: room)
    monkeypatch.setattr(win_chances, "care", lambda m, t: 1)
    monkeypatch.setattr(win_chances, "targets", lambda m, team, n, more: [
        SimpleNamespace(land=6, odds=1.0, holder=0, curve=SimpleNamespace(chance=lambda odds, nation, men: win))] if more == {419: 3} else [])
    hired = {}
    for version in ("crowd", "winning"):
        m = Month(view, tuned(STEWARD, {"officers": version}), {"sent out": dict(sent or {})})
        m.claimed |= set(claimed)
        hired[version] = hire_commanders.OFFICERS(m, 1, waiting=3)
    assert not hired["crowd"]
    return hired["winning"]


def test_a_few_good_soldiers_get_a_captain_if_they_could_win_a_land(monkeypatch):
    assert fort(monkeypatch)
    assert not fort(monkeypatch, win=0.5)                       # they could not
    assert not fort(monkeypatch, claimed=[6])                   # somebody else goes there
    assert not fort(monkeypatch, room=40)                       # a captain at home has room for them
    assert not fort(monkeypatch, sent={"1": 5})                 # last month's place went to a captain already, now it is a mage's turn
    assert fort(monkeypatch, sent={"1": 4})
