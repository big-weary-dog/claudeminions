"""How far armies get: the rules that marches in the real game bore out (scripts/measure_marching.py), and the part of the bot that uses them."""
import struct
from collections import Counter
from types import SimpleNamespace

import pytest

from claudeminions.bot.decisions import choose_attacks
from claudeminions.bot.decisions.march_range import Range
from claudeminions.bot.bot_player import Bot
from claudeminions.bot.questions import travel
from claudeminions.dominions import game_tables
from claudeminions.dominions.month_view import View, ways
from claudeminions.dominions.special_orders import LEVELS, Actions

FOREST, SWAMP = 128, 32
JOTUN, MILITIA, ICECLAD, KNIGHT, THEURG, WARLOCK = 1155, 83, 132, 64, 42, 89


def row(*terrain, mine=None, borders=None, turn=6, cold=None):
    """Lands 1, 2, 3 ... in a row."""
    n = len(terrain)
    links = {p: [q for q in (p - 1, p + 1) if 1 <= q <= n] for p in range(1, n + 1)}
    return travel.Lands(links, dict(enumerate(terrain, 1)), {frozenset(k): v for k, v in (borders or {}).items()}, set(mine or links), turn,
                        cold=cold or {})


def walker(points, *skills):
    return travel.Pace(points, frozenset(skills), False)


def test_plain_land_of_ours_costs_six_a_step_and_more_in_snow():
    assert set(travel.reach(row(0, 0, 0, 0), 1, walker(12))) == {2, 3}
    assert set(travel.reach(row(0, 0, 0, 0, turn=9), 1, walker(15))) == {2}                 # a point more for each half step
    assert set(travel.reach(row(0, 0, 0, 0, turn=9), 1, walker(16))) == {2, 3}
    assert set(travel.reach(row(0, 0, 0, 0, turn=9, cold=dict.fromkeys((1, 2, 3, 4), -1)), 1, walker(12))) == {2, 3}        # a warm dominion
    assert set(travel.reach(row(0, 0, 0, 0, cold=dict.fromkeys((1, 2, 3, 4), 1)), 1, walker(12))) == {2}


def test_passes_open_where_it_is_warm_and_rivers_where_it_is_cold():
    for border, opens, shuts in ((1, (3, 4, 5), 1), (2, (9, 10, 11), -1)):
        for turn in range(12):
            open_ = 2 in travel.reach(row(0, 0, borders={(1, 2): border}, turn=turn), 1, walker(12))
            assert open_ == (turn in opens)
        assert not travel.reach(row(0, 0, borders={(1, 2): border}, turn=opens[0], cold={2: shuts}), 1, walker(12))
        assert not travel.reach(row(0, travel.CAVE, borders={(1, 2): border}, turn=opens[0]), 1, walker(12))      # caves have no seasons


def test_every_army_waits_for_rivers_to_freeze_on_both_sides():
    """Also one that goes a land a month. In 206 recorded marches it took every river for frozen in winter, and stood still."""
    view = View.__new__(View)
    report = lambda cold: SimpleNamespace(cold=cold)        # noqa: E731
    view.links, view.blocked, view.borders, view.terrain = {1: [2]}, set(), {frozenset((1, 2)): 2}, {}
    view.reports, view.orders = {1: report(0), 2: report(0)}, SimpleNamespace(turn=9)
    assert view.near(1) == [2]
    view.reports[2] = report(-1)
    assert view.near(1) == []
    view.reports, view.orders.turn = {1: report(2), 2: report(1)}, 1
    assert view.near(1) == [2]


def stands(*places):
    """Commanders 1, 2, 3 ... in these lands."""
    return SimpleNamespace(commanders=[SimpleNamespace(number=n, unit=SimpleNamespace(province=at)) for n, at in enumerate(places, 1)])


def test_a_march_that_did_not_happen_is_not_ordered_again_the_next_month(month):
    bot = Bot(seed=1)
    bot.memory["marches"] = {"1": [2, 1], "2": [4, 5]}
    month.closed = bot.unmoved(stands(2, 5, 4))
    assert month.closed == {(2, 1)}
    go = Range(month)
    assert 1 not in go.near(jotuns(2)) and 2 in go.near(jotuns())           # only this way, not the way back
    assert 2 not in go.paths(1, jotuns()) or go.paths(1, jotuns())[2][0] > 1
    assert month.view.near(2) == [1, 3]                                     # who may come for us is another question


def test_who_lost_a_battle_and_came_back_has_marched():
    bot = Bot(seed=1)
    bot.memory["marches"] = {"1": [1, 2], "2": [3, 4], "3": [5, 6]}
    unseen = SimpleNamespace(province=9, sides=(70, 71))
    bot.learn(60, [unseen])
    assert bot.memory["fields"] == []
    bot.memory["fields"] = [2, 3]
    assert bot.unmoved(stands(1, 3, 5)) == {(5, 6)}
    bot.learn(60, [])
    assert bot.unmoved(stands(1, 3, 5)) == {(1, 2), (3, 4), (5, 6)}


