"""Who is a captain, who is a scout, and how soldiers and those who lead them come together."""
from collections import Counter
from types import SimpleNamespace

import pytest

from claudeminions.bot.decisions import assign_leaders, choose_attacks, idle_commanders
from claudeminions.bot.questions import commander_skills, land_production, leaderless_soldiers, mage_value, recruitable_units, travel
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
    f = SimpleNamespace(turn=5, nation=nation, gold=200, provinces={n: SimpleNamespace(commanders=[]) for n in range(1, 7)}, commanders=list(people), units=soldiers, army=lambda c: [], why_not=why_not, levels=lambda c: {}, march=lambda c: 1000)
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


def test_a_sleeping_god_and_the_dead_do_not_count():
    """The turn file lists both in land -7."""
    god, mage = next(k.number for k in game_tables.kinds() if k.name == "Teotl of the Sky"), 42
    view = realm(someone(1, god, -7), someone(2, mage, 1), someone(3, mage, -7))
    view.orders.levels = lambda c: {"fire": 1} if c.unit.kind == god else {"astral": 2}
    for n in view.reports.values():
        n.lab = False
    assert commander_skills.ours(view, lambda k: k.mage) == 1 and mage_value.reach(view) == {"astral": 2}
    view.orders.commanders[0].unit.province = 1                         # he wakes up
    assert commander_skills.ours(view, lambda k: k.mage) == 2 and mage_value.reach(view) == {"astral": 2, "fire": 1}


def test_soldiers_go_to_the_better_captain_and_not_to_the_bigger_army():
    commander, herse, men = 35, 437, {1: 6, 2: 0, 3: 9, 4: 0}
    view = realm(someone(1, commander, 4), someone(2, herse, 4), someone(3, herse, 5), someone(4, herse, 5), idle={4: 10, 5: 10}, nation=80)
    view.orders.army = lambda c: [SimpleNamespace(rider=0)] * men[c.number]
    assert [a["who"] for a in assign_leaders.muster(view)] == [2, 3]                             # among equals the bigger army is filled up


def test_health_counts_for_a_captain_and_so_does_how_many_he_can_take():
    """A Wolf Lord leads 100 and a Herse 50, but has a third of his health."""
    wolf_lord, herse, giant = 508, 437, 278
    view = realm(someone(1, wolf_lord, 4), someone(2, herse, 4), idle={4: 15}, nation=80)
    for u in view.orders.units.values():
        u.kind = giant
    assert [a["who"] for a in assign_leaders.muster(view)] == [2]
    assert commander_skills.wins(herse, ((giant, 10),)) < commander_skills.wins(wolf_lord, ((giant, 15),))


def test_a_second_army_is_worth_more_than_filling_up_a_nearly_full_one():
    wolf_lord, herse, giant = 508, 437, 278
    view = realm(someone(1, wolf_lord, 4), someone(2, herse, 4), idle={4: 15}, nation=80)
    for u in view.orders.units.values():
        u.kind = giant
    view.orders.army = lambda c: [SimpleNamespace(rider=0)] * (45 if c.number == 2 else 0)
    assert [a["who"] for a in assign_leaders.muster(view)] == [1]
    wins = lambda captain, many: commander_skills.wins(captain, ((giant, many),))                                               # noqa: E731
    assert wins(herse, 45) + wins(wolf_lord, 15) > wins(herse, 50) + wins(wolf_lord, 10)


def test_a_captain_takes_all_that_he_can_lead():
    general = 418
    assert game_tables.kind(general).leads == 100
    people = [someone(n, general, 4) for n in (1, 2)]
    assert len(assign_leaders.muster(realm(*people, idle={4: 100}, nation=71))) == 1
    assert len(assign_leaders.muster(realm(*people, idle={4: 101}, nation=71))) == 2


def test_soldiers_who_fly_go_to_a_captain_who_flies():
    commander, tempest, warrior, militia = 36, 1287, 131, 30
    view = realm(someone(1, commander, 4), someone(2, tempest, 4), idle={4: 20}, nation=71)
    assert commander_skills.wins(commander, ((warrior, 20),)) > commander_skills.wins(tempest, ((warrior, 20),))
    for kind, first in ((warrior, 2), (militia, 1)):                                            # men on foot get the one in better armour
        for u in view.orders.units.values():
            u.kind = kind
        assert [a["who"] for a in assign_leaders.muster(view)] == [first]


def test_a_fast_captain_on_foot_does_not_keep_up_with_flyers():
    rider, iceclad = 46, 132
    assert game_tables.kind(rider).march(True) > game_tables.kind(iceclad).march()               # but no mountain or river stops them
    assert not travel.keeps_up(rider, [iceclad]) and travel.keeps_up(418, [iceclad]) and travel.keeps_up(rider, [iceclad, 30]) and travel.keeps_up(rider, [])


def test_a_captain_slowed_by_age_does_not_get_the_soldiers_he_would_hold_up():
    captain, warrior = 1287, 131
    view = realm(someone(1, captain, 4), someone(2, captain, 4), idle={4: 20}, nation=71)
    for u in view.orders.units.values():
        u.kind = warrior
    goes, needed = game_tables.kind(captain).march(True), game_tables.kind(warrior).march()
    assert goes >= needed
    for slow in (1, 2):
        view.orders.march = lambda c: needed - 2 if c.number == slow else goes
        assert [a["who"] for a in assign_leaders.muster(view)][0] == 3 - slow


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


