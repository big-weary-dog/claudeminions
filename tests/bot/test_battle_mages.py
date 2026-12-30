"""Who goes to war with which gems, and what he casts."""
from collections import Counter
from types import SimpleNamespace

import pytest

from claudeminions.bot.decisions import battle_mages
from claudeminions.bot.questions import army_spells
from claudeminions.dominions import game_tables


def spell(name, gems=0, number=1, marks=(), **needs):
    return SimpleNamespace(name=name, gems=gems, number=number, marks=marks, needs=needs)


ELEMENTAL, STONES = spell("Summon Earth Elemental", 1, 7, earth=3), spell("Curse of Stones", 3, 8, earth=3)


@pytest.fixture
def month(monkeypatch):
    def make(known, carried, lab=False, treasury=0):
        mages = [SimpleNamespace(number=i, name=str(i), unit=SimpleNamespace(province=1, kind=1)) for i in carried]
        monkeypatch.setattr(army_spells, "castable", lambda view, c: known)
        monkeypatch.setattr(battle_mages.situation, "led", lambda view, c: [SimpleNamespace(kind=1)] * 50)
        monkeypatch.setattr(battle_mages.matchups, "shoots", lambda kind: False)
        f = SimpleNamespace(carried=lambda c: carried[c.number], gems={"earth": treasury})
        m = SimpleNamespace(f=f, view=SimpleNamespace(mine={1}, reports={1: SimpleNamespace(lab=lab)}), moved=set(), casters={c.number: c for c in mages}, orders=[])
        m.do = lambda *a, quiet=False: m.orders.extend(a) or True
        return m, mages
    return make


ARMY = [SimpleNamespace(number=99, unit=SimpleNamespace(province=1, kind=1))]


def test_a_spell_for_the_whole_army_is_cast_by_one(month):
    m, _ = month([STONES], {1: {"earth": 9}, 2: {"earth": 9}})
    assert [c.number for c in battle_mages.along(m, ARMY, 1)] == [99, 1]
    assert [o["steps"] for o in m.orders if o["do"] == "battle script"] == [[8]]


def test_a_mage_casts_as_often_as_his_gems_last_and_stays_away_without(month):
    m, _ = month([ELEMENTAL], {1: {"earth": 3}, 2: {}})
    assert [c.number for c in battle_mages.along(m, ARMY, 1)] == [99, 1]
    assert [o["steps"] for o in m.orders if o["do"] == "battle script"] == [[7, 7, 7]]


def test_who_protects_the_army_does_it_once_and_then_casts_as_he_likes(month):
    m, _ = month([spell("Fog Warriors", 1, 9, marks={22}, air=4)], {1: {"air": 15}, 2: {"air": 15}})
    battle_mages.along(m, ARMY, 1)
    assert [o["steps"] for o in m.orders if o["do"] == "battle script"] == [[9], [9]]


def test_gems_for_three_fights_and_only_in_a_laboratory(month):
    m, (c,) = month([ELEMENTAL], {1: {"earth": 2}}, lab=True, treasury=50)
    battle_mages.supply(m, c)
    assert [(o["path"], o["gems"]) for o in m.orders] == [("earth", 13)]
    m, (c,) = month([ELEMENTAL], {1: {}}, treasury=50)
    battle_mages.supply(m, c)
    assert not m.orders


def test_a_lucky_pick_makes_a_caster():
    earth, fire = 1 << 7 + game_tables.PATHS.index("earth"), 1 << 7 + game_tables.PATHS.index("fire")
    smith = SimpleNamespace(levels=Counter(earth=2), magic=[(earth | fire, 100), (earth | fire, 10)])
    assert army_spells.chance(smith, {"earth": 2}) == pytest.approx(1)
    assert army_spells.chance(smith, {"earth": 3}) == pytest.approx(1 - 0.5 * 0.95)
    assert army_spells.chance(smith, {"earth": 4}) == pytest.approx(0.5 * 0.05)


def test_a_mage_from_another_land_meets_the_army_where_it_attacks_but_not_where_it_stays(month, monkeypatch):
    m, (c,) = month([ELEMENTAL], {1: {"earth": 5}})
    c.unit.province = 2
    monkeypatch.setattr(battle_mages, "Range", lambda m: SimpleNamespace(near=lambda team: [3]))
    assert [x.number for x in battle_mages.along(m, ARMY, 3)] == [99, 1]
    assert battle_mages.along(m, ARMY, 1) == ARMY
    assert battle_mages.along(m, ARMY, 4) == ARMY
