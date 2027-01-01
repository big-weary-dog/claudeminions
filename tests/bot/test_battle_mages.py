"""Which fights call for mages, how many, with which gems, and what they are told to cast."""
from collections import Counter
from types import SimpleNamespace

import pytest

from claudeminions.bot.decisions import battle_mages, mage_strength


def person(number, land=1):
    return SimpleNamespace(number=number, name=str(number), order=0, target=0, unit=SimpleNamespace(province=land, kind=1))


ARMY = [person(99)]


@pytest.fixture
def month(monkeypatch):
    """Mages in land 1 by number, with the gems they carry, and an army of *men* there. Land 3 belongs to a rival."""
    def make(carried, men=50, lab=False, treasury=0, known=(), worth=300):
        mages = [person(i) for i in carried]
        monkeypatch.setattr(mage_strength, "worth", lambda m, c: worth)
        monkeypatch.setattr(battle_mages.spells, "for_battle", lambda view, c: list(known))
        monkeypatch.setattr(battle_mages.great_casters, "best", lambda m, c: None)
        monkeypatch.setattr(battle_mages.situation, "led", lambda view, c: [SimpleNamespace(kind=1)] * men)
        monkeypatch.setattr(battle_mages, "facing", lambda m, land: {2: 40})
        monkeypatch.setattr(battle_mages, "open_field", lambda m, team, land, start=0, months=0: fight(lambda aid: 0))
        monkeypatch.setattr(battle_mages.game_tables, "gold", lambda kind, leader=False: 200)
        monkeypatch.setattr(battle_mages, "Range", lambda m: SimpleNamespace(near=lambda team: [3], paths=lambda goal, team: {n: (abs(goal - n), n + (goal > n) - (goal < n)) for n in range(1, 9)}))
        f = SimpleNamespace(carried=lambda c: carried[c.number], levels=lambda c: {"earth": 2, "holy": 1}, skill=lambda c: {"earth": 2, "holy": 1}, battle_gems=lambda c: carried[c.number], gems={"earth": treasury}, commanders=mages, besieges=lambda land: False)
        view = SimpleNamespace(mine={1, 2}, holders={3: 7}, reports={n: SimpleNamespace(lab=lab) for n in (1, 2)})
        m = SimpleNamespace(f=f, view=view, moved=set(), casters={c.number: c for c in mages}, orders=[], dials=SimpleNamespace(months=8), chosen=[], parties=[], went={})
        m.do = lambda *a, quiet=False: m.orders.extend(a) or True
        m.all = lambda team, order, to=0: (m.moved.update(c.number for c in team), m.went.update({c.number: to for c in team}))
        return m, mages
    return make


def fight(gain, gold=2500, wins=lambda aid: 0.9):
    return battle_mages.Fight(3, gold, gain, wins)


def called(m, mages, gain, months=2, there=(), gold=2500):
    return len(battle_mages.choose(m, fight(gain, gold), list(there), [(c, months) for c in mages]))


def test_a_sure_fight_calls_nobody_and_a_close_one_as_many_as_pay(month):
    m, mages = month({i: {} for i in range(1, 31)})
    assert called(m, mages, lambda aid: 1000) == 0
    assert called(m, mages, lambda aid: 3000 * (1 - 1 / aid)) > 5
    assert called(m, mages, lambda aid: 300 * (1 - 1 / aid)) < 3


def test_ten_go_together_where_one_alone_would_change_nothing(month):
    m, mages = month({i: {} for i in range(1, 31)})
    ten = 1 + 1.15 * mage_strength.IN_WAR * battle_mages.FRONT.strength             # with ten at the front, not with nine
    assert called(m, mages, lambda aid: 5000 if aid > ten else 0) == 10
    assert called(m, mages, lambda aid: 500 if aid > ten else 0) == 0           # not for so little
    assert called(m, mages[10:], lambda aid: 5000 if aid > ten else 0, there=mages[:4]) == 6


def test_the_farther_the_way_the_fewer_go(month):
    m, mages = month({i: {} for i in range(1, 31)})
    gain = lambda aid: 3000 * (1 - 1 / aid)          # noqa: E731
    assert called(m, mages, gain, months=1) > called(m, mages, gain, months=6) > 0


def test_every_mage_needs_soldiers_before_him(month):
    m, mages = month({i: {} for i in range(1, 31)})
    assert called(m, mages, lambda aid: 100_000 * aid, gold=700) == 700 // mage_strength.SCREEN


