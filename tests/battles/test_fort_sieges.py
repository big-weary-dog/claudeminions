import pytest

from claudeminions.battles import fort_sieges
from claudeminions.battles.fort_sieges import chance_to_storm, gold, gold_to_storm, months_to_breach

HEAVY, LIGHT, ARCHER = 67, 62, 50


@pytest.mark.parametrize("fort, men, months", [(1, 80, 4), (1, 120, 2), (1, 160, 2), (2, 160, 4), (2, 20, None)])
def test_a_fort_is_breached_in_the_month_it_was_in_staged_sieges(fort, men, months):
    assert months_to_breach(fort, {HEAVY: men}, {LIGHT: 10}) == months


def test_what_is_left_of_the_walls_counts_and_who_is_inside_mends_them():
    assert months_to_breach(1, {HEAVY: 80}, walls=0) == 0 and months_to_breach(1, {HEAVY: 80}, walls=1) == 1
    assert months_to_breach(1, {HEAVY: 80}, {LIGHT: 200}) is None


def test_a_storm_takes_more_gold_against_a_larger_fort_and_more_men_and_for_a_better_chance():
    ours = {HEAVY: 80}
    forts = [gold_to_storm(f, ours) for f in (1, 2, 3, 4)]
    assert forts == sorted(forts) and forts[0] == pytest.approx(450 / 0.95 * 4 ** (1 / fort_sieges.STEEP))
    assert gold_to_storm(1, ours, chance=0.5) < forts[0] < gold_to_storm(1, ours, {ARCHER: 20}) < gold_to_storm(1, ours, {ARCHER: 40})


def test_an_army_of_many_types_needs_more_gold():
    assert gold_to_storm(1, {HEAVY: 80}) < gold_to_storm(1, {HEAVY: 40, LIGHT: 40}) == gold_to_storm(1, {HEAVY: 40, LIGHT: 40, ARCHER: 0})


def test_nobody_storms_nothing():
    with pytest.raises(ValueError, match="Nobody"):
        gold_to_storm(1, {})


def test_the_chance_of_a_storm_is_what_the_gold_says():
    ours = {HEAVY: 80}
    need = gold_to_storm(3, ours, {LIGHT: 30}, chance=0.8) / gold(ours)
    assert chance_to_storm(3, {HEAVY: round(80 * need)}, {LIGHT: 30}) == pytest.approx(0.8, abs=0.01)
    assert chance_to_storm(1, {}) == 0
