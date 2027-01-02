"""How many mages we hire, and the temples and forts that are built for more of them."""
from collections import Counter
from types import SimpleNamespace

import pytest

from claudeminions.bot.decisions import assign_leaders, building, hire_mages, many_mages, raise_soldiers
from claudeminions.dominions import game_tables

MAGE, HOLY_MAGE = 1, 2


@pytest.fixture
def realm(monkeypatch):
    """Four forts with laboratories: 1 has a temple, 2 trains nobody without one, 3 trains one mage more with one, 4 gains nothing. All are palisades, with
    one place for commanders a month, and a mage takes two."""
    from dataclasses import dataclass

    @dataclass
    class Land:
        fort: int = 1
        lab: bool = True
        temple: bool = False
        building: int = 0
    view = SimpleNamespace(reports={1: Land(temple=True), 2: Land(), 3: Land(), 4: Land()}, mine=set(range(1, 21)))
    offers = {1: {MAGE: 100}, 2: {}, 3: {MAGE: 100}, 4: {MAGE: 150}}
    monkeypatch.setattr(many_mages.buildings, "forts", lambda v: [1, 2, 3, 4])
    monkeypatch.setattr(many_mages.recruitable_units, "hiring", lambda v, n: {
        "commanders": offers[n] | ({HOLY_MAGE: 300} if v.reports[n].temple and n in (2, 3) else {})})
    monkeypatch.setattr(game_tables, "kind", lambda k: SimpleNamespace(mage=True, place=2))
    monkeypatch.setattr(many_mages.land_production, "places", lambda v, n: 1)
    monkeypatch.setattr(many_mages.land_production, "free_places", lambda v, n: 0 if n == 1 else 1)
    return view


def test_temples_go_first_where_no_mage_can_be_trained_without(realm):
    assert many_mages.temple_sites(realm) == [2, 3]


def test_a_temple_goes_up_beside_a_fort_that_is_not_finished(realm):
    realm.reports[2].fort, realm.reports[2].building = 0, 1
    assert many_mages.temple_sites(realm) == [2, 3]


def test_there_are_as_many_places_as_the_lands_can_pay_mages_for(realm, monkeypatch):
    """Forts 1, 3 and 4 train mages of 100, 100 and 150 gold, one every second month: 58 gold a place on average. In fort 1 one is on the way."""
    m = SimpleNamespace(view=realm)
    assert many_mages.next_mages(realm) == 250 and many_mages.month_of_mages(realm) == 175
    monkeypatch.setattr(many_mages.land_production, "upkeep", lambda v: 200)
    for income, more in ((1000, 10), (500, 2), (300, 0)):
        monkeypatch.setattr(many_mages.land_production, "income", lambda v, income=income: income)
        assert many_mages.places_to_come(m) == more
    realm.reports[2].building = 2                               # one step bigger: a place more is coming already
    monkeypatch.setattr(many_mages.land_production, "income", lambda v: 500)
    monkeypatch.setattr(many_mages.fort_types, "kind", lambda k: SimpleNamespace(places=k))
    assert many_mages.places_to_come(m) == 1


def test_the_first_year_stays_for_land_while_there_is_free_land():
    month = lambda turn, beside: SimpleNamespace(f=SimpleNamespace(turn=turn), view=SimpleNamespace(mine={1}, near=lambda n: [2], holders={1: 5, 2: beside}))      # noqa: E731
    assert [many_mages.MAGES(month(t, 0)) for t in (1, 12, 13)] == [False, False, True]
    assert many_mages.MAGES(month(5, 9))                   # only a rival beside us


def test_an_idle_captain_comes_from_farther_away_when_the_gold_is_for_mages(monkeypatch):
    captain = SimpleNamespace(number=7, unit=SimpleNamespace(province=1))
    go = SimpleNamespace(paths=lambda n, team: {1: (3, 2)})
    for name, what in {"free": lambda *a: [captain], "crowds": lambda v, few: {4: 30}, "worth": lambda v, n, led=0: 30 - led,
                       "affordable": lambda v, n: (1, 50), "room": lambda c: 30}.items():
        monkeypatch.setattr(assign_leaders, name, what)
    size = lambda c: 30                                             # noqa: E731
    assert assign_leaders.fetch(None, go, set(), 0, size) == ([], Counter())                    # one is hired there instead
    assert assign_leaders.fetch(None, go, set(), 0, size, 3) == ([{"do": "move", "who": 7, "to": 2}], Counter({4: 30}))


