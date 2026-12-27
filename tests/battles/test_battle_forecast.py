import math

import numpy as np
import pytest

from claudeminions.battles import battle_forecast, quick_battle
from claudeminions.battles.battle_forecast import FORECASTS, RAW, Curve, Forecast, Ground, taught
from claudeminions.battles.quick_battle import chief, troops, wild
from claudeminions.battles.unit_lessons import GARRISON, OURS, THEIRS, Lesson, Lessons, Trait, traits
from claudeminions.bot_lab import learn_unit_lessons

US, WILD, HEAVY = 40, 22, 38
ARMY, FOE = [troops(US, 30), chief(34)], [wild(WILD, 30), chief(34)]


@pytest.mark.parametrize("name", FORECASTS)
def test_every_forecaster_answers_the_same_question(name):
    ask = FORECASTS[name]
    fight, few = ask(ARMY, FOE), ask([troops(US, 6), chief(34)], FOE)
    assert 0 < few.win < fight.win < 1 and 0 < fight.lost < few.lost < 1
    assert ask(ARMY, FOE, Ground(nation=True)).win < fight.win


def test_lessons_count_by_share_of_the_gold_and_only_where_there_are_some():
    lessons = Lessons({Trait(OURS, US): Lesson(0.5, 100)})
    assert lessons(ARMY, FOE) == pytest.approx(0.5)
    assert 0 < lessons([troops(US, 10), troops(HEAVY, 10), chief(34)], FOE) < 0.5
    assert lessons([troops(HEAVY, 10)], FOE) == 0
    assert Forecast(lessons).odds(ARMY, FOE) == pytest.approx(RAW.odds(ARMY, FOE) * math.exp(0.5))


def test_a_court_of_leaders_is_noticed():
    crowd = Trait(GARRISON, "6 leaders or more")
    assert crowd in traits(ARMY, [wild(WILD, 30), chief(34, 6)]) and crowd not in traits(ARMY, FOE)
    assert Trait(THEIRS, 34) not in traits(ARMY, FOE)


def test_the_table_survives_a_trip_to_disk(tmp_path):
    a = Lessons({Trait(OURS, US): Lesson(0.5, 100), Trait(GARRISON, "spellcasters"): Lesson(-0.25, 7)}, {"blend": quick_battle.BLEND._asdict(), "curve": {"steep": 2.0}})
    a.write(tmp_path / "x.json")
    b = Lessons.read(tmp_path / "x.json")
    assert a == b and taught(b).curve == Curve(steep=2.0)


def lot(n: int) -> list[learn_unit_lessons.Case]:
    """Two types of ours that look alike to the rules, but the second one wins far more often. One start for each fight."""
    dice, out = np.random.default_rng(3), []
    for i in range(n):
        kind = (US, HEAVY)[i % 2]
        army = (troops(kind, 20), chief(34))
        out.append(learn_unit_lessons.Case(army, tuple(FOE), tuple(FOE), 20, bool(dice.random() < (0.4, 0.8)[i % 2]), f"start {i}", 5))
    return out


def test_types_are_learned_and_few_fights_teach_little():
    def gap(n: int) -> float:
        x = np.column_stack([np.random.default_rng(n).normal(size=(n, 2))])
        table = learn_unit_lessons.learn(lot(n), learn_unit_lessons.Sums(x, x)).table
        return table[Trait(OURS, HEAVY)].worth - table[Trait(OURS, US)].worth

    assert abs(gap(8)) < gap(400)


def test_blend_and_curve_say_what_the_weights_say():
    w = np.array([0.4, 1.5, 0.3, 0.6])
    blend, curve = learn_unit_lessons.shape(w)
    odds = quick_battle.blended(1.7, 0.5, by=blend)
    chance = 1 / (1 + math.exp(-(w @ [1, math.log(1.7), 0.5, math.log(12 / battle_forecast.MEN)])))
    assert curve.chance(odds, men=12) == pytest.approx(chance, abs=0.005)
    assert curve.chance(1) == pytest.approx(learn_unit_lessons.AT_ONE, abs=0.005)


def test_a_won_fight_costs_less_the_better_the_odds_and_never_too_much():
    c = Curve(dead=0.2, ease=0.5)
    assert [round(c.toll(o), 3) for o in (0.1, 1, 4)] == [battle_forecast.MOST, 0.2, 0.1]
