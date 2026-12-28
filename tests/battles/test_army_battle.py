"""An army against an army: right at the ends and in the directions that need no measuring."""
from __future__ import annotations

import pytest

from claudeminions.battles.army_battle import Leader, Squad, battle, chance, lined_up
from claudeminions.battles.fighter import fighter, tougher

HOPLITE, MILITIA, BARBARIAN, CAPTAIN, ARCHER = 40, 18, 139, 34, 17


def army(*squads: Squad, garrison: bool = False) -> list:
    return lined_up([Leader(CAPTAIN)], squads, garrison)


def against(count: int, foes: int, **orders) -> float:
    return battle(army(Squad({HOPLITE: count}, 2, **orders)), army(Squad({MILITIA: foes}, 2, order="none"), garrison=True), plays=100).win


def test_many_beat_few():
    assert against(60, 8) > 0.95
    assert against(3, 80) < 0.05


def test_more_men_win_more_often():
    wins = [against(n, 45) for n in (8, 16, 32)]
    assert wins == sorted(wins) and wins[0] < wins[-1]


def test_even_armies_win_as_often_as_they_lose():
    even = army(Squad({BARBARIAN: 30}, 2))
    assert battle(even, even, plays=400).win == pytest.approx(0.5, abs=0.12)


def test_a_buff_goes_in():
    plain = army(Squad({HOPLITE: 14}, 2))
    hard = [t if t.chief else t._replace(one=tougher(fighter(HOPLITE), 6)) for t in plain]
    foe = army(Squad({MILITIA: 45}, 2, order="none"), garrison=True)
    assert battle(hard, foe, plays=100).win > battle(plain, foe, plays=100).win


def test_the_same_question_gets_the_same_answer():
    assert against(16, 45) == against(16, 45)


def test_an_army_without_its_leader_runs_at_once():
    foe = army(Squad({MILITIA: 10}, 2, order="none"), garrison=True)
    told = battle([t for t in army(Squad({HOPLITE: 40}, 2)) if not t.chief], foe)
    assert told.win == 0 and told.rounds == 1


def test_squads_follow_their_leaders():
    ours = lined_up([Leader(CAPTAIN, across=-10), Leader(CAPTAIN, across=10)], [Squad({HOPLITE: 5}, across=8), Squad({HOPLITE: 5}, across=-8)])
    theirs = lined_up([Leader(CAPTAIN, across=-10), Leader(CAPTAIN, across=10)], [Squad({HOPLITE: 5}, across=8), Squad({HOPLITE: 5}, across=-8)], garrison=True)
    assert [t.leader for t in ours if not t.chief] == [0, 1] and [t.leader for t in theirs if not t.chief] == [1, 0]


def test_the_chance_follows_both_forecasts_and_is_never_certain():
    assert 0 < chance(0, 0) < chance(0.5, 0.2) < chance(0.5, 0.8) < chance(1, 1) < 1
