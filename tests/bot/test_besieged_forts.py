"""What the war plan does with whoever is inside a fort of ours that a rival besieges."""
import random
from types import SimpleNamespace

import pytest

from claudeminions.bot.decisions.campaign import Campaign


@pytest.fixture
def plan():
    """Our fort in land 7 is besieged. Soldiers for 500 gold and a mage are inside, soldiers for 300 stand next door in land 8."""
    squad = lambda land, gold, mages=(): SimpleNamespace(team=["somebody"], land=land, gold=gold, mages=mages)       # noqa: E731
    out = Campaign.__new__(Campaign)
    out.ours, out.shut_in, out.sieges, out.fights = [squad(7, 500), squad(7, 0, (100,)), squad(8, 300)], {7}, set(), 900
    out.month = lambda land, gold, aid=0: (gold - out.fights, gold, 0.5)
    out.mourning = lambda land, who, held: 0
    return out


def test_they_fight_only_if_that_is_worth_more_than_the_walls(plan):
    assert not plan.breaks_out(7, [7, 7, 8])
    plan.fights = 400
    assert plan.breaks_out(7, [7, 7, 8])


def test_they_come_out_when_others_relieve_the_fort(plan):
    assert plan.breaks_out(7, [7, 7, 7])


def test_mages_alone_stay_inside(plan):
    plan.fights = -1000
    assert not plan.breaks_out(7, [8, 7, 8])


def test_a_siege_of_ours_costs_the_fort_only_if_nobody_can_come_in_time(plan):
    plan.value, plan.walls, plan.tears, plan.m = {7: 200}, {7: 1500}, 1.0, SimpleNamespace(dials=SimpleNamespace(patience=1.0))
    plan.breach = lambda n, pull: pull / 1000
    plan.all_of_us = 5000
    assert plan.fort_lost(7, 0) == 0
    assert plan.fort_lost(7, 1000) == 1700                      # it falls this month
    assert plan.fort_lost(7, 400) < 50                          # three months, and we are far stronger
    plan.all_of_us = 100
    assert plan.fort_lost(7, 400) > 1600


def test_where_nobody_is_known_to_besiege_marching_out_gains_nothing(plan):
    del plan.month
    plan.known, plan.mine, plan.guards, plan.giants, plan.price, plan.bounty = {}, set(), {7: 0}, {}, 1.0, 1.0
    plan.prize = lambda land, gold: 2000
    plan.replies = [({}, {}, {7: 1.0}), ({}, {7: 5000.0}, {7: 1.0})]            # in one of two months nobody is there, in the other somebody far stronger
    assert plan.month(7, 100)[0] < 0
    plan.known, plan.replies = {}, [({}, {7: 50.0}, {7: 1.0})]
    assert plan.month(7, 100)[0] > 1000


def test_a_besieger_stays(plan):
    """In 1,610 of 1,617 months in which nobody fought there he did (findings.md, "Whoever beat us")."""
    foe = SimpleNamespace(land=7, gold=1000.0, reach=(8, 9))
    plan.m = SimpleNamespace(view=SimpleNamespace(mine={8}, reports={7: SimpleNamespace(fort=1, population=5000, scouted=None), 8: SimpleNamespace(fort=0, population=5000, scouted=None)}))
    plan.dice, plan.guards, plan.stood = random.Random(1), {7: 0.0, 8: 0.0}, {}
    plan.met, plan.hide = lambda: [foe], lambda: []
    assert all(set(plan.reply()[1]) == {7} for _ in range(50))
    plan.shut_in = set()
    assert {7} != {n for _ in range(50) for stands in plan.reply()[:2] for n in stands}
    plan.m.view.reports[7].scouted = SimpleNamespace(besieging=True)             # the fort is somebody else's
    foe.reach = 8, 9                                                            # 8 is ours, 9 his own
    went = [plan.reply() for _ in range(200)]
    assert not any(comes for comes, *_ in went) and 20 < sum(9 in stands for _, stands, _ in went) < 60
