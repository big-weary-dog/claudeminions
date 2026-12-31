"""Our god, once he is awake: the attack plan has him before anything else."""
from collections import Counter
from types import SimpleNamespace

import pytest

from claudeminions.bot.decisions import army_moves, campaign, choose_attacks, god_life, idle_commanders, land_worth, magic, sieges, win_chances
from claudeminions.bot.decisions.temperament import STEWARD
from claudeminions.bot.questions import fight_outcome, fighting_god, unit_strength
from claudeminions.dominions import game_tables, pretender

LION, CAPTAIN = 2958, 34
IMPRISONED = -7


@pytest.fixture
def realm(monkeypatch):
    """A god and a captain with two soldiers in our land 1. *steps* is where everyone's orders end up."""
    monkeypatch.setattr(game_tables, "kind", lambda k: SimpleNamespace(map_move=16, mage=k == LION, leads=80, health=10, crew=(), rides=0))
    monkeypatch.setattr(game_tables, "gold", lambda k, commander=False: 100 if commander else 10)
    god, captain = (SimpleNamespace(number=n, name=name, order=0, unit=SimpleNamespace(province=1, kind=k, health=10)) for n, name, k in ((1, "Leo", LION), (2, "Tom", CAPTAIN)))
    monkeypatch.setattr(fighting_god, "stands", lambda view, c, men=False: c.unit.kind)
    orders = SimpleNamespace(nation=5, commanders=[god, captain], army=lambda c: [SimpleNamespace(kind=40, rider=0)] * 2 if c is captain else [])
    return SimpleNamespace(orders=orders, gods={5: "Leo"}, mine={1}, news=(), scores={}), god, captain


def test_a_god_fights_from_the_month_he_is_awake(realm):
    view, god, _ = realm
    assert fighting_god.awake(view) is god
    god.unit.province = IMPRISONED
    assert fighting_god.awake(view) is None


def test_he_is_a_soldier_by_himself_and_a_leader_where_men_go_with_him(realm, monkeypatch):
    view, god, captain = realm
    monkeypatch.setattr(unit_strength.matchups, "dismounted", lambda bodies: bodies)
    assert unit_strength.soldiers(view, [god]) == {LION: 1}
    assert unit_strength.soldiers(view, [god, captain]) == {40: 2}
    assert unit_strength.soldiers(view, [god], Counter({41: 3})) == {41: 3}
    monkeypatch.setattr(unit_strength, "army", lambda view, team: 0)
    monkeypatch.setattr(unit_strength, "bodies", lambda view, team: {})
    monkeypatch.setattr(fight_outcome.quick_battle, "drawn", lambda men, chiefs: [men, chiefs])
    monkeypatch.setattr(unit_strength, "men", lambda view, team, more: 0)
    assert fight_outcome.Army.of(view, [god, captain]).line == [{40: 2}, {LION: 1, CAPTAIN: 1}]


def test_he_is_counted_once(monkeypatch):
    view = SimpleNamespace(orders=SimpleNamespace(nation=5, army=lambda c: []), gods={5: "Leo"})
    monkeypatch.setattr(fighting_god, "stands", lambda view, c, men=False: c.unit.kind)
    alone = SimpleNamespace(name="Leo", unit=SimpleNamespace(kind=LION, health=10))
    us = fight_outcome.Army.of(view, [alone])
    assert us.men == 1 and {g.kind: g.count for g in us.line} == {LION: 1}


def test_a_dead_god_is_no_fighter(realm):
    view, god, _ = realm
    assert fighting_god.fights(view, god)
    god.unit.health = -8
    assert not fighting_god.fights(view, god)


def test_a_god_who_cannot_walk_is_no_fighter(realm, monkeypatch):
    view, god, _ = realm
    monkeypatch.setattr(game_tables, "kind", lambda k: SimpleNamespace(map_move=0))
    assert not fighting_god.fights(view, god) and fighting_god.awake(view) is None


