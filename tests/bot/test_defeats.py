"""What the war plan makes of a defeat in a rival's land."""
from collections import Counter
from random import Random
from types import SimpleNamespace

import pytest

from claudeminions.battles import fort_sieges
from claudeminions.bot.decisions import learn_from_battles
from claudeminions.bot.decisions.campaign import Campaign, Enemy
from claudeminions.bot.decisions.temperament import STEWARD
from claudeminions.bot.questions.fight_outcome import Foe
from claudeminions.dominions.monthly_news import Sighting

US, RIVAL = 5, 9


def attack(land: int, winner: int):
    """We attack this land of theirs."""
    return SimpleNamespace(province=land, sides=(US, RIVAL), attacker=US, defender=RIVAL, winner=winner, certain=False, rounds=[], units=[], ran=Counter(), leaders=[])


def month(memory: dict, turn: int, gold: float, winner: int) -> None:
    memory["brought"] = {"3": {"turn": turn, "gold": gold}}
    learn_from_battles.learn(memory, STEWARD, US, [attack(3, winner)])


def test_who_beat_us_is_as_strong_as_what_we_sent():
    memory = {}
    month(memory, 20, 900, RIVAL)
    assert memory["beat us"] == {"3": {"turn": 20, "gold": 900, "alone": False}}
    month(memory, 21, 100, RIVAL)
    assert memory["beat us"]["3"] == {"turn": 21, "gold": 900, "alone": False}                  # a handful more changes nothing
    month(memory, 24, 100, RIVAL)
    assert memory["beat us"]["3"]["gold"] == 225                                # after a while they are probably others


def test_a_victory_ends_it():
    memory = {}
    month(memory, 20, 900, RIVAL)
    month(memory, 21, 2000, US)
    assert memory["beat us"] == {}


@pytest.mark.parametrize("since, often", [(1, 1.0), (2, 0.5), (3, 0.25)])
def test_the_plan_meets_them_again_and_less_often_with_every_month(since, often):
    plan = Campaign.__new__(Campaign)
    plan.dice, plan.beat_us = Random(1), {3: {"turn": 20, "gold": 900}}
    plan.m = SimpleNamespace(f=SimpleNamespace(turn=20 + since), view=SimpleNamespace(mine={1}, holders={3: RIVAL, 4: RIVAL, 5: 7}, near=lambda n: [1, 4, 5]))
    plan.foes = []
    met = [plan.met() for _ in range(2000)]
    assert sum(map(len, met)) / len(met) == pytest.approx(often, abs=0.04)
    assert next(filter(None, met))[0].gold == 900 and next(filter(None, met))[0].reach == (1, 4)


def test_scouts_who_see_fewer_do_not_make_them_weaker():
    plan = Campaign.__new__(Campaign)
    plan.dice, plan.beat_us, plan.foes = Random(1), {3: {"turn": 20, "gold": 900}}, [Enemy(3, 70, (1,)), Enemy(4, 50, (1,))]
    plan.m = SimpleNamespace(f=SimpleNamespace(turn=21), view=SimpleNamespace(mine={1}, holders={3: RIVAL, 4: RIVAL}, near=lambda n: [1, 4]))
    assert {e.land: e.gold for e in plan.met()} == {3: 900, 4: 50}


def storm(memory: dict, turn: int, gold: float, winner: int) -> None:
    b = attack(3, winner)
    b.units = [SimpleNamespace(owner=US, kind=67, number=n) for n in range(9)]
    memory |= {"brought": {"3": {"turn": turn, "gold": gold}}, "storming": {"3": turn}}
    learn_from_battles.learn(memory, STEWARD, US, [b])


def test_a_fort_that_we_stormed_in_vain_is_stronger_than_we_thought():
    memory = {}
    storm(memory, 30, 4000, RIVAL)
    storm(memory, 31, 500, RIVAL)
    assert memory["stormed in vain"] == {"3": [4000, 500]} and not memory.get("beat us")
    storm(memory, 32, 9000, US)
    assert memory["stormed in vain"] == {}


def test_after_a_lost_storm_the_next_goes_as_in_long_games():
    """232 storms after a lost one (findings.md, "Storming a fort"); where the first was won in 70% of all cases."""
    first = 2.1 * 2000
    for more, won in ((0.35, 0.07), (1, 0.36), (1.55, 0.48), (2.8, 0.58)):
        assert fort_sieges.odds(more * first, 2000, [first]) == pytest.approx(won, abs=0.11)


def test_the_same_army_is_worth_less_with_every_storm_that_it_loses():
    chances = [fort_sieges.odds(4000, 2000, [4000] * lost) for lost in range(8)]
    assert chances == sorted(chances, reverse=True) and chances[0] > 0.8 and chances[4] < 0.2 and chances[7] < chances[4]


@pytest.mark.parametrize("text, more", [
    ("The province contains about 10 enemy units. The army appears to be commanded by Thoas the Panic Apostate who radiates power.", 350),
    ("The enemy force appears to consist of only Zuher the Bronze Colossus. But Zuher appears to be very powerful none the less.", 1400),
    ("The army appears to be commanded by Teutamos the Pandemoniac.", 0)])
def test_scouts_tell_of_a_god(text, more):
    def might(said):
        now = SimpleNamespace(scouted=Sighting(3, 30, 10, (67,), said), throne=0, strength=0, faith=None)
        view = SimpleNamespace(reports={3: now}, counted={}, averages={}, holders={3: RIVAL}, unsure={}, leaders={}, orders=SimpleNamespace(nation=US))
        return Foe.of(view, 3, 50, 0, 1).might
    assert might(text) - might("") == pytest.approx(3 * more)


def test_whoever_beat_an_army_alone_is_far_stronger_than_it():
    memory = {"brought": {"3": {"turn": 20, "gold": 900}}}
    b = attack(3, RIVAL)
    b.units = [SimpleNamespace(owner=US, kind=67, number=n) for n in range(9)] + [SimpleNamespace(owner=RIVAL, kind=99, number=9)]
    learn_from_battles.learn(memory, STEWARD, US, [b])
    assert memory["beat us"]["3"] == {"turn": 20, "gold": 900 * learn_from_battles.ALONE, "alone": True}


def test_a_lost_fight_wears_down_an_army_but_no_giant():
    plan = Campaign.__new__(Campaign)
    plan.giants = {3: 1500}
    assert plan.killed(3, 6000, 600, 0.0) == 0 and plan.killed(3, 6000, 600, 0.5) == 750        # however strong he seems, no more dies than he is
    assert plan.killed(4, 6000, 6000, 0.0) > 500


@pytest.mark.parametrize("said, fort, besieging", [
    ("The army consists of mainly Hiereias. There is a Fortress located here. The Fortress must be sieged and conquered.", 2, False),
    ("But Zuher appears to be very powerful none the less. The army is besieging a Giant Castle.", 17, True),
    ("The province contains about 10 enemy units.", None, False)])
def test_scouts_name_the_fort_and_say_who_stands_before_it(said, fort, besieging):
    now = Sighting(3, 30, 10, (67,), said)
    assert (now.fort, now.besieging) == (fort, besieging)
