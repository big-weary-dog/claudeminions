from collections import Counter
from types import SimpleNamespace

import pytest

from claudeminions.bot.decisions import mage_strength


def person(number, land):
    return SimpleNamespace(number=number, unit=SimpleNamespace(province=land))


@pytest.fixture
def month(monkeypatch):
    """Two armies of 50 and 100 in land 1, who cost 10 gold each, and mages as good as 100 gold of soldiers, of whom one is elsewhere."""
    armies = [[person(1, 1)], [person(2, 1)]]
    monkeypatch.setattr(mage_strength.commander_skills, "armies", lambda view, least: armies)
    monkeypatch.setattr(mage_strength.situation, "led", lambda view, c: [0] * {1: 50, 2: 100}[c.number])
    monkeypatch.setattr(mage_strength.unit_strength, "soldiers", lambda view, team, more: Counter({5: sum(50 * c.number for c in team)}))
    monkeypatch.setattr(mage_strength.game_tables, "gold", lambda kind: 10)
    monkeypatch.setattr(mage_strength, "worth", lambda m, c: 100)
    return SimpleNamespace(view=None, moved=set(), casters={n: person(n, 1 if n < 16 else 2) for n in range(10, 17)}), armies


def test_mages_are_shared_between_the_armies_where_they_stand(month):
    m, (small, large) = month
    assert mage_strength.with_them(m, small) == [100] * 2 and mage_strength.with_them(m, large) == [100] * 4
    assert mage_strength.counted(m, small + large) == 1 + 600 / 1500 * mage_strength.IN_WAR


def test_only_as_many_count_as_have_soldiers_before_them(month):
    m, (small, _) = month
    m.casters = {n: person(n, 1) for n in range(10, 100)}
    assert mage_strength.counted(m, small) == 1 + 500 // mage_strength.SCREEN * 100 / 500 * mage_strength.IN_WAR


def test_who_has_orders_already_no_longer_counts(month):
    m, (small, large) = month
    mage_strength.with_them(m, small)
    m.moved |= {10, 11, 12}
    assert len(mage_strength.with_them(m, small + large)) == 3


def test_without_battle_mages_the_odds_are_those_of_the_soldiers(month):
    m, (small, _) = month
    m.casters = None
    assert mage_strength.counted(m, small) == 1


def test_a_mage_is_worth_more_the_deeper_the_spells_he_can_cast(monkeypatch):
    monkeypatch.setattr(mage_strength.great_casters, "worth", lambda m, c: 0)
    spell = lambda level, fatigue=10: SimpleNamespace(level=level, gems=0, fatigue=fatigue, needs={"fire": 1})        # noqa: E731
    known = []
    monkeypatch.setattr(mage_strength.spells, "for_battle", lambda view, c: known)
    told = mage_strength.of_levels
    ask = lambda: mage_strength.worth(SimpleNamespace(view=None, f=SimpleNamespace(skill=lambda c: {"fire": 1, "air": 0})), person(1, 1))       # noqa: E731
    known[:] = [spell(1)] * 9
    assert ask() == told([1] * 5) > 0                                            # shallow spells win fights too: eight such mages did on the stage
    known += [spell(5)] * 5 + [spell(9, 200)] * 5                               # he would fall asleep over the deepest
    assert ask() == told([5] * 5) > told([1] * 5) * 5


def test_a_fourth_great_caster_counts_as_an_ordinary_mage():
    great, ordinary = 3000.0, mage_strength.ORDINARY
    assert mage_strength.aid([great] * 5, 10_000) == (3 * great + 2 * ordinary) * mage_strength.IN_WAR
