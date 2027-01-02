"""Everybody is there for one land or fort, however far away it is."""
import math
import random
from types import SimpleNamespace

import pytest

from claudeminions.bot.decisions import campaign
from claudeminions.bot.decisions.campaign import Campaign


@pytest.fixture
def plan():
    """Lands 1 to 9 in a row, forts of theirs in 1 and 9, ours between them, and four squads in land 5. A fort falls to two squads, more add little."""
    made = Campaign.__new__(Campaign)
    made.ours = [SimpleNamespace(land=5, gold=100 + i, team=(), mages=()) for i in range(4)]
    made.mine, made.shut_in, made.storms = set(range(2, 9)), set(), {1: (0, False), 9: (0, False)}
    made.guards = made.value = {n: 1000.0 for n in range(1, 10)}
    made.marches, made.aims, made.gods, made.paces = {}, {}, None, [None] * 4
    made.totals, made.studied, made.meant, made.tribes = {}, {}, {}, set(range(1, 10))
    made.go = SimpleNamespace(routes=lambda goal, who: {x: (abs(x - goal), 0) for x in {*made.mine, goal}}, reach=lambda x, who, won: [x - 1, x + 1])
    made.m = SimpleNamespace(dials=SimpleNamespace(patience=0.85))
    made.fall = lambda n, some: (0.0, (1000.0 + len(some)) * 0.85 ** max(away for away, _ in some) if len(some) > 1 else 0.0)
    made.hope = lambda n, gold, who: (500.0, 0.9) if gold > 150 else (0.0, 0.0)
    return made


def test_forts_far_away_are_shared_out(plan):
    plan.share_out([5, 5, 5, 5])
    assert sorted(plan.aims.values()) == [1, 1, 9, 9]


def test_whoever_stands_before_a_fort_counts_for_it_and_the_others_for_the_one_they_are_meant_for(plan):
    plan.mean({0: 1, 1: 1, 2: 1, 3: 9})
    assert plan.besiegers([1, 4, 9, 5]) == {1: ((1, 0), (4, 1)), 9: ((1, 2), (5, 3))}


def test_each_step_towards_a_land_far_away_is_worth_something(plan):
    plan.storms = {}
    plan.share_out([5, 5, 5, 5])
    who = [i for i, n in plan.aims.items() if n == 1]
    assert len(who) == 2
    worth = []
    for x in (5, 4, 3):
        to = [5, 5, 5, 5]
        to[who[0]] = x                                  # one alone goes ahead, the other stays
        there = {n: sum(s.gold for s, y in zip(plan.ours, to) if y == n) for n in to}
        scenes = {n: campaign.Scene(0.0, gold, gold, gold, True) for n, gold in there.items()}
        worth.append(sum(plan.later(n, to, scenes) for n in plan.meant))
    assert worth[0] < worth[1] < worth[2]


def test_nobody_is_meant_for_a_land_that_is_attacked_now(plan):
    plan.storms = {}
    plan.share_out([1, 5, 5, 5])
    assert set(plan.aims.values()) == {9}


def test_our_god_is_at_risk_later_as_he_is_now(plan):
    plan.hope, plan.gods = lambda n, gold, who: (500.0, 0.9), 0
    plan.mourned = {(1, (0,), 0.9): 200.0}
    plan.storms = {}
    assert plan.promise(1, [(1, 0)]) == pytest.approx(300 / 2)
    assert plan.promise(1, [(1, 1)]) == pytest.approx(500 / 2)


def test_the_same_attack_looks_no_better_later_than_now(plan, monkeypatch):
    """Squad 0 has poor soldiers, squad 3 is the strongest: what 0 would win in a month follows from its own."""
    del plan.hope
    plan.ours = [SimpleNamespace(land=5, gold=100.0, team=("poor",), mages=()), SimpleNamespace(land=5, gold=400.0, team=("good",), mages=())]
    plan.m = SimpleNamespace(view=SimpleNamespace(holders={}), caution=1.0, dials=SimpleNamespace(patience=0.85, blood=0.5))
    plan.storms, plan.known, plan.hoped, plan.forecasts, plan.armies, plan.garrisons, plan.price = {}, {}, {}, {}, {}, {}, 1.0
    curve = SimpleNamespace(chance=lambda odds, home, men: min(1.0, odds / 2), losses=lambda odds, home, men: 0.1)
    monkeypatch.setattr(campaign.Army, "of", lambda view, team: team)
    monkeypatch.setattr(campaign.win_chances.Foe, "of", lambda m, land: land)
    monkeypatch.setattr(campaign.win_chances, "against", lambda m, us, foe: SimpleNamespace(odds={"poor": 0.4, "good": 1.8}[us[0]], curve=curve))
    monkeypatch.setattr(campaign.win_chances, "care", lambda m, t: 1.0)
    monkeypatch.setattr(campaign.unit_strength, "men", lambda view, team: 20)
    monkeypatch.setattr(campaign.god_life, "mourning", lambda *a: 0.0)
    for i in (0, 1):
        now, _, chance = plan.against_tribes(1, (i,))
        assert plan.hope(1, plan.ours[i].gold, (i,)) == pytest.approx((now, chance))


@pytest.mark.parametrize("study, called", [(10.0, {4: 1}), (1000.0, {})])
def test_a_siege_calls_mages_from_far_away_if_they_add_more_than_their_study_is_worth(plan, study, called):
    """The mage in land 5 needs four months to the siege of fort 1, which without him takes the fort half as often."""
    plan.ours = [SimpleNamespace(land=1, gold=100, team=(), mages=()) for _ in range(4)] + [SimpleNamespace(land=5, gold=0, team=(), mages=(1.0,))]
    plan.paces = [None] * 5
    plan.away = [0, 0, 0, 0, study]
    plan.besiegers = lambda to: {1: ((1, 0), (1, 1), (1, 2), (1, 3))}
    plan.fall = lambda n, some: (0.0, 2000.0 if any(i == 4 for _, i in some) else 1000.0)
    assert plan.called([1, 1, 1, 1, 5]) == called


def test_orders_are_worth_the_same_from_whichever_others_they_are_weighed(plan, monkeypatch):
    """A rival may come to lands 3 and 4, squad 3 are mages, and recruits wait in land 2."""
    plan.ours[3] = SimpleNamespace(land=5, gold=0, team=("mage",), mages=(40.0,))
    plan.away, plan.scenes, plan.helped, plan.sieges, plan.tribes, plan.price = [0, 0, 0, 7.0], {}, {}, set(), set(), 1.0
    plan.raised, plan.threat = {2: 60.0}, {3: (90.0, 150.0), 4: (40.0, 300.0)}
    plan.m = SimpleNamespace(dials=SimpleNamespace(patience=0.85, months=10), view=SimpleNamespace(mine=plan.mine, near=lambda n: [n - 1, n + 1], holders={}))
    plan.month = lambda land, gold, aid=0: (gold * land + aid, gold * 0.9, 0.8)
    monkeypatch.setattr(campaign.battle_mages, "studies", lambda m, land: land == 5)
    dice = random.Random(3)
    some = [[dice.randint(1, 9) for _ in plan.ours] for _ in range(60)]
    plan.mean({0: 1, 1: 1, 2: 6, 3: 9})
    fresh = []
    for to in some:
        plan.held = plan.nobody()
        fresh.append(plan.total(to))
    assert len(set(fresh)) > 30 and -math.inf in fresh                              # mages alone attack nobody
    plan.totals.clear()
    for to, worth in zip(some, fresh):
        assert plan.total(to) == pytest.approx(worth)
        plan.hold(to)
