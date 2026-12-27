"""How far armies get: the rules that marches in the real game bore out (scripts/measure_marching.py), and the part of the bot that uses them."""
from collections import Counter
from types import SimpleNamespace

import pytest

from claudeminions.bot.decisions import choose_attacks
from claudeminions.bot.decisions.march_range import MARCHING
from claudeminions.bot.questions import travel
from claudeminions.dominions import game_tables
from claudeminions.dominions.month_view import ways

FOREST, SWAMP = 128, 32
JOTUN, MILITIA, ICECLAD, KNIGHT, MAMMOTH = 1155, 83, 132, 64, 419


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


def test_snow_costs_nothing_to_those_at_home_in_it():
    winter = row(0, 0, 0, 0, turn=9)
    assert set(travel.reach(winter, 1, walker(12))) == {2}
    assert set(travel.reach(winter, 1, walker(12, travel.SNOWS))) == {2, 3}
    assert travel.SNOWS in travel.pace([JOTUN], [MAMMOTH]).skills                  # a rider goes by the mount: a mammoth
    assert travel.SNOWS not in travel.pace([JOTUN], [MILITIA]).skills


def test_some_lands_are_always_colder_or_warmer():
    for weather, border in ((travel.COLDER, 2), (travel.WARMER, 1)):                        # rivers freeze, passes open
        assert set(travel.reach(row(weather, weather, borders={(1, 2): border}), 1, walker(12))) == {2}
        assert not travel.reach(row(weather, 0, borders={(1, 2): border}), 1, walker(12))


def test_who_floats_crosses_passes_and_rivers_but_pays_like_a_walker():
    lands = row(0, 0, FOREST, borders={(1, 2): 1, (2, 3): 2})
    assert set(travel.reach(lands, 1, walker(13, travel.FLOATS))) == {2}
    assert set(travel.reach(lands, 1, walker(14, travel.FLOATS))) == {2, 3}


def test_the_first_step_is_always_allowed():
    assert travel.reach(row(SWAMP, SWAMP), 1, walker(2)) == {2: (14, 1)}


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
    return SimpleNamespace(view=view, f=SimpleNamespace(army=lambda c: c.army, afflictions=lambda u: []), reaches={}, temper=SimpleNamespace(parts={}))


def jotuns(land=1, leader=JOTUN):
    return [SimpleNamespace(number=1, unit=SimpleNamespace(kind=leader, province=land), army=[SimpleNamespace(number=2, kind=JOTUN)])]


def test_a_step_is_one_land_for_everybody(month):
    go = MARCHING(month)
    assert (go.near(jotuns()), go.paths(5, jotuns())[1], go.seek(jotuns(), lambda p: p == 5)) == ([2], (4, 2), 2)
    assert not month.view.far


def test_full_goes_straight_to_the_far_land(month):
    month.temper.parts["marching"] = "full"
    go = MARCHING(month)
    assert game_tables.kind(JOTUN).march() >= 12
    assert go.near(jotuns()) == [2, 3]
    assert go.paths(5, jotuns())[1] == (2, 3) and go.seek(jotuns(), lambda p: p == 5) == 3
    assert month.view.far


def test_a_lame_commander_holds_the_army_up(month):
    month.temper.parts["marching"] = "full"
    plain = game_tables.kind(JOTUN).march(True)
    assert (travel.lamed(JOTUN, []), travel.lamed(JOTUN, ["limp"]), travel.lamed(JOTUN, ["crippled", "blind"])) == (plain, plain - 4, plain // 4)
    month.f.afflictions = lambda u: ["crippled"]
    assert MARCHING(month).near(jotuns()) == [2]


def test_recruits_go_no_faster_than_the_leader_who_waits_for_them(month):
    month.temper.parts["marching"] = "full"
    go, fliers = MARCHING(month), Counter({ICECLAD: 5})
    assert go.paths(5, [], fliers)[1][0] == 2 and go.paths(5, jotuns())[1][0] == 2
    assert choose_attacks.led(go, jotuns(leader=MILITIA), Counter({ICECLAD: 5}), 5, 1) == 5            # four months on foot, after one to recruit them


def test_a_land_supposed_to_be_won_costs_no_more_to_leave(month):
    month.temper.parts["marching"] = "full"
    month.view.mine -= {3}
    go = MARCHING(month)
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
