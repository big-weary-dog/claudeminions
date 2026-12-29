"""Our god, once he is awake: the attack plan has him before anything else."""
from types import SimpleNamespace

import pytest

from claudeminions.bot.decisions import army_moves, choose_attacks, idle_commanders, magic
from claudeminions.bot.questions import fighting_god, unit_strength
from claudeminions.dominions import game_tables

LION, CAPTAIN = 2958, 34
IMPRISONED = -7


@pytest.fixture
def realm(monkeypatch):
    """A god and a captain with two soldiers in our land 1. *steps* is where everyone's orders end up."""
    monkeypatch.setattr(game_tables, "kind", lambda k: SimpleNamespace(map_move=16, mage=k == LION, leads=80))
    monkeypatch.setattr(game_tables, "gold", lambda k, commander=False: 100 if commander else 10)
    god, captain = (SimpleNamespace(number=n, name=name, order=0, unit=SimpleNamespace(province=1, kind=k)) for n, name, k in ((1, "Leo", LION), (2, "Tom", CAPTAIN)))
    orders = SimpleNamespace(nation=5, commanders=[god, captain], army=lambda c: [SimpleNamespace(kind=40)] * 2 if c is captain else [])
    return SimpleNamespace(orders=orders, gods={5: "Leo"}, mine={1}), god, captain


def test_a_god_fights_from_the_month_he_is_awake(realm):
    view, god, _ = realm
    assert fighting_god.awake(view) is god
    god.unit.province = IMPRISONED
    assert fighting_god.awake(view) is None


def test_he_is_a_soldier_in_front_and_a_captain_is_not(realm, monkeypatch):
    view, god, captain = realm
    monkeypatch.setattr(unit_strength.matchups, "dismounted", lambda bodies: bodies)
    assert unit_strength.soldiers(view, [god, captain]) == {LION: 1, 40: 2}


def test_his_death_costs_more_than_a_captains(realm):
    view, god, captain = realm
    assert [choose_attacks.price(view, choose_attacks.Party((c,), 1)) for c in (god, captain)] == [fighting_god.PRICE, 120]


def test_the_attack_plan_has_him_before_the_search_for_sites(realm, monkeypatch):
    """He used to search every land that he had just taken, and so he fought every second month only."""
    view, _, _ = realm
    worked = []
    monkeypatch.setattr(magic, "works", lambda m, c: worked.append(c.name))
    magic.magic(SimpleNamespace(view=view, f=view.orders))
    assert worked == ["Tom"]


def test_he_works_if_there_is_nothing_to_attack(realm, monkeypatch):
    view, _, _ = realm
    worked = []
    monkeypatch.setattr(magic, "works", lambda m, c: worked.append(c.name))
    monkeypatch.setattr(idle_commanders, "household", lambda view, wandered: 1 / 0)          # what comes after is not asked here
    with pytest.raises(ZeroDivisionError):
        view.orders.levels = lambda c: {}
        idle_commanders.errands(SimpleNamespace(view=view, f=view.orders, memory={}, moved=set()))
    assert worked == ["Leo"]


def test_he_casts_on_himself_and_then_attacks(realm, monkeypatch):
    view, god, _ = realm
    known = [SimpleNamespace(name=n, number=i) for i, n in enumerate(("Personal Stoneskin", "Personal Ironskin", "Fire Shield", "Body Ethereal"))]
    monkeypatch.setattr(fighting_god, "castable", lambda view, god: known)
    assert fighting_god.spells(view, god) == [3, 1]                     # the better skin replaces the other
    told = []
    army_moves.arrange(SimpleNamespace(view=view, do=lambda *orders, quiet: told.extend(orders)), god)
    assert [(o["do"], o.get("order"), o.get("steps")) for o in told] == [("battle place", "attack", None), ("battle script", None, [3, 1])]
