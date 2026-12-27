"""Which lot of soldiers is worth most when the dead have to be bought again."""
import pytest

from claudeminions.battles import battle_forecast, soldier_battle
from claudeminions.bot.questions import good_parties, recruit_value
from claudeminions.dominions.install import find_install

pytestmark = pytest.mark.skipif(find_install() is None, reason="reads the installed game")

CHEAP, GOOD, PRICES = {28: 40}, {38: 20}, {28: 7, 38: 11}


def foretold(monkeypatch, says):
    """*says* gives the chance to win and the share lost for each army."""
    recruit_value._judged.cache_clear()
    monkeypatch.setattr(battle_forecast, "KNOWN", lambda ours, theirs: battle_forecast.Outcome(*says({g.kind: g.count for g in ours if not g.chief}), 1.0))
    monkeypatch.setattr(soldier_battle, "judge", lambda squads, *_, **__: soldier_battle.Outcome(*says({s.kind: s.count for s in squads}), 1.0, 0.0))


def test_who_loses_fewer_is_taken_if_both_win(monkeypatch):
    foretold(monkeypatch, lambda men: (0.9, 0.4 if 28 in men else 0.05))
    assert recruit_value.wisest([CHEAP, GOOD], {}, PRICES) == GOOD
    assert recruit_value.wisest([GOOD, CHEAP], {}, PRICES) == GOOD


def test_land_counts_for_more_than_a_few_dead(monkeypatch):
    foretold(monkeypatch, lambda men: (0.9, 0.2) if 28 in men else (0.5, 0.05))
    assert recruit_value.wisest([GOOD, CHEAP], {}, PRICES) == CHEAP


def test_the_first_stays_unless_another_is_clearly_better(monkeypatch):
    foretold(monkeypatch, lambda men: (0.9, 0.1))
    assert recruit_value.wisest([{38: 21}, GOOD], {}, PRICES) == {38: 21}
    assert recruit_value.wisest([CHEAP, {}, CHEAP], {}, PRICES) == CHEAP
    assert recruit_value.wisest([{}], {}, PRICES) == {}


def test_they_fight_beside_those_who_stand_there(monkeypatch):
    seen = []
    foretold(monkeypatch, lambda men: seen.append(men) or (0.9, 0.1))
    recruit_value.wisest([CHEAP, GOOD], {17: 40}, PRICES)
    assert all(17 in men for men in seen) and {28: 40, 17: 40} in seen
    seen.clear()
    recruit_value.wisest([CHEAP, GOOD], {17: 1}, PRICES)             # hardly anybody: two months of the same
    assert {28: 80, 17: 1} in seen


def test_worth_is_land_less_the_gold_and_iron_of_the_dead():
    from claudeminions.dominions import game_tables
    p = good_parties.Party({38: 10}, 1, 110, 1.0, 0.1, 0.0, 0.0)
    lands, fights = good_parties.row(1.0, 0.1)
    assert recruit_value.worth(p) == pytest.approx(good_parties.LAND * lands - (110 + 10 * game_tables.kind(38).arms) * 0.1 * fights)


def test_a_hopeless_lot_does_not_fight_on(monkeypatch):
    fought = []
    foretold(monkeypatch, lambda men: (0.0, 1.0) if 28 in men else (0.9, 0.1))
    judge = soldier_battle.judge
    monkeypatch.setattr(soldier_battle, "judge", lambda squads, *a, **k: fought.append(squads[0].kind) or judge(squads, *a, **k))
    assert recruit_value.wisest([GOOD, CHEAP], {}, PRICES) == GOOD
    assert fought.count(28) == fought.count(38) == len(recruit_value.HEATS)      # nobody is left to fight it out with
    recruit_value._judged.cache_clear()
    fought.clear()
    assert recruit_value.wisest([CHEAP, GOOD], {}, PRICES) == GOOD
    assert fought.count(28) == fought.count(38) == 12


def test_many_soldiers_fight_fewer_battles(monkeypatch):
    fought = []
    foretold(monkeypatch, lambda men: (0.9, 0.0))
    judge = soldier_battle.judge
    monkeypatch.setattr(soldier_battle, "judge", lambda squads, *a, **k: fought.append(squads[0].kind) or judge(squads, *a, **k))
    recruit_value.wisest([CHEAP, {38: 40}], {17: 460}, PRICES)
    assert len(fought) == 2 * (12 * recruit_value.CROWD // (2 * 460 + 80))
