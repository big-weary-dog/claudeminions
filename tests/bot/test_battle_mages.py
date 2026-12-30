"""Who goes to war with which gems, and what he is told to cast."""
from types import SimpleNamespace

import pytest

from claudeminions.bot.decisions import battle_mages
from claudeminions.dominions import game_tables


@pytest.fixture
def month(monkeypatch):
    """Mages in land 1 by number, with the gems they carry, and an army of *men* there."""
    def make(carried, men=50, lab=False, treasury=0, known=()):
        mages = [SimpleNamespace(number=i, name=str(i), unit=SimpleNamespace(province=1, kind=1)) for i in carried]
        monkeypatch.setattr(battle_mages.spells, "for_battle", lambda view, c: list(known))
        monkeypatch.setattr(battle_mages.situation, "led", lambda view, c: [SimpleNamespace(kind=1)] * men)
        monkeypatch.setattr(battle_mages, "facing", lambda m, land: {2: 40})
        monkeypatch.setattr(battle_mages, "Range", lambda m: SimpleNamespace(near=lambda team: [3]))
        f = SimpleNamespace(carried=lambda c: carried[c.number], levels=lambda c: {"earth": 2, "holy": 1}, gems={"earth": treasury})
        m = SimpleNamespace(f=f, view=SimpleNamespace(mine={1}, holders={3: 7}, near=lambda land: [3], reports={1: SimpleNamespace(lab=lab)}), moved=set(), casters={c.number: c for c in mages}, orders=[])
        m.do = lambda *a, quiet=False: m.orders.extend(a) or True
        return m, mages
    return make


ARMY = [SimpleNamespace(number=99, unit=SimpleNamespace(province=1, kind=1))]


def test_one_mage_for_every_five_soldiers_but_none_for_a_small_army(month):
    many = {i: {} for i in range(1, 31)}
    assert [len(battle_mages.along(month(many, men)[0], ARMY, 3)) - 1 for men in (30, 50, 90, 500)] == [0, 10, 18, 20]


def test_no_mage_goes_where_only_independents_are_near(month):
    m, _ = month({1: {}})
    m.view.holders = {3: 2}
    assert battle_mages.along(m, ARMY, 3) == ARMY


def test_nobody_goes_to_war_before_the_schools_teach_him_how(month, monkeypatch):
    m, mages = month({1: {}, 2: {}}, known=["any"])
    monkeypatch.setattr(battle_mages.situation, "present", lambda view: mages)
    monkeypatch.setattr(battle_mages.game_tables, "kind", lambda kind: SimpleNamespace(mage=True))
    m.view.gods, m.f.nation, m.f.army, m.casters = {}, 5, lambda c: [], None
    m.f.research = dict.fromkeys(battle_mages.SCHOOLS, battle_mages.READY) | {"Evocation": 0}
    battle_mages.many(m)
    assert m.casters is None
    m.f.research["Evocation"] = battle_mages.READY
    battle_mages.many(m)
    assert len(m.casters) == 1


def test_they_choose_their_spells_themselves(month):
    m, _ = month({1: {}})
    battle_mages.along(m, ARMY, 3)
    assert [o["steps"] for o in m.orders if o["do"] == "battle script"] == [[]]


def test_who_would_give_himself_up_for_others_is_told_what_to_cast(month, monkeypatch):
    slave = SimpleNamespace(name="Communion Slave", number=5, effect=23, amount=1 << 58, needs={"earth": 1})
    strike = SimpleNamespace(name="Strike", number=6, effect=2, amount=9, needs={"earth": 1})
    m, _ = month({1: {}}, known=[slave, strike])
    monkeypatch.setattr(battle_mages.spell_worth, "script", lambda *_: [strike] * 5)
    monkeypatch.setattr(battle_mages.spell_worth, "worth", lambda *_: 1.0)
    battle_mages.along(m, ARMY, 3)
    assert [o["steps"] for o in m.orders if o["do"] == "battle script"] == [[6] * 5]


def test_three_gems_of_each_path_and_only_in_a_laboratory(month):
    m, (c,) = month({1: {"earth": 2}}, lab=True, treasury=50)
    battle_mages.supply(m, c)
    assert [(o["path"], o["gems"]) for o in m.orders] == [("earth", 1)]
    m, (c,) = month({1: {}}, treasury=50)
    battle_mages.supply(m, c)
    assert not m.orders


def test_a_mage_from_another_land_meets_the_army_where_it_attacks_but_not_where_it_stays(month):
    m, (c,) = month({1: {}})
    c.unit.province = 2
    assert [x.number for x in battle_mages.along(m, ARMY, 3)] == [99, 1]
    assert battle_mages.along(m, ARMY, 1) == ARMY
    assert battle_mages.along(m, ARMY, 4) == ARMY
