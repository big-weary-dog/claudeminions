"""How a party fares against independent garrisons, by battles fought out beforehand. No game is started here."""
import pytest

from claudeminions.bot.questions import good_parties
from claudeminions.dominions import game_tables

try:
    game_tables.kind(18)
except Exception:                                                                                   # noqa: BLE001
    pytest.skip("needs Dominions 6", allow_module_level=True)

MILITIA, ARCHER, HEAVY, GLADIATOR = 18, 17, 39, 12


def test_lands_in_a_row_need_wins_without_losses():
    assert good_parties.row(1.0, 0.0) == (good_parties.ROW, good_parties.ROW)
    assert good_parties.row(0.0, 0.3) == (0.0, 1.0)
    assert good_parties.row(0.8, 0.1)[0] > good_parties.row(0.8, 0.4)[0]


def test_whoever_goes_home_after_one_battle_takes_one_land():
    got = good_parties.rated({GLADIATOR: 40}, {GLADIATOR: 10}, 50, 1.0, 0.2)
    assert got.lost == 1 and got.lands == 1


def test_every_leader_has_a_share_of_everybody_and_one_line():
    drawn, led, joined = good_parties.squads({HEAVY: 21, MILITIA: 10, ARCHER: 9}, 2)
    assert [(s.kind, s.count) for s in drawn] == [(HEAVY, 11), (MILITIA, 5), (ARCHER, 5), (HEAVY, 10), (MILITIA, 5), (ARCHER, 4)]
    assert led == [0, 0, 0, 1, 1, 1]
    assert joined[0] == joined[1] and joined[3] == joined[4] and len(set(joined)) == 4


def test_two_squads_or_as_many_men_as_he_can_lead_need_one_captain():
    assert good_parties.leaders({HEAVY: 20, ARCHER: 20}, 50) == 1
    assert good_parties.leaders({HEAVY: 20, ARCHER: 20, MILITIA: 5}, 50) == 2
    assert good_parties.leaders({HEAVY: 20, ARCHER: 20, MILITIA: 5}, 50, mixed=True) == 1        # the militia stand in the line with the others
    assert good_parties.leaders({HEAVY: 60}, 50) == 2