@pytest.mark.parametrize("fallen", [[], [someone(1, 437, -7)]])
def test_a_new_prophet_is_named_five_months_after_the_old_one_is_missed(fallen):
    """The turn file goes on listing some of the dead, in no land, and others not. A second one who dies is mourned as long."""
    from claudeminions.bot.decisions import prophets_and_thrones
    view, memory = realm(someone(1, 437, 2), someone(2, 437, 1)), {"prophet": 1}
    assert prophets_and_thrones.vacant(view, {}) and not prophets_and_thrones.vacant(view, memory)
    view.orders.commanders[:1] = fallen
    free = []
    for view.orders.turn in range(8, 15):
        free.append(prophets_and_thrones.vacant(view, memory))
    assert free == [False] * 5 + [True] * 2
    memory["prophet"] = 2
    second = view.orders.commanders.pop()                               # who dies in the month he is named
    assert not prophets_and_thrones.vacant(view, memory) and memory["prophet_died"] == [2, 14]
    view.orders.commanders.append(second)                               # or has come back
    assert not prophets_and_thrones.vacant(view, memory) and "prophet_died" not in memory


def test_whoever_marches_off_leads_nobody_here():
    view = realm(someone(1, 34, 2, order_codes.MOVE), someone(2, 34, 3))
    assert [len(commander_skills.staying(view, n, set())) for n in (2, 3)] == [0, 1]


def test_idle_captains_lead_the_recruits_of_their_land():
    """A captain takes what he has room for, whoever has most room first. The rest wait for somebody to come, and nobody is counted twice."""
    commander, wolf_lord = 35, 508
    small, big = someone(1, commander, 1), someone(2, wolf_lord, 1)
    rooms = leaderless_soldiers.room(small), leaderless_soldiers.room(big)
    assert rooms[1] >= rooms[0]
    few, = choose_attacks.recruits(1, Counter({18: 5}), [small, big])
    assert (few.team, few.recruits, few.late) == ((big,), Counter({18: 5}), 1)
    many, rest = choose_attacks.recruits(1, Counter({18: sum(rooms), 19: 7}), [small, big])
    assert (many.team, many.recruits) == ((big, small), Counter({18: sum(rooms)}))
    assert (rest.team, rest.recruits, rest.land) == ((), Counter({19: 7}), 1)
    alone, = choose_attacks.recruits(1, Counter({18: 5}), [])
    assert (alone.team, alone.recruits) == ((), Counter({18: 5}))


def test_who_is_wanted_elsewhere_waits_for_no_recruits(monkeypatch):
    """Not the builder, not whoever has orders or goes his own way, nobody with soldiers, no god, and nobody from another land."""
    captain, scout = 35, 42
    view = realm(*(someone(n, captain, 1) for n in range(1, 7)), someone(7, captain, 2), someone(8, scout, 1), nation=80)
    view.gods = {80: "No. 5"}
    view.orders.army = lambda c: [SimpleNamespace(rider=0)] * (c.number == 4)
    m = SimpleNamespace(view=view, moved={1}, apart={2: "alone"}, temper=SimpleNamespace(split=False))
    monkeypatch.setattr(choose_attacks.building, "mason", lambda m: 3)
    party, = choose_attacks.gathered(m, [], {1: Counter({18: 5})})
    assert [c.number for c in party.team] == [6]
    assert choose_attacks.gathered(m, [], {}) == []


@pytest.fixture
def household(monkeypatch):
    """A month in which land 2, next to the capital, and land 4 offer a captain for 45 and 30 gold."""
    monkeypatch.setattr(assign_leaders.building, "mason", lambda m: 3)
    monkeypatch.setattr(assign_leaders, "affordable", lambda view, n: {2: (35, 45), 4: (35, 30)}.get(n))
    monkeypatch.setattr(assign_leaders, "Range", lambda m: SimpleNamespace(walk=lambda to, pace: m.view.paths(to), paths=lambda to, people: m.view.paths(to)))

    def month(*people, **memory):
        view = realm(*people, nation=80)
        m = SimpleNamespace(view=view, f=view.orders, moved=set(), apart={}, on_site=set(), saving=0, memory=memory, given=[])
        m.do = lambda *orders, quiet=False: m.given.extend(orders) or True
        return m
    return month


def test_one_captain_always_waits_at_home(household):
    """He is hired where he is home next month, and nobody is hired if one is there, on his way, in training or to spare elsewhere."""
    captain, move = 35, order_codes.MOVE
    hired = (2, 35, 45)
    assert assign_leaders.captain_at_home(household()) == hired
    assert assign_leaders.captain_at_home(household(someone(1, captain, 1))) is None
    assert assign_leaders.captain_at_home(household(someone(1, captain, 1, move))) == hired         # he leaves with his army
    assert assign_leaders.captain_at_home(household(someone(3, captain, 1))) == hired               # he builds forts
    assert assign_leaders.captain_at_home(household(someone(1, captain, 1), prophet=1)) == hired
    assert assign_leaders.captain_at_home(household(homeward=[2, 4])) is None
    assert assign_leaders.captain_at_home(household(homeward=[2, 3])) == hired
    assert assign_leaders.captain_at_home(household(someone(1, captain, 4), someone(2, captain, 4))) is None
    training = household()
    training.f.provinces[1].commanders.append((captain, 0))
    assert assign_leaders.captain_at_home(training) is None
    poor = household()
    poor.saving = 170
    assert assign_leaders.captain_at_home(poor) is None


def test_he_walks_home_before_he_is_given_other_work(household):
    m = household(someone(1, 35, 2), someone(2, 35, 4), homeward=[2, 4])
    assign_leaders.send_home(m)
    assert [(o["do"], o["who"], o["to"]) for o in m.given] == [("move", 1, 1)] and m.moved == {1}
    assign_leaders.send_home(late := household(someone(1, 35, 2), homeward=[2, 3]))
    assert late.given == []
