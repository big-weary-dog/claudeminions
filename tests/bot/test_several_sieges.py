"""Everybody is there for one land or fort, however far away it is."""
from types import SimpleNamespace

import pytest

from claudeminions.bot.decisions.campaign import Campaign


@pytest.fixture
def plan():
    """Lands 1 to 9 in a row, forts of theirs in 1 and 9, ours between them, and four squads in land 5. A fort falls to two squads, more add little."""
    made = Campaign.__new__(Campaign)
    made.ours = [SimpleNamespace(land=5, gold=100 + i, team=()) for i in range(4)]
    made.mine, made.shut_in, made.storms = set(range(2, 9)), set(), {1: (0, False), 9: (0, False)}
    made.guards = made.value = {n: 1000.0 for n in range(1, 10)}
    made.marches, made.aims, made.gods = {}, {}, None
    made.go = SimpleNamespace(paths=lambda goal, team: {x: (abs(x - goal), 0) for x in {*made.mine, goal}}, near=lambda team, x: [x - 1, x + 1])
    made.m = SimpleNamespace(dials=SimpleNamespace(patience=0.85))
    made.fall = lambda n, some: (0.0, (1000.0 + len(some)) * 0.85 ** max(away for away, _ in some) if len(some) > 1 else 0.0)
    made.hope = lambda n, gold: (500.0, 0.9) if gold > 150 else (0.0, 0.0)
    return made


def test_forts_far_away_are_shared_out(plan):
    plan.share_out([5, 5, 5, 5])
    assert sorted(plan.aims.values()) == [1, 1, 9, 9]


def test_whoever_stands_before_a_fort_counts_for_it_and_the_others_for_the_one_they_are_meant_for(plan):
    plan.aims = {0: 1, 1: 1, 2: 1, 3: 9}
    assert plan.besiegers([1, 4, 9, 5]) == {1: ((1, 0), (4, 1)), 9: ((1, 2), (5, 3))}


def test_each_step_towards_a_land_far_away_is_worth_something(plan):
    plan.storms = {}
    plan.share_out([5, 5, 5, 5])
    who = [i for i, n in plan.aims.items() if n == 1]
    assert len(who) == 2
    worth = []
    for x in (5, 4, 3):
        to = [5, 5, 5, 5]
        to[who[0]] = x                                  # one alone goes ahead, the other stays
        there = {n: sum(s.gold for s, y in zip(plan.ours, to) if y == n) for n in to}
        worth.append(plan.later_months(to, there, there, {}))
    assert worth[0] < worth[1] < worth[2]


def test_nobody_is_meant_for_a_land_that_is_attacked_now(plan):
    plan.storms = {}
    plan.share_out([1, 5, 5, 5])
    assert set(plan.aims.values()) == {9}


def test_our_god_is_at_risk_later_as_he_is_now(plan):
    plan.hope, plan.gods = lambda n, gold: (500.0, 0.9), 0
    plan.mourned = {(1, (0,), 0.9): 200.0}
    plan.storms = {}
    assert plan.promise(1, [(1, 0)]) == pytest.approx(0.85 * 300)
    assert plan.promise(1, [(1, 1)]) == pytest.approx(0.85 * 500)
