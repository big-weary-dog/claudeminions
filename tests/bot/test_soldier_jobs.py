"""How much gold soldiers are needed for, and the forts that the rest of it builds."""
from collections import Counter
from types import SimpleNamespace

import pytest

from claudeminions.bot.decisions import building, hire_mages, many_mages, soldier_jobs
from claudeminions.bot.questions import land_production, unit_strength
from claudeminions.dominions import game_tables


@pytest.mark.parametrize("ours, armies, forts, hold, take", [
    (1000, {2: 400}, {}, 0, 0),                       # twice as strong as the only army beside us
    (1000, {2: 1500, 3: 600}, {}, 500, 2000),         # weaker than one of them
    (1000, {2: 900, 3: 200}, {3: 800, 2: 3000}, 0, 600)])     # the weakest fort counts, not the best held land
def test_soldiers_are_bought_to_hold_and_to_take(monkeypatch, ours, armies, forts, hold, take):
    monkeypatch.setattr(soldier_jobs, "ours", lambda m: ours)
    monkeypatch.setattr(soldier_jobs, "rivals", lambda m: sorted(armies))
    monkeypatch.setattr(soldier_jobs.win_chances.Foe, "of", lambda m, n: SimpleNamespace(might=armies[n] * unit_strength.WORTH_OF_GOLD))
    monkeypatch.setattr(soldier_jobs.fort_probes, "holds", lambda m, n: forts[n])
    m = SimpleNamespace(view=SimpleNamespace(mine=[], reports={n: SimpleNamespace(fort=n in forts, fort_holder=9) for n in armies}), f=SimpleNamespace(nation=5))
    assert (soldier_jobs.to_hold(m), soldier_jobs.to_take(m)) == (hold, take)


def test_upkeep_is_a_fifteenth_of_the_price_and_half_of_that_for_sacred_units(monkeypatch):
    monkeypatch.setattr(game_tables, "gold", lambda k, commander=False: 150 if commander else 30)
    monkeypatch.setattr(game_tables, "kind", lambda k: SimpleNamespace(sacred=k == 2))
    unit = lambda kind, owner=5, rider=0: SimpleNamespace(kind=kind, owner=owner, rider=rider, number=0)              # noqa: E731
    mage = SimpleNamespace(kind=1, owner=5, rider=0, number=7)
    orders = SimpleNamespace(nation=5, commanders=[SimpleNamespace(unit=mage)], units={1: mage, 2: unit(1), 3: unit(2), 4: unit(1, owner=6), 5: unit(1, rider=2)})
    assert land_production.upkeep(SimpleNamespace(orders=orders)) == 10 + 2 + 1


@pytest.fixture
def realm(monkeypatch):
    """Six lands in a row, all of them good places from the first to the last. A fort costs 1,000 gold."""
    monkeypatch.setattr(building, "bill", lambda m, n: 1000)
    monkeypatch.setattr(building, "ready", lambda m, n: 5)
    monkeypatch.setattr(building, "raises", lambda view: [])
    monkeypatch.setattr(building, "fort_sites", lambda view: [1, 2, 3, 4, 5, 6])
    monkeypatch.setattr(building, "unfinished", lambda view: [])
    monkeypatch.setattr(building, "Range", lambda m: SimpleNamespace(walk=lambda n, pace: {x: (abs(x - n), n) for x in range(1, 7)}))
    monkeypatch.setattr(building.travel, "pace", lambda kinds: None)
    monkeypatch.setattr(building, "walk", lambda m, c, n: abs(c.unit.province - n))
    monkeypatch.setattr(building, "builders_among_locals", lambda m, sites: [])
    return SimpleNamespace(view=SimpleNamespace(near=lambda n: [n - 1, n + 1]), f=SimpleNamespace(nation=5), memory={})


def people(**lands):
    return {int(who[1:]): SimpleNamespace(number=int(who[1:]), unit=SimpleNamespace(province=n)) for who, n in lands.items()}