def test_a_storm_is_worth_something_only_with_a_good_chance(month, monkeypatch):
    m, _ = month({})
    m.f.facts = lambda land: {"fort": 2}
    monkeypatch.setattr(battle_mages, "prize_of", lambda m, t: 1000)
    monkeypatch.setattr(battle_mages.fort_sieges, "gold", lambda men: 2500)
    monkeypatch.setattr(battle_mages.fort_sieges, "gold_to_storm", lambda *_: 3700)
    monkeypatch.setattr(battle_mages.fort_probes, "mages", lambda m, land: 0.0)
    monkeypatch.setattr(battle_mages.fort_sieges, "chance_to_storm", lambda fort, ours, inside, mages, theirs: 0.25 + mages / 5000)
    m.dials.mourned, m.dials.ahead = lambda months: 0.75, 4
    storm = battle_mages.storm(m, 3, Counter({1: 100}), Counter())
    assert storm.gain(1) == storm.gain(1.8) == 0 and storm.gain(2) > 0


def test_whoever_reaches_the_attack_goes_along(month, monkeypatch):
    m, (c,) = month({1: {}})
    monkeypatch.setattr(battle_mages, "open_field", lambda m, team, land: fight(lambda aid: 5000 * aid))
    c.unit.province = 2
    assert [x.number for x in battle_mages.along(m, ARMY, 3)] == [99, 1]
    assert battle_mages.along(m, ARMY, 4) == ARMY                               # out of his reach
    m.moved = {1}
    assert battle_mages.along(m, ARMY, 3) == ARMY


def test_mages_leave_for_a_siege_only_when_it_is_time(month):
    m, mages = month({1: {}})
    battle_mages.to_siege(m, 4, mages, 5)
    assert not m.went
    battle_mages.to_siege(m, 4, mages, 3)
    assert m.went == {1: 2}


def test_they_stand_at_the_front_only_where_that_wins_more_than_it_costs(month, monkeypatch):
    m, mages = month({i: {} for i in range(1, 9)})

    def x(wins, land=3):
        monkeypatch.setattr(battle_mages, "open_field", lambda *_: fight(lambda aid: 3000 * wins(aid), wins=wins))
        m.orders.clear()
        battle_mages.prepare(m, mages, [person(99, 1)], land)
        return {o["x"] for o in m.orders if o["do"] == "battle place"}
    assert x(lambda aid: 1 - 0.5 / aid) == {battle_mages.FRONT.x}
    assert x(lambda aid: 0.99) == {battle_mages.BEHIND.x}                       # won anyway: there they only die
    assert x(lambda aid: 0.99, land=2) == {battle_mages.FRONT.x}                # whoever comes to us thinks that he can win
    m.f.besieges = lambda land: True
    assert x(lambda aid: 1 - 0.5 / aid) == {battle_mages.IN_STORM.x}


def test_in_a_storm_they_stay_behind_the_soldiers():
    storm = battle_mages.Fight(3, 2500, lambda aid: 3000 * aid, lambda aid: 1 - 0.5 / aid, True)
    assert storm.best([300] * 8, 1600)[1] == battle_mages.IN_STORM


def test_they_choose_their_spells_themselves(month):
    m, mages = month({1: {}})
    battle_mages.prepare(m, mages, ARMY, 3)
    assert [o["steps"] for o in m.orders if o["do"] == "battle script"] == [[]]


def test_who_would_give_himself_up_for_others_is_told_what_to_cast(month, monkeypatch):
    slave = SimpleNamespace(name="Communion Slave", number=5, effect=23, amount=1 << 58, needs={"earth": 1})
    strike = SimpleNamespace(name="Strike", number=6, effect=2, amount=9, needs={"earth": 1})
    m, mages = month({1: {}}, known=[slave, strike])
    monkeypatch.setattr(battle_mages.spell_worth, "script", lambda *_: [strike] * 5)
    battle_mages.prepare(m, mages, ARMY, 3)
    assert [o["steps"] for o in m.orders if o["do"] == "battle script"] == [[6] * 5]


def test_three_gems_of_each_path_and_only_in_a_laboratory(month):
    m, (c,) = month({1: {"earth": 2}}, lab=True, treasury=50)
    battle_mages.supply(m, c)
    assert [(o["path"], o["gems"]) for o in m.orders] == [("earth", 1)]
    m, (c,) = month({1: {}}, treasury=50)
    battle_mages.supply(m, c)
    assert not m.orders
