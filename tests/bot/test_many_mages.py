"""How many mages we hire, and the temples and forts that are built for more of them."""
from collections import Counter
from types import SimpleNamespace

import pytest

from claudeminions.bot.decisions import assign_leaders, building, many_mages
from claudeminions.dominions import game_tables

MAGE, HOLY_MAGE = 1, 2


@pytest.fixture
def realm(monkeypatch):
    """Four forts with laboratories: 1 has a temple, 2 trains nobody without one, 3 trains one mage more with one, 4 gains nothing."""
    from dataclasses import dataclass

    @dataclass
    class Land:
        fort: int = 1
        lab: bool = True
        temple: bool = False
    view = SimpleNamespace(reports={1: Land(temple=True), 2: Land(), 3: Land(), 4: Land()}, mine=set(range(1, 21)))
    offers = {1: {MAGE: 100}, 2: {}, 3: {MAGE: 100}, 4: {MAGE: 150}}
    monkeypatch.setattr(many_mages.buildings, "forts", lambda v: [1, 2, 3, 4])
    monkeypatch.setattr(many_mages.recruitable_units, "hiring", lambda v, n: {
        "commanders": offers[n] | ({HOLY_MAGE: 300} if v.reports[n].temple and n in (2, 3) else {})})
    monkeypatch.setattr(game_tables, "kind", lambda k: SimpleNamespace(mage=True))
    return view


def test_temples_go_first_where_no_mage_can_be_trained_without(realm):
    assert many_mages.temple_sites(realm) == [2, 3]


def test_a_fort_is_begun_when_a_mage_from_each_other_can_still_be_paid(realm, monkeypatch):
    monkeypatch.setattr(many_mages, "fort_price", lambda nation: 1000)
    month = lambda gold: SimpleNamespace(view=realm, f=SimpleNamespace(gold=gold, nation=5))        # noqa: E731
    assert many_mages.month_of_mages(realm) == 350
    assert many_mages.another_fort(month(1350)) and not many_mages.another_fort(month(1349))
    realm.mine = set(range(12))                                 # too few lands for a fifth
    assert not many_mages.another_fort(month(9000))


def test_the_first_year_stays_for_land():
    assert [many_mages.every_fort(SimpleNamespace(f=SimpleNamespace(turn=t))) for t in (1, 12, 13)] == [False, False, True]


def test_an_idle_captain_comes_from_farther_away_when_the_gold_is_for_mages(monkeypatch):
    captain = SimpleNamespace(number=7, unit=SimpleNamespace(province=1))
    go = SimpleNamespace(paths=lambda n, team: {1: (3, 2)})
    for name, what in {"free": lambda *a: [captain], "crowds": lambda v, few: {4: 30}, "worth": lambda v, n, led=0: 30 - led,
                       "affordable": lambda v, n: (1, 50), "room": lambda c: 30}.items():
        monkeypatch.setattr(assign_leaders, name, what)
    size = lambda c: 30                                             # noqa: E731
    assert assign_leaders.fetch(None, go, set(), 0, size) == ([], Counter())                    # one is hired there instead
    assert assign_leaders.fetch(None, go, set(), 0, size, 3) == ([{"do": "move", "who": 7, "to": 2}], Counter({4: 30}))


def test_the_ceiling_is_as_before(monkeypatch):
    monkeypatch.setattr(building, "MAGES", lambda m: False)
    monkeypatch.setattr(building, "forts", lambda v: [1, 2])
    monkeypatch.setattr(building, "forts_wanted", lambda *a: 2)
    assert building.enough(SimpleNamespace(view=None, temper=SimpleNamespace(forts=1, mages=4), dials=None))