def test_his_death_is_weighed_by_whether_he_falls_not_by_whether_the_army_wins(realm, monkeypatch):
    view, god, captain = realm
    assert [choose_attacks.price(view, choose_attacks.Party((c,), 1)) for c in (god, captain)] == [0, 120]
    curve = SimpleNamespace(chance=lambda odds, nation, men: 0.6)
    monkeypatch.setattr(win_chances, "against", lambda m, us, foe: SimpleNamespace(curve=curve, odds=1, holder=0))
    monkeypatch.setattr(win_chances.Army, "of", lambda view, team: team)
    monkeypatch.setattr(win_chances.Army, "by_himself", lambda kind: [kind])
    monkeypatch.setattr(win_chances.Foe, "of", lambda m, land: land)
    monkeypatch.setattr(god_life, "border", lambda m: [7, 8])
    monkeypatch.setattr(land_worth, "worth", lambda m: lambda target: 1000)
    monkeypatch.setattr(god_life.commander_skills, "armies", lambda view, least: [])
    m = SimpleNamespace(view=view, f=view.orders, dials=SimpleNamespace(months=8))
    assert god_life.life(m, god) == pytest.approx(fighting_god.PRICE + 8 * 0.6 * 1000)              # what he would win in the months ahead
    assert god_life.mourning(m, [captain], 7, 0.9) == 0
    assert god_life.mourning(m, [god], 7, 0.9) == pytest.approx(0.4 * god_life.life(m, god))        # by himself: whenever he loses
    assert 0 < god_life.mourning(m, [god, captain], 7, 0.99) < god_life.mourning(m, [god, captain], 7, 0.5)
    assert god_life.mourning(m, [god], 7, 0.99, Counter({40: 2})) == god_life.mourning(m, [god, captain], 7, 0.99)      # recruits shield him too


def test_his_life_is_worth_what_he_adds_to_the_army_that_he_helps_most(realm, monkeypatch):
    view, _, _ = realm
    chances = {("Leo",): 0.02, ("Captain",): 0.13, ("Captain", "Leo"): 0.46, ("Other",): 0.95, ("Other", "Leo"): 0.99}
    god, captain, other = (SimpleNamespace(name=name) for name in ("Leo", "Captain", "Other"))
    monkeypatch.setattr(win_chances.Army, "of", lambda view, team: tuple(c.name for c in team))
    monkeypatch.setattr(god_life.fighting_god, "stands", lambda view, c, men=False: LION)
    monkeypatch.setattr(god_life, "alone", lambda m, god, land: (land, chances[god.name,]))
    monkeypatch.setattr(win_chances.Foe, "of", lambda m, land: land)
    monkeypatch.setattr(win_chances, "against", lambda m, us, foe: SimpleNamespace(curve=SimpleNamespace(chance=lambda odds, nation, men: chances[us]), odds=1, holder=0))
    monkeypatch.setattr(god_life, "border", lambda m: [7])
    monkeypatch.setattr(land_worth, "worth", lambda m: lambda target: 1000)
    monkeypatch.setattr(god_life.commander_skills, "armies", lambda view, least: [[captain, god], [other]])
    monkeypatch.setattr(god_life.unit_strength, "men", lambda view, team: 10)
    m = SimpleNamespace(view=view, f=view.orders, dials=SimpleNamespace(months=8))
    assert god_life.life(m, god) == pytest.approx(fighting_god.PRICE + 8 * 0.33 * 1000)


def test_once_he_puts_on_arms_he_is_asked_about_again(realm, monkeypatch):
    """The arms are given before the attack plan, which used to weigh his life by the chances he had without them."""
    view, god, captain = realm
    armed, chances = [], {LION: 0.3, "armed": 0.8, "no spells": 0.2}
    monkeypatch.setattr(fighting_god, "stands", lambda view, c, men=False: "no spells" if men else "armed" if armed else LION)
    monkeypatch.setattr(win_chances.Army, "by_himself", lambda kind: kind)
    monkeypatch.setattr(win_chances, "against", lambda m, us, foe: SimpleNamespace(curve=SimpleNamespace(chance=lambda odds, nation, men: chances[us]), odds=1, holder=0))
    monkeypatch.setattr(win_chances.Foe, "of", lambda m, land: land)
    monkeypatch.setattr(god_life, "border", lambda m: [7])
    monkeypatch.setattr(god_life, "adds", lambda m, god, land: 0)
    monkeypatch.setattr(land_worth, "worth", lambda m: lambda target: 1000)
    m = SimpleNamespace(view=view, f=view.orders, dials=SimpleNamespace(months=8))
    assert god_life.mourning(m, [god], 7, 0.3) == pytest.approx(0.7 * (fighting_god.PRICE + 8 * 300))
    armed.append(True)
    assert god_life.mourning(m, [god], 7, 0.8) == pytest.approx(0.2 * (fighting_god.PRICE + 8 * 800))
    assert god_life.alone(m, god, 7, men=True)[1] == 0.2
    view.orders.army = lambda c: []                                     # a captain without soldiers is no shield
    assert god_life.mourning(m, [god, captain], 7, 0.8) == god_life.mourning(m, [god], 7, 0.8)


def test_the_weaker_he_is_the_likelier_he_falls_behind_men_who_win():
    strong, weak = (fighting_god.dies(alone, together=0.95, health=400) for alone in (0.95, 0.05))
    assert strong < weak < 0.15 < fighting_god.dies(0.05, together=0.3, health=400)