def test_as_many_forts_are_planned_as_the_gold_pays_once_the_builders_are_there(realm):
    plan = lambda gold, a_month, many=9: building.assign_masons(realm, people(c1=1, c2=3, c3=6), many, gold, a_month)[0]          # noqa: E731
    assert plan(3000, 0) == {1: 1, 3: 2, 6: 3}
    assert plan(2000, 0) == {1: 1, 3: 2}
    assert plan(3000, 0, many=1) == {1: 1}
    assert plan(500, 0) == {}


def test_no_two_new_forts_side_by_side_and_whoever_is_on_the_way_goes_on(realm):
    assert building.assign_masons(realm, people(c1=1, c2=2), 9, 5000, 0)[0] == {1: 1, 3: 2}
    realm.memory["masons"] = {"1": 5}
    assert building.assign_masons(realm, people(c1=1), 9, 5000, 0)[0] == {5: 1}


def test_a_fort_that_nobody_works_on_comes_first_and_costs_nothing(realm, monkeypatch):
    monkeypatch.setattr(building, "unfinished", lambda view: [6])
    assert building.assign_masons(realm, people(c1=1), 9, 0, 0)[0] == {6: 1}


def test_a_fort_is_made_bigger_before_a_new_one_is_begun(realm, monkeypatch):
    monkeypatch.setattr(building, "raises", lambda view: [2])
    monkeypatch.setattr(building, "bill", lambda m, n: 600 if n == 2 else 1000)
    monkeypatch.setattr(building, "ready", lambda m, n: 3 if n == 2 else 5)
    monkeypatch.setattr(building, "fort_sites", lambda view: [1, 4])
    assert building.assign_masons(realm, people(c1=1), 9, 1600, 0)[0] == {2: 1}
    assert building.assign_masons(realm, people(c1=1, c2=1), 9, 1600, 0)[0] == {2: 1, 1: 2}


def test_where_nobody_is_left_a_builder_is_hired_on_the_spot(realm, monkeypatch):
    monkeypatch.setattr(building, "builders_among_locals", lambda m, sites: [(0, 55, 8, 4), (0, 55, 8, 6)])
    plan, hires = building.assign_masons(realm, people(c1=1), 9, 3000, 0)
    assert plan == {1: 1} and hires == {4: (8, 4, 1), 6: (8, 6, 1)}
    assert building.assign_masons(realm, people(c1=1), 9, 1000, 1000)[1] == {4: (8, 4, 1)}          # the second is paid from next month's income


@pytest.mark.parametrize("builders, waiting, hired", [([], [], True), ([7], [], False), ([], [(4, 1)], False)])
def test_a_priest_is_hired_first_if_nobody_can_build_a_temple(monkeypatch, builders, waiting, hired):
    PRIEST, MAGE = 4, 5
    monkeypatch.setattr(game_tables, "kind", lambda k: SimpleNamespace(number=k, priest=k == PRIEST, mage=k == MAGE))
    monkeypatch.setattr(hire_mages, "MAGES", lambda m: True)
    monkeypatch.setattr(many_mages, "temple_builders", lambda m: builders)
    monkeypatch.setattr(hire_mages, "mage", lambda *a: (MAGE, 200))
    monkeypatch.setattr(hire_mages, "magic_of_ours", lambda m: Counter())
    monkeypatch.setattr(hire_mages.game_tables, "spells", lambda: [])
    m = SimpleNamespace(f=SimpleNamespace(turn=20, gold=500, provinces={1: SimpleNamespace(commanders=waiting)}), temples=[1], memory={}, dials=SimpleNamespace(mage_month=1),
                        view=SimpleNamespace(mine=[1], reports={1: SimpleNamespace(fort=0)}), temper=SimpleNamespace(priests=0, mages=1))
    assert hire_mages.specialists(m, 1, {PRIEST: 85, MAGE: 200}) == [(PRIEST, 85)] * hired + [(MAGE, 200)]
