"""Our god, once he is awake: the attack plan has him before anything else."""
from types import SimpleNamespace

import pytest

from claudeminions.bot.decisions import army_moves, choose_attacks, idle_commanders, magic
from claudeminions.bot.questions import fight_outcome, fighting_god, unit_strength
from claudeminions.dominions import game_tables, pretender

LION, CAPTAIN = 2958, 34
IMPRISONED = -7


@pytest.fixture
def realm(monkeypatch):
    """A god and a captain with two soldiers in our land 1. *steps* is where everyone's orders end up."""
    monkeypatch.setattr(game_tables, "kind", lambda k: SimpleNamespace(map_move=16, mage=k == LION, leads=80))
    monkeypatch.setattr(game_tables, "gold", lambda k, commander=False: 100 if commander else 10)
    god, captain = (SimpleNamespace(number=n, name=name, order=0, unit=SimpleNamespace(province=1, kind=k)) for n, name, k in ((1, "Leo", LION), (2, "Tom", CAPTAIN)))
    monkeypatch.setattr(fighting_god, "stands", lambda view, c: c.unit.kind)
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


def test_he_is_counted_once(monkeypatch):
    view = SimpleNamespace(orders=SimpleNamespace(nation=5, army=lambda c: []), gods={5: "Leo"})
    monkeypatch.setattr(fighting_god, "stands", lambda view, c: c.unit.kind)
    alone = SimpleNamespace(name="Leo", unit=SimpleNamespace(kind=LION))
    us = fight_outcome.Army.of(view, [alone])
    assert us.men == 1 and {g.kind: g.count for g in us.line} == {LION: 1}


def test_a_god_who_cannot_walk_is_no_fighter(realm, monkeypatch):
    view, god, _ = realm
    monkeypatch.setattr(game_tables, "kind", lambda k: SimpleNamespace(map_move=0))
    assert not fighting_god.fights(view, god) and fighting_god.awake(view) is None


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
    told, his = [], [("battle place", "attack", None), ("battle script", None, [3, 1])]
    m = SimpleNamespace(view=view, f=view.orders, do=lambda *orders, quiet: told.extend(orders))
    army_moves.arrange(m, god)
    assert [(o["do"], o.get("order"), o.get("steps")) for o in told] == his

    told.clear()                                                        # men whom somebody gave him get their orders as well
    view.orders.army = lambda c: [SimpleNamespace(kind=40)] * 2
    monkeypatch.setattr(army_moves.formations, "FORMATION", lambda m, c, land: [{"do": "arrange"}])
    army_moves.arrange(m, god)
    assert [(o["do"], o.get("order"), o.get("steps")) for o in told] == [("arrange", None, None), *his]


def test_before_the_walls_of_a_fort_he_goes_on_with_the_siege(realm, monkeypatch):
    view, god, _ = realm
    asked = []
    monkeypatch.setattr(choose_attacks, "besiege", lambda m, team: asked.append(team) or True)
    monkeypatch.setattr(choose_attacks.commander_skills, "armies", lambda view, least: [])
    monkeypatch.setattr(choose_attacks.army_moves, "errand", lambda m: None)
    monkeypatch.setattr(choose_attacks.army_moves, "WATCH", lambda m: None)
    monkeypatch.setattr(choose_attacks, "gathered", lambda m, teams, levies: 1 / 0 if teams else {}["nobody left to send"])
    with pytest.raises(KeyError):
        choose_attacks.war(SimpleNamespace(view=view, f=view.orders, memory={}, moved=set(), mark=lambda name: None))
    assert asked == [[god]]


def test_a_forecast_hears_what_he_wears_casts_and_is_blessed_with(monkeypatch):
    view = SimpleNamespace(orders=SimpleNamespace(nation=5, worn=lambda c: {0: 230}), gods={5: "Leo"},
                           blessings=(pretender.blessings()["Fortitude"].number,))
    monkeypatch.setattr(fighting_god, "spells", lambda view, god: [s.number for s in game_tables.spells() if s.name == "Personal Ironskin"])
    titan, captain = (SimpleNamespace(name=name, unit=SimpleNamespace(kind=kind, health=70)) for name, kind in (("Leo", 600), ("Tom", CAPTAIN)))
    him = game_tables.kind(fighting_god.stands(view, titan))
    assert (him.health, him.protection, him.fortified) == (70, 16, True) and "Blacksteel Plate" in him.armour
    assert fighting_god.stands(view, captain) == CAPTAIN