def test_a_laboratory_goes_to_the_land_whose_mages_bring_the_most_new_magic(monkeypatch):
    from dataclasses import make_dataclass
    Land = make_dataclass("Land", [("fort", int, 0), ("lab", bool, False), ("building", int, 0), ("fort_holder", int, 5)])
    magic = {11: {"earth": 3, "fire": 1}, 12: {"water": 1}, 13: {"earth": 2}, 14: {"earth": 4}, 15: {"earth": 4}}
    reports = {1: Land(), 2: Land(), 3: Land(), 4: Land(building=1), 5: Land(fort_holder=6)}
    v = SimpleNamespace(mine={1, 2, 3, 4, 5}, reports=reports)
    monkeypatch.setattr(game_tables, "kind", lambda k: SimpleNamespace(number=k, mage=True))
    monkeypatch.setattr(many_mages.mage_value, "likely", lambda k: magic[k.number])
    monkeypatch.setattr(many_mages.mage_value, "reach", lambda v: {"water": 3, "earth": 1})
    monkeypatch.setattr(many_mages.recruitable_units, "hiring", lambda v, n: {"commanders": {10 + n: 200} if v.reports[n].lab else {}})
    m = SimpleNamespace(view=v, f=SimpleNamespace(nation=5))
    assert many_mages.strangers(m) == 1                         # not the water that we have, nor where a fort goes up, nor a besieged land
    monkeypatch.setattr(many_mages.mage_value, "reach", lambda v: {"water": 3, "earth": 4, "fire": 1})
    assert many_mages.strangers(m) is None


def test_a_mage_with_a_new_path_is_hired_before_a_better_scholar(monkeypatch):
    scholar = SimpleNamespace(number=1, mage=True, place=2, levels={"water": 2})
    wizard = SimpleNamespace(number=2, mage=True, place=2, levels={"earth": 1})
    monkeypatch.setattr(game_tables, "kind", lambda k: {1: scholar, 2: wizard}[k])
    monkeypatch.setattr(hire_mages.recruitable_units, "hiring", lambda v, n: {"commanders": {1: 100, 2: 100}})
    monkeypatch.setattr(hire_mages.mage_value, "research", lambda k: 9 if k is scholar else 7)
    monkeypatch.setattr(hire_mages.mage_value, "likely", lambda k: k.levels)
    v = SimpleNamespace(reports={4: SimpleNamespace(fort=0)}, orders=SimpleNamespace(turn=30))
    assert hire_mages.mage(v, 4, 500) == (1, 100)
    assert hire_mages.mage(v, 4, 500, None, {"water": 2}) == (2, 100)
    assert hire_mages.mage(v, 4, 500, None, {"water": 2, "earth": 1}) == (1, 100)          # one is enough


def test_the_nearest_captain_without_work_is_called(monkeypatch):
    captain = lambda n: SimpleNamespace(number=n, unit=SimpleNamespace(province=n))                 # noqa: E731
    monkeypatch.setattr(raise_soldiers, "Range", lambda m: SimpleNamespace(paths=lambda land, team: {1: (3, 2), 2: (1, 9), 3: (4, 8)}))
    near, far = captain(2), captain(3)
    assert raise_soldiers.nearest(None, [captain(1), near, far], 9) is near
    assert raise_soldiers.nearest(None, [far], 9) is None                                   # too far: one is hired


def test_what_is_left_is_kept_while_a_fort_or_temple_is_wanted(monkeypatch):
    m = SimpleNamespace(temples=[])
    for mages, forts, temples, saves in ((True, 1, [], True), (True, 0, [], False), (True, 0, [2], True), (False, 1, [2], False)):
        monkeypatch.setattr(many_mages, "MAGES", lambda m, mages=mages: mages)
        monkeypatch.setattr(many_mages, "places_to_come", lambda m, forts=forts: forts)
        m.temples = temples
        assert many_mages.saves(m) == saves
