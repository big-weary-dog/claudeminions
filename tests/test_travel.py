"""How far armies get: the rules that marches in the real game bore out (scripts/travel.py), and the part of the brain that uses them."""
from types import SimpleNamespace

import pytest

from pforge.players import gamedata
from pforge.players.ask import travel
from pforge.players.brain.marching import MARCHING
from pforge.players.view import ways

FOREST, SWAMP = 128, 32
JOTUN, MILITIA, FLIER = 1155, 83, 14


def row(*terrain, mine=None, borders=None, turn=6):
    """Lands 1, 2, 3 ... in a row."""
    n = len(terrain)
    links = {p: [q for q in (p - 1, p + 1) if 1 <= q <= n] for p in range(1, n + 1)}
    return travel.Lands(links, dict(enumerate(terrain, 1)), {frozenset(k): v for k, v in (borders or {}).items()}, set(mine or links), turn)


def walker(points, *skills):
    return travel.Pace(points, frozenset(skills), False)


def test_plain_land_of_ours_costs_six_a_step_and_snow_keeps_some_spare():
    assert set(travel.reach(row(0, 0, 0, 0), 1, walker(14))) == {2, 3}
    assert set(travel.reach(row(0, 0, 0, 0, turn=9), 1, walker(14))) == {2}                 # the cold months keep a point for each half step
    assert set(travel.reach(row(0, 0, 0, 0, turn=9), 1, walker(14, travel.SNOW))) == {2, 3}


def test_the_first_step_is_always_allowed():
    assert travel.reach(row(SWAMP, SWAMP), 1, walker(2)) == {2: (15, 1)}


def test_the_ground_and_the_skill_for_it():
    assert set(travel.reach(row(0, FOREST, 0), 1, walker(14))) == {2}
    assert set(travel.reach(row(0, FOREST, 0), 1, walker(14, travel.FORESTS))) == {2, 3}
    assert set(travel.reach(row(0, FOREST, 0, borders={(1, 2): travel.ROAD, (2, 3): travel.ROAD}), 1, walker(12))) == {2, 3}


def test_an_army_may_attack_at_the_end_but_not_go_through():
    lands = row(0, 0, 0, 0, mine=(1, 2))
    assert set(travel.reach(lands, 1, walker(18))) == {2, 3}
    assert set(travel.reach(lands, 1, walker(16))) == {2}
    assert set(travel.reach(lands, 1, walker(20, travel.FLIES))) == {2, 3}
    assert set(travel.reach(row(0, 0, 0, 0, mine=(1, 2, 3)), 1, walker(20, travel.FLIES))) == {2, 3, 4}


def test_fliers_cross_what_stops_others():
    lands = row(0, 0, 0, borders={(1, 2): 1, (2, 3): 2})
    assert not travel.reach(lands, 1, walker(30))
    assert set(travel.reach(lands, 1, walker(20, travel.FLIES))) == {2, 3}
    lands.borders[frozenset((1, 2))] = 4
    assert not travel.reach(lands, 1, walker(20, travel.FLIES))


def test_the_slowest_decides_and_all_need_the_skill():
    slow = min((JOTUN, MILITIA), key=lambda k: gamedata.kind(k).map_move)
    assert travel.pace([JOTUN, MILITIA]).points == gamedata.kind(slow).map_move
    fliers = next(k for k in range(1, 3000) if known(k) and gamedata.kind(k).flies and not gamedata.kind(k).rides)
    assert travel.FLIES in travel.pace([fliers]).skills
    assert travel.FLIES not in travel.pace([fliers, MILITIA]).skills


def known(k):
    try:
        return bool(gamedata.kind(k))
    except gamedata.DataError:
        return False


@pytest.fixture
def month():
    """Six plain lands in a row, the first five ours, and an army of Jotuns in the first."""
    lands = row(*[0] * 6, mine=(1, 2, 3, 4, 5))
    near = lambda p: lands.links[p]                         # noqa: E731
    view = SimpleNamespace(links=lands.links, terrain=lands.terrain, borders={}, mine=lands.mine, blocked=set(), orders=SimpleNamespace(turn=6), far=False,
                           near=near, paths=lambda goal: ways(goal, near, lands.mine))
    return SimpleNamespace(view=view, f=SimpleNamespace(army=lambda c: c.army), reaches={}, temper=SimpleNamespace(parts={}))


def jotuns(land=1):
    return [SimpleNamespace(unit=SimpleNamespace(kind=JOTUN, province=land), army=[SimpleNamespace(kind=JOTUN)])]


def test_a_step_is_one_land_for_everybody(month):
    go = MARCHING(month)
    assert (go.near(jotuns()), go.paths(5, jotuns())[1], go.seek(jotuns(), lambda p: p == 5)) == ([2], (4, 2), 2)
    assert not month.view.far


def test_full_goes_straight_to_the_far_land(month):
    month.temper.parts["marching"] = "full"
    go = MARCHING(month)
    assert gamedata.kind(JOTUN).map_move >= 14
    assert go.near(jotuns()) == [2, 3]
    assert go.paths(5, jotuns())[1] == (2, 3) and go.seek(jotuns(), lambda p: p == 5) == 3
    assert month.view.far


def test_a_land_supposed_to_be_won_costs_no_more_to_leave(month):
    month.temper.parts["marching"] = "full"
    month.view.mine -= {3}
    month.view.terrain[3] = SWAMP
    go = MARCHING(month)
    assert 1 in go.near(jotuns(), 3)
    assert 1 not in go.near(jotuns(3))                      # standing there now, it is not ours