def test_he_falls_where_the_battle_is_lost_and_sooner_behind_few_men():
    assert fighting_god.dies(0.1, together=1, health=70) < 0.01
    few, usual, many = (fighting_god.dies(0.1, together=0.5, health=men * 12) for men in (6, 25, 100))
    assert 0.4 > few > usual > many > 0.05


def test_the_attack_plan_has_him_before_the_search_for_sites(realm, monkeypatch):
    """He used to search every land that he had just taken, and so he fought every second month only."""
    view, _, _ = realm
    worked = []
    monkeypatch.setattr(magic, "works", lambda m, c: worked.append(c.name))
    monkeypatch.setattr(magic.arming, "arm", lambda m: None)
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


def test_he_attacks_by_himself_and_stays_behind_men(realm, monkeypatch):
    view, god, _ = realm
    known = [SimpleNamespace(name=n, number=i) for i, n in enumerate(("Personal Stoneskin", "Personal Ironskin", "Fire Shield", "Body Ethereal"))]
    monkeypatch.setattr(fighting_god, "castable", lambda view, god: known)
    assert fighting_god.spells(view, god) == [3, 1]                     # the better skin replaces the other
    told, his = [], [("battle place", "attack", None), ("battle script", None, [3, 1])]
    m = SimpleNamespace(view=view, f=view.orders, do=lambda *orders, quiet: told.extend(orders))
    army_moves.arrange(m, god)
    assert [(o["do"], o.get("order"), o.get("steps")) for o in told] == his

    monkeypatch.setattr(army_moves.formations, "FORMATION", lambda m, c, land: [{"do": "arrange"}])
    behind = [("arrange", None, None, None), ("battle place", "stay behind troops", fighting_god.BEHIND, None), ("battle script", None, None, [])]
    said = lambda: [(o["do"], o.get("order"), o.get("x"), o.get("steps")) for o in told]        # noqa: E731
    told.clear()
    army_moves.arrange(m, god, men=True)                                # others bring the men
    assert said() == behind
    told.clear()
    view.orders.army = lambda c: [SimpleNamespace(kind=40, rider=0)] * 2         # or somebody gave him some
    army_moves.arrange(m, god)
    assert said() == behind


def test_the_war_plan_stakes_his_life_against_a_nation_too(realm, monkeypatch):
    view, god, captain = realm
    view.holders = {9: 60}
    monkeypatch.setattr(god_life, "life", lambda m, god: 1000)
    monkeypatch.setattr(unit_strength, "army", lambda view, team: 50)
    plan = SimpleNamespace(m=SimpleNamespace(view=view), ours=[SimpleNamespace(team=[god]), SimpleNamespace(team=[captain])], mourned={}, gods=0, mine=set(), month=lambda land, gold, aid=0: (0, 0, 0.03))
    staked = lambda who, held: campaign.Campaign.mourning(plan, 9, who, held)       # noqa: E731
    assert staked((1,), 0.4) == 0                                                   # he is not with them
    assert staked((0,), 0.03) == pytest.approx(970)                                 # alone he falls whenever he loses
    assert 0 < staked((0, 1), 0.95) < staked((0, 1), 0.4) < staked((0,), 0.03)


@pytest.mark.parametrize("theirs, behind", [(9, True), (8, False)])
def test_he_stays_behind_soldiers_who_come_from_another_land(realm, monkeypatch, theirs, behind):
    """He goes to land 9. So does an army from land 2, or it goes elsewhere."""
    view, god, captain = realm
    captain.unit.province, told = 2, []
    squads = [SimpleNamespace(land=c.unit.province, team=[c], mages=[]) for c in (god, captain)]
    monkeypatch.setattr(campaign, "squads", lambda m, teams: squads)
    monkeypatch.setattr(campaign, "mages", lambda m: [])
    monkeypatch.setattr(campaign, "Campaign", lambda m, lot: SimpleNamespace(worth=1.0, sieges=set(), shut_in=set(), best=lambda: [9, theirs], worth_of_sappers=lambda orders: {},
                                                                           brought=lambda n, orders: 0))
    monkeypatch.setattr(campaign, "Range", lambda m: None)
    monkeypatch.setattr(campaign.commander_skills, "armies", lambda view, least: [[captain]])
    monkeypatch.setattr(campaign.battle_mages, "free", lambda m: [])
    monkeypatch.setattr(campaign.fort_probes, "back", lambda m: None)
    monkeypatch.setattr(army_moves, "errand", lambda m: None)
    monkeypatch.setattr(army_moves, "staffed", lambda m, team, land: team)
    monkeypatch.setattr(army_moves, "arrange", lambda m, c, land=0, men=False: told.append((c.name, land, men)))
    campaign.war(SimpleNamespace(view=view, f=view.orders, memory={}, moved=set(), claimed=set(), casters=None, mark=lambda name: None, all=lambda *a, **k: None))
    assert told == [("Leo", 9, behind), ("Tom", theirs, True)]


