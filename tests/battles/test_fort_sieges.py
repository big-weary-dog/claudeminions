from types import SimpleNamespace

import pytest

from claudeminions.battles import fort_sieges
from claudeminions.battles.fort_sieges import attack, chance_to_storm, defence, gold, gold_to_storm, months_to_breach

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
    assert forts == sorted(forts) and forts[0] == pytest.approx(450 / 0.95 / fort_sieges.OUR_ARMIES * 4 ** (1 / fort_sieges.STEEP))
    assert gold_to_storm(1, ours, chance=0.5) < forts[0] < gold_to_storm(1, ours, {ARCHER: 20}) < gold_to_storm(1, ours, {ARCHER: 40})


def test_mages_add_as_much_behind_any_soldiers():
    alone, more = {HEAVY: 40}, {HEAVY: 40, LIGHT: 40}
    assert attack(alone, 500) - attack(alone) == attack(more, 500) - attack(more) == 500
    assert defence(1, {}, 500) - defence(1) == 500 * fort_sieges.MAGES_INSIDE
    assert chance_to_storm(1, {}, mages=500) == 0                               # but alone they do not storm


def test_masons_pull_more_and_the_mindless_mend_less(monkeypatch):
    kind = lambda **more: SimpleNamespace(**{"strength": 10, "flies": False, "abilities": {}, "flags": (), "morale": 10} | more)        # noqa: E731
    kinds = {1: kind(), 2: kind(flies=True), 3: kind(abilities={"siegebonus": 5}), 4: kind(morale=50)}
    monkeypatch.setattr(fort_sieges.game_tables, "kind", kinds.get)
    assert [fort_sieges.pull({k: 10}) for k in kinds] == [10, 20, 60, 10]
    nobody = fort_sieges.mending(1)
    assert [fort_sieges.mending(1, {k: 80}) - nobody for k in (1, 4)] == pytest.approx([40, 5])


def test_nobody_storms_nothing():
    with pytest.raises(ValueError, match="Nobody"):
        gold_to_storm(1, {})


def test_the_chance_of_a_storm_is_what_the_gold_says():
    ours = {HEAVY: 80}
    need = gold_to_storm(3, ours, {LIGHT: 30}, chance=0.8) / gold(ours)
    assert chance_to_storm(3, {HEAVY: round(80 * need)}, {LIGHT: 30}) == pytest.approx(0.8, abs=0.01)
    assert chance_to_storm(1, {}) == 0
