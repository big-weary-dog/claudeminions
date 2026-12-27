"""The odds against a land that nobody has looked at."""
import pytest

from claudeminions.battles.battle_forecast import TAUGHT
from claudeminions.bot.questions import unscouted_lands

ODDS = [0.2, 0.6, 1.0, 1.5, 3.0, 8.0]
CURVE = TAUGHT.curve


def test_the_odds_stated_are_won_as_often_as_all_of_them_on_average():
    odds, spread = unscouted_lands.averaged(CURVE, ODDS, 60, 40)
    for men, nation in ((40, False), (12, True)):
        assert spread.chance(odds, nation, men) == pytest.approx(sum(CURVE.chance(x, nation, men) for x in ODDS) / len(ODDS))
        assert spread.losses(odds, nation, men) == pytest.approx(sum(CURVE.losses(x, nation, men) for x in ODDS) / len(ODDS))
    assert spread.chance(odds / 1.5, men=40) == pytest.approx(sum(CURVE.chance(x / 1.5, men=40) for x in ODDS) / len(ODDS))


def test_strong_garrisons_pull_down_an_army_that_beats_the_usual_one():
    odds, spread = unscouted_lands.averaged(CURVE, [0.3, 3.0, 3.0, 3.0], 60, 30)
    assert spread.chance(odds) < CURVE.chance(3.0)


def test_certain_fights_and_none_at_all_stay_numbers():
    for lot in ([0.0, 0.0], [1e9, 1e9]):
        odds, spread = unscouted_lands.averaged(CURVE, lot, 60, 30)
        assert 0 <= spread.chance(odds) <= 1 and 0 <= spread.toll(odds) <= 1


def test_nobody_there_is_weaker_than_who_beat_us():
    usual, hard = unscouted_lands.foes(3, False, 1.12), unscouted_lands.foes(3, False, 1.12, beaten=600)
    assert len(usual) == len(unscouted_lands.garrisons())
    assert all(h.might >= max(u.might, 1800) for u, h in zip(usual, hard))
    assert all(sum(f.share.values()) == pytest.approx(1) for f in usual)
