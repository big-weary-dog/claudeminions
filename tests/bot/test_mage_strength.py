from collections import Counter
from types import SimpleNamespace

import pytest

from claudeminions.bot.decisions import mage_strength


def person(number, land):
    return SimpleNamespace(number=number, unit=SimpleNamespace(province=land))


@pytest.fixture
def month(monkeypatch):
    """Two armies of 50 and 100 in land 1, and mages of whom one is elsewhere."""
    armies = [[person(1, 1)], [person(2, 1)]]
    monkeypatch.setattr(mage_strength.commander_skills, "armies", lambda view, least: armies)
    monkeypatch.setattr(mage_strength.situation, "led", lambda view, c: [0] * {1: 50, 2: 100}[c.number])
    monkeypatch.setattr(mage_strength.unit_strength, "soldiers", lambda view, team, more: Counter({5: sum(50 * c.number for c in team)}))
    monkeypatch.setattr(mage_strength.game_tables, "gold", lambda kind: 10)
    m = SimpleNamespace(view=SimpleNamespace(mine={1, 2}, holders={3: 7}, near=lambda land: [3]), f=SimpleNamespace(research=dict.fromkeys(mage_strength.battle_mages.SCHOOLS, 3)), moved=set(), casters={n: person(n, 1 if n < 16 else 2) for n in range(10, 17)})
    return m, armies


def test_mages_are_shared_between_the_armies_where_they_stand(month):
    m, (small, large) = month
    assert mage_strength.with_them(m, small) == 2 and mage_strength.with_them(m, large) == 4
    assert mage_strength.with_them(m, small + large) == 6


def test_a_mage_is_worth_more_the_more_we_have_studied(month):
    m, (small, _) = month
    assert mage_strength.counted(m, small) == 1 + 2 * 2 * mage_strength.WORTH / 500
    m.f.research = dict.fromkeys(mage_strength.battle_mages.SCHOOLS, 1)
    assert mage_strength.counted(m, small) == 1


def test_who_has_orders_already_no_longer_counts(month):
    m, (small, large) = month
    mage_strength.with_them(m, small)
    m.moved |= {10, 11, 12}
    assert mage_strength.with_them(m, small + large) == 3


def test_without_battle_mages_the_odds_are_those_of_the_soldiers(month):
    m, (small, _) = month
    m.casters = None
    assert mage_strength.counted(m, small) == 1
