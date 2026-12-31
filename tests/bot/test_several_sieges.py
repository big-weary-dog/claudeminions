"""Several forts are besieged at once, each squad before one of them."""
from types import SimpleNamespace

import pytest

from claudeminions.bot.decisions.campaign import Campaign


@pytest.fixture
def plan():
    """Forts 1 and 9 at the ends of a row of lands, and squads of ours in land 5. A fort falls to two squads, and more of them add little."""
    made = Campaign.__new__(Campaign)
    made.ours = [SimpleNamespace(land=5, gold=100 + i) for i in range(4)]
    made.storms = {1: (0, False), 9: (0, False)}
    made.ways_to = {n: [{x: (abs(x - n), 0) for x in range(1, 10)}] * 4 for n in made.storms}
    made.m = SimpleNamespace(dials=SimpleNamespace(months=8))
    made.fall = lambda n, some: (0.0, 1000.0 + len(some) if len(some) > 1 else 0.0)
    return made


def test_whoever_stands_before_a_fort_counts_for_it_and_those_on_the_way_for_the_fort_they_get_nearer_to(plan):
    assert plan.besiegers([1, 1, 9, 5]) == {1: ((1, 0), (1, 1)), 9: ((1, 2),)}
    assert plan.besiegers([4, 4, 6, 6]) == {1: ((4, 0), (4, 1)), 9: ((4, 2), (4, 3))}
    assert plan.besiegers([5, 5, 5, 5]) == {1: (), 9: ()}


def test_those_on_the_way_go_where_they_add_most(plan):
    plan.ours[0].land = plan.ours[1].land = 1               # these two are enough for fort 1
    plan.ways_to[9] = [{x: (abs(x - 1) + 1, 0) for x in range(1, 10)}] * 4         # the other fort now lies on the same way
    assert plan.besiegers([1, 1, 4, 4]) == {1: ((0, 0), (0, 1)), 9: ((5, 2), (5, 3))}
