"""What a company of mercenaries is worth, what we offer for it, and what the game's file says about it. No game is started here."""
import random
from types import SimpleNamespace

import pytest

from claudeminions.bot.decisions import mercenaries
from claudeminions.bot.decisions.mercenaries import Leftover, Nobody, Worth
from claudeminions.bot.decisions.temperament import STEWARD, tuned
from claudeminions.bot.questions import mercenary_value
from claudeminions.bot_lab import measured_game
from claudeminions.dominions import game_tables, player_knowledge

try:
    game_tables.kind(18)
except Exception:                                                                                   # noqa: BLE001
    pytest.skip("needs Dominions 6", allow_module_level=True)

US, HOME, MILITIA, ARCHER, HEAVY, MAMMOTH = 50, 1, 18, 17, 39, 419
LINKS = {1: [2, 3], 2: [1, 4, 5, 6], 3: [1], 4: [2], 5: [2], 6: [2]}


def company(number, price=100, employer=-1, months=0, men=40, troop=HEAVY, chief=0):
    return player_knowledge.Company(number, f"Company {number}", employer, months, troop, men, None, men, price, chief)


def realm(monkeypatch, *companies, gold=600, saving=0, missed=0, win=0.9, mine=(1, 2)):
    """Two lands of ours, five others, and companies who are all as good as *win* says."""
    monkeypatch.setattr(mercenary_value, "hope", lambda troop, men: mercenary_value.Hope(win, 2 * win))
    monkeypatch.setattr(mercenaries.commander_skills, "leader", lambda view, land: (34, 60))
    monkeypatch.setattr(Worth, "missed", lambda self, gold: missed)
    report = SimpleNamespace(fort_holder=US)
    orders = SimpleNamespace(nation=US, gold=gold, turn=3, bids={}, provinces={HOME: SimpleNamespace(commanders=[])})
    view = SimpleNamespace(orders=orders, home=HOME, mine=set(mine), near=LINKS.get, borders={}, holders={}, companies=list(companies),
                           reports={n: report for n in mine})
    m = SimpleNamespace(view=view, f=orders, saving=saving, memory={}, dice=random.Random(1), dials=SimpleNamespace(blood=2.0, tailor=1), apart={7}, given=[],
                        do=lambda x: m.given.append(x))
    return m


def bids(m):
    Worth(m).first()
    return {x["company"]: x["gold"] for x in m.given}


def test_the_file_says_what_a_company_asks_of_us():
    rest = [200, 52, 80, *[-1] * 13, 0, 0, HEAVY, 40]
    assert player_knowledge._asked(rest, -1, US) == 200
    assert player_knowledge._asked(rest, -1, 52) == 160                        # a price of its own for this nation
    assert player_knowledge._asked(rest, -1, 63) == 250 and game_tables.nation(63).surcharge == 25
    assert player_knowledge._asked(rest, US, US) == 100 and player_knowledge._asked(rest, 52, US) == 200


def test_we_offer_a_little_more_than_they_ask(monkeypatch):
    (number, gold), = bids(realm(monkeypatch, company(4, 200))).items()
    assert number == 4 and 200 * 1.05 - 1 <= gold <= 280


def test_never_less_than_they_ask_even_with_little_gold(monkeypatch):
    assert bids(realm(monkeypatch, company(4, 200), gold=262)) == {4: 200}                          # 60 are for a captain
    assert bids(realm(monkeypatch, company(4, 200), gold=259)) == {}


def test_gold_saved_for_a_building_is_not_offered(monkeypatch):
    assert bids(realm(monkeypatch, company(4, 200), gold=600, saving=400)) == {}


def test_only_who_is_likely_to_win_and_worth_the_price(monkeypatch):
    assert bids(realm(monkeypatch, company(4), win=0.4)) == {}
    assert bids(realm(monkeypatch, company(4, 1000), gold=3000)) == {}
    assert bids(realm(monkeypatch, company(4, 600), gold=3000, missed=400)) == {}


def test_one_company_a_month_the_one_that_brings_most(monkeypatch):
    assert list(bids(realm(monkeypatch, company(3, 300), company(4, 150), company(5, 200), gold=2000))) == [4]


def test_whoever_works_for_somebody_else_can_be_had_in_the_last_month(monkeypatch):
    assert bids(realm(monkeypatch, company(4, employer=52, months=2))) == {}
    assert list(bids(realm(monkeypatch, company(4, employer=52, months=1)))) == [4]


def test_our_own_company_is_kept_when_its_contract_ends(monkeypatch):
    ours = company(4, 100, employer=US, months=1, chief=45)
    assert list(bids(realm(monkeypatch, ours, company(5, 150), gold=2000))) == [4, 5]
    assert bids(realm(monkeypatch, company(4, 100, employer=US, months=2, chief=45))) == {}


def test_a_hired_leader_gets_none_of_our_soldiers(monkeypatch):
    m = realm(monkeypatch, company(4, employer=US, months=2, chief=45), company(5, employer=52, months=2))
    Worth(m).keep()
    assert m.apart == {7, 45}
    Leftover(m).keep()
    assert m.apart == {7, 45}


def test_they_appear_where_most_is_free(monkeypatch):
    m = realm(monkeypatch, company(4))
    Worth(m).first()
    assert m.given[0]["at"] == 2
    m.view.holders = {4: 60, 5: 60, 6: 60}
    assert mercenary_value.arrival(m.view) == 1


def test_nothing_to_take_and_nobody_is_hired(monkeypatch):
    m = realm(monkeypatch, company(4))
    m.view.holders = {n: 60 for n in (3, 4, 5, 6)}
    assert mercenary_value.arrival(m.view) is None and bids(m) == {}


def test_the_test_games_hire_nobody(monkeypatch):
    temper = tuned(STEWARD, measured_game.STANDARD)
    assert mercenaries.MERCS.versions[temper.parts["mercenaries"]] is Nobody
    m = realm(monkeypatch, company(4))
    Nobody(m).first()
    Nobody(m).last()
    assert not m.given


def test_better_soldiers_hold_out_more_hope():
    archers, heavy, mammoths = (mercenary_value.hope(k, n) for k, n in ((ARCHER, 30), (HEAVY, 40), (MAMMOTH, 12)))
    assert archers.win < heavy.win and archers.lands < heavy.lands < 2.5
    assert mammoths.win > archers.win
