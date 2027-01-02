"""A mage without an army runs, and never in a real fight."""
from types import SimpleNamespace

import pytest

from claudeminions.bot.decisions import lone_mages
from claudeminions.dominions import order_codes

MAGE, CAPTAIN = 1, 2


@pytest.fixture
def month(monkeypatch):
    """Lands 1 and 2 are ours, 2 with a fort; 3 is not."""
    monkeypatch.setattr(lone_mages.fighting_god, "awake", lambda v: None)
    monkeypatch.setattr(lone_mages.game_tables, "kind", lambda k: SimpleNamespace(mage=k == MAGE))
    monkeypatch.setattr(lone_mages.game_tables, "gold", lambda k, chief=False: 200 if chief else 10)
    monkeypatch.setattr(lone_mages.situation, "led", lambda v, c: c.men)
    monkeypatch.setattr(lone_mages.situation, "idle_troops", lambda v, n: [])
    land = lambda fort: SimpleNamespace(fort=fort, fort_holder=5, defence=0)                                   # noqa: E731
    m = SimpleNamespace(view=SimpleNamespace(mine={1, 2}, reports={1: land(0), 2: land(1)}), stands={})
    m.f = SimpleNamespace(nation=5, commanders=[], army=lambda c: c.men, battle_plan=lambda c: {"stand": {"order": m.stands.get(c.number, "cast spells")}})
    m.do = lambda *orders, quiet=False: m.stands.update({o["who"]: o["order"] for o in orders if "order" in o})
    return m


def someone(number, land, kind=MAGE, men=0, to=0):
    return SimpleNamespace(number=number, unit=SimpleNamespace(province=land, kind=kind), men=[SimpleNamespace(kind=9)] * men,
                           order=order_codes.MOVE if to else order_codes.DEFEND, target=to)


def test_only_a_mage_alone_in_the_open_runs(month):
    month.f.commanders = [someone(1, 1), someone(2, 2), someone(3, 1, CAPTAIN), someone(4, 1, to=3), someone(5, 2, to=1)]
    lone_mages.run_away(month)
    assert month.stands == {1: "retreat", 5: "retreat"}


@pytest.mark.parametrize("others", [[someone(2, 1, CAPTAIN, men=40)], [someone(2, 2, CAPTAIN, men=40, to=1)]])
def test_he_stands_again_as_soon_as_an_army_is_with_him(month, others):
    month.stands, month.f.commanders = {1: "retreat"}, [someone(1, 1), *others]
    lone_mages.run_away(month)
    assert month.stands == {1: "cast spells"}


def test_he_stands_on_the_attack_and_in_a_fort_and_runs_when_the_army_leaves(month):
    month.stands, month.f.commanders = {1: "retreat", 2: "retreat"}, [someone(1, 1, to=3), someone(2, 1, to=2), someone(3, 1), someone(4, 1, CAPTAIN, men=40, to=3)]
    lone_mages.run_away(month)
    assert month.stands == {1: "cast spells", 2: "cast spells", 3: "retreat"}


def test_province_defence_counts_and_a_handful_of_men_does_not(month):
    month.f.commanders = [someone(1, 1), someone(2, 1, CAPTAIN, men=5)]
    lone_mages.run_away(month)
    assert month.stands == {1: "retreat"}
    month.view.reports[1].defence = 25
    lone_mages.run_away(month)
    assert month.stands == {1: "cast spells"}