def test_who_swims_crosses_a_river_all_year(month):
    swimmer = next(k for k in range(1, 4000) if known(k) and travel.pace([k], [k]).wades)
    month.view.borders = {frozenset((1, 2)): 2}
    go = Range(month)
    assert go.near(jotuns(leader=swimmer)) == []                            # not with soldiers who don't
    alone = jotuns(leader=swimmer)
    alone[0].army = []
    assert 2 in go.near(alone) and 1 in go.paths(5, alone) and go.paths(5, jotuns()).get(1) is None


def test_the_first_step_is_always_allowed():
    assert travel.reach(row(SWAMP, SWAMP), 1, walker(2)) == {2: (14, 1)}


def test_who_cannot_march_at_all_stays():
    lands = travel.Lands({1: [2], 2: [1]}, {1: 0, 2: 0}, {}, {1})
    assert travel.reach(lands, 1, travel.Pace(1, frozenset(), False)) and not travel.reach(lands, 1, travel.Pace(0, frozenset(), False))


def test_the_ground_and_the_skill_for_it():
    assert set(travel.reach(row(0, FOREST, 0), 1, walker(14))) == {2}
    assert set(travel.reach(row(0, FOREST, 0), 1, walker(14, travel.FORESTS))) == {2, 3}
    assert set(travel.reach(row(0, FOREST, 0, borders={(1, 2): travel.ROAD, (2, 3): travel.ROAD}), 1, walker(12))) == {2, 3}


def test_crystal_caves_are_as_dear_as_highland():
    crystal = travel.CAVE | travel.HIGHLAND
    assert [travel.half(row(ground), 1, walker(9, *skill), False) for ground in (travel.CAVE, crystal) for skill in ((), (travel.MOUNTAIN,))] \
        == [4, 4, 6, 4]


def test_an_army_may_attack_at_the_end_but_not_go_through():
    lands = row(0, 0, 0, 0, mine=(1, 2))
    assert set(travel.reach(lands, 1, walker(16))) == {2, 3}
    assert set(travel.reach(lands, 1, walker(15))) == {2}
    assert set(travel.reach(lands, 1, walker(20, travel.FLIES))) == {2, 3}
    assert set(travel.reach(row(0, 0, 0, 0, mine=(1, 2, 3)), 1, walker(20, travel.FLIES))) == {2, 3, 4}


def test_fliers_cross_what_stops_others():
    lands = row(0, 0, 0, borders={(1, 2): 1, (2, 3): 2})
    assert not travel.reach(lands, 1, walker(30))
    assert set(travel.reach(lands, 1, walker(20, travel.FLIES))) == {2, 3}
    lands.borders[frozenset((1, 2))] = 4
    assert not travel.reach(lands, 1, walker(20, travel.FLIES))


def test_the_slowest_decides_and_all_need_the_skill():
    assert travel.pace([JOTUN], [MILITIA]).points == min(game_tables.kind(JOTUN).march(True), game_tables.kind(MILITIA).march())
    fliers = next(k for k in range(1, 3000) if known(k) and game_tables.kind(k).flies and not game_tables.kind(k).rides)
    assert travel.FLIES in travel.pace([fliers]).skills
    assert travel.FLIES not in travel.pace([fliers], [MILITIA]).skills


def test_armour_slows_a_march_and_commanders_go_farther():
    jotun, iceclad = game_tables.kind(JOTUN), game_tables.kind(ICECLAD)
    assert jotun.march() == jotun.map_move - jotun.hampered < jotun.map_move and jotun.march(True) == jotun.march() + 2
    assert iceclad.march() == iceclad.map_move - iceclad.hampered < iceclad.map_move


def test_old_age_and_wounds_slow_a_commander():
    """Theurgs past 50 went 14 and were refused at 16; Abysian Warlocks, who are old at 35, were refused at 10."""
    theurg, warlock = game_tables.kind(THEURG), game_tables.kind(WARLOCK)
    assert (theurg.oldest({"astral": 2}), warlock.oldest({"astral": 2, "blood": 4})) == (50, 35)
    assert [theurg.ageing(age, {}) for age in (49, 50, 60, 70, 80, 100, 150)] == [0, 1, 2, 3, 4, 5, 6]
    assert theurg.ageing(57, {"nature": 1}) == 0 and theurg.ageing(48, {"fire": 2}) == 1        # nature keeps young, fire burns up
    assert (theurg.march(True), theurg.march(True, 1), theurg.march(True, 6)) == (16, 14, 10)
    assert (theurg.march(True, 0, "limp"), theurg.march(True, 0, "crippled")) == (12, 4)
    assert warlock.march(True, warlock.ageing(55, {"blood": 4})) < 10