def test_before_the_walls_of_a_fort_he_goes_on_with_the_siege(realm, monkeypatch):
    view, god, _ = realm
    asked = []
    monkeypatch.setattr(sieges, "SIEGE", lambda m, team: asked.append(team) or True)
    monkeypatch.setattr(choose_attacks.commander_skills, "armies", lambda view, least: [])
    monkeypatch.setattr(choose_attacks.army_moves, "errand", lambda m: None)
    monkeypatch.setattr(choose_attacks.army_moves, "WATCH", lambda m: None)
    monkeypatch.setattr(choose_attacks, "gathered", lambda m, teams, levies: 1 / 0 if teams else {}["nobody left to send"])
    with pytest.raises(KeyError):
        choose_attacks.war(SimpleNamespace(view=view, f=view.orders, memory={}, moved=set(), mark=lambda name: None, casters=None, short={}, temper=STEWARD))
    assert asked == [[god]]


@pytest.mark.parametrize("siege, walls, order", [(True, 0, "storm"), (True, 5, "defend"), (False, 0, None)])
def test_he_besieges_a_fort_with_the_men_who_stand_there_and_storms_it_once_it_is_breached(realm, monkeypatch, siege, walls, order):
    view, god, captain = realm
    asked = []
    monkeypatch.setattr(choose_attacks.army_moves, "arrange", lambda m, c, men: asked.append((c.name, men)))
    monkeypatch.setattr(choose_attacks.army_moves, "errand", lambda m: None)
    monkeypatch.setattr(choose_attacks.army_moves, "WATCH", lambda m: None)
    monkeypatch.setattr(choose_attacks.commander_skills, "armies", lambda view, least: [[captain]])
    monkeypatch.setattr(choose_attacks.unit_strength, "army", lambda view, team: 2000)
    monkeypatch.setattr(choose_attacks, "gathered", lambda m, teams, levies: 1 / 0 if teams else {}["nobody left to send"])
    monkeypatch.setattr(choose_attacks.recruiting, "next_month", lambda m: {})
    monkeypatch.setattr(sieges, "hopeless", lambda m, land: False)
    monkeypatch.setattr(sieges, "men", lambda m, team: {})
    monkeypatch.setattr(sieges.fort_sieges, "chance_to_storm", lambda *_: 0.9)
    monkeypatch.setattr(sieges.fort_probes, "looked", lambda m, land: True)
    view.orders.turn = 30
    view.orders.facts = lambda land: {"fort": 1, "fort_holder": 9}
    view.orders.besieges = lambda land: siege
    view.orders.why_not = lambda c, order: "the walls still stand" if walls else ""
    m = SimpleNamespace(view=view, f=view.orders, memory={}, moved=set(), mark=lambda name: None, casters=None, short={}, temper=STEWARD)
    m.all = lambda team, order: (asked.append(order), m.moved.update(c.number for c in team))
    with pytest.raises(KeyError if siege else ZeroDivisionError):               # free for the plan only if there is no siege
        choose_attacks.war(m)
    assert asked == [("Tom", True), ("Leo", True), *([order] if siege else [("Leo", False)])]        # without a siege he is asked once more, alone


def test_a_forecast_hears_what_he_wears_casts_and_is_blessed_with(monkeypatch):
    view = SimpleNamespace(orders=SimpleNamespace(nation=5, worn=lambda c: {0: 230}, levels=lambda c: {"earth": 4}), gods={5: "Leo"},
                           blessings=(pretender.blessings()["Fortitude"].number,))
    monkeypatch.setattr(fighting_god, "spells", lambda view, god: [s.number for s in game_tables.spells() if s.name == "Personal Ironskin"])
    titan, captain = (SimpleNamespace(name=name, unit=SimpleNamespace(kind=kind, health=70)) for name, kind in (("Leo", 600), ("Tom", CAPTAIN)))
    him = game_tables.kind(fighting_god.stands(view, titan))
    assert (him.health, him.protection, him.fortified) == (70, 16, True) and "Blacksteel Plate" in him.armour and him.levels["earth"] == 4
    assert fighting_god.stands(view, captain) == CAPTAIN
    behind = game_tables.kind(fighting_god.stands(view, titan, men=True))
    assert behind.protection == 3 and "Blacksteel Plate" in behind.armour      # nobody tells him to cast it there
