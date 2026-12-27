"""Which party takes the most land, by battles fought out beforehand. No game is started here."""
import pytest

from claudeminions.bot import best_party
from claudeminions.bot.best_party import Means
from claudeminions.bot.questions import good_parties
from claudeminions.dominions import game_tables

try:
    game_tables.kind(18)
except Exception:                                                                                   # noqa: BLE001
    pytest.skip("needs Dominions 6", allow_module_level=True)

MILITIA, ARCHER, HEAVY, GLADIATOR, MAMMOTH = 18, 17, 39, 12, 419
FOES = [((35,), ((18, 30), (17, 15))), ((35,), ((139, 25),))]
PRICES = {k: game_tables.gold(k) for k in (MILITIA, ARCHER, HEAVY)}
HAVE = Means(300, 400, 1)


def test_the_party_keeps_within_a_month_s_means_and_what_captains_can_lead():
    got = good_parties.best(PRICES, 300, HAVE, 20, FOES)
    lot = {k: n // 2 for k, n in got.men.items()}
    assert all(n % 2 == 0 for n in got.men.values())
    assert max(best_party.used(lot, PRICES, 300, HAVE).values()) <= 1
    assert sum(got.men.values()) <= good_parties.CAPTAINS * 20 and got.leaders <= good_parties.CAPTAINS


def test_nobody_can_be_had_for_nothing():
    assert good_parties.best(PRICES, 3, HAVE, 50, FOES) is None
    assert good_parties.best({}, 300, HAVE, 50, FOES) is None


def test_the_same_question_has_the_same_answer():
    assert good_parties.best(PRICES, 200, HAVE, 50, FOES) == good_parties.best(PRICES, 200, HAVE, 50, FOES)


def test_what_somebody_else_would_buy_is_tried_too(monkeypatch):
    tried = []
    fight = good_parties.Trials.fight
    monkeypatch.setattr(good_parties.Trials, "fight", lambda self, men, times=1: tried.append(men) or fight(self, men, times))
    good_parties.best(PRICES, 300, HAVE, 50, FOES, also=[{MILITIA: 3, HEAVY: 7}])
    assert {MILITIA: 6, HEAVY: 14} in tried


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


def test_what_somebody_else_would_buy_is_kept_unless_another_is_clearly_better(monkeypatch):
    own = good_parties.best(PRICES, 300, HAVE, 50, FOES)
    other = {HEAVY: 9}
    monkeypatch.setattr(good_parties, "CLEARLY", 10 ** 6)
    assert good_parties.best(PRICES, 300, HAVE, 50, FOES, also=[other]).men == {HEAVY: 18} != own.men