def test_age_and_wounds_are_read_from_the_turn_file():
    """A unit at byte 0: wounds in 8 bytes from 4, age in 2 from 62. The commander's levels follow, fire first."""
    who = SimpleNamespace(at=100, unit=SimpleNamespace(kind=THEURG, at=0))

    def goes(age, wounds=0, fire=0):
        file = Actions()
        file.body = bytearray(300)
        struct.pack_into("<Q", file.body, 4, wounds)
        struct.pack_into("<h", file.body, 62, age)
        file.body[100 + LEVELS] = fire
        return file.march(who)
    assert (goes(49), goes(50), goes(48, fire=2)) == (16, 14, 14)
    assert (goes(30, 1 << 18), goes(30, 1 << 24), goes(30, 1 << 20)) == (12, 4, 16)          # a limp, crippled, weakened


def test_riders_go_as_their_mounts_which_the_game_lists_as_soldiers():
    knight = game_tables.kind(KNIGHT)
    assert knight.march() == knight.rides.march() and knight.march(True) == knight.rides.march(True)
    assert travel.pace([KNIGHT], [knight.rides.number]).points == knight.march(True)


def known(k):
    try:
        return bool(game_tables.kind(k))
    except game_tables.DataError:
        return False


@pytest.fixture
def month():
    """Six plain lands in a row, the first five ours, and an army of Jotuns in the first."""
    lands = row(*[0] * 6, mine=(1, 2, 3, 4, 5))
    near = lambda p: lands.links[p]                         # noqa: E731
    view = SimpleNamespace(links=lands.links, terrain=lands.terrain, borders={}, mine=lands.mine, blocked=set(), far=False, reports={},
                           orders=SimpleNamespace(turn=6), near=near, paths=lambda goal: ways(goal, near, lands.mine))
    return SimpleNamespace(view=view, f=SimpleNamespace(army=lambda c: c.army, march=lambda c: c.march, worn=lambda c: {}), reaches={}, closed=set(), temper=SimpleNamespace(parts={}))


def jotuns(land=1, leader=JOTUN, march=1000):
    return [SimpleNamespace(number=1, march=march, unit=SimpleNamespace(kind=leader, province=land), army=[SimpleNamespace(number=2, kind=JOTUN)])]


def test_an_army_goes_straight_to_the_far_land_unless_told_otherwise(month):
    go = Range(month)
    assert game_tables.kind(JOTUN).march() >= 12
    assert go.near(jotuns()) == [2, 3]
    assert go.paths(5, jotuns())[1] == (2, 3) and go.seek(jotuns(), lambda p: p == 5) == 3
    assert month.view.far


def test_a_lame_leader_holds_his_army_back(month):
    assert Range(month).near(jotuns(march=6)) == [2]


def test_recruits_go_no_faster_than_the_leader_who_waits_for_them(month):
    go, fliers = Range(month), Counter({ICECLAD: 5})
    assert go.paths(5, [], fliers)[1][0] == 2 and go.paths(5, jotuns())[1][0] == 2
    assert choose_attacks.led(go, jotuns(leader=MILITIA), Counter({ICECLAD: 5}), 5, 1) == 5            # four months on foot, after one to recruit them


def test_a_land_supposed_to_be_won_costs_no_more_to_leave(month):
    month.view.mine -= {3}
    go = Range(month)
    assert 1 in go.near(jotuns(), 3)
    assert 1 not in go.near(jotuns(3))                      # standing there now, it is not ours


def test_land_of_others_is_crossed_at_a_price():
    """Plain land costs 3 to leave or to enter; that of others 4 more, 3 more for the stealthy and 1 more for fliers."""
    lands = row(0, 0, 0, 0, mine=(1,))                      # on foot 10 points into land 2 and 14 for each land after it
    far = lambda points, *skills: set(travel.reach(lands, 1, walker(points, *skills)))      # noqa: E731
    assert (far(23), far(24), far(38)) == ({2}, {2, 3}, {2, 3, 4})
    assert (far(20, travel.STEALTHY), far(21, travel.STEALTHY)) == ({2}, {2, 3})
    assert (far(14, travel.FLIES), far(15, travel.FLIES)) == ({2}, {2, 3})


def test_an_army_is_stealthy_only_if_everybody_is():
    sly = next(k for k in range(1, 4000) if known(k) and game_tables.kind(k).stealthy and not game_tables.kind(k).rides)
    assert travel.STEALTHY in travel.pace([sly], [sly]).skills
    assert travel.STEALTHY not in travel.pace([sly], [MILITIA]).skills
