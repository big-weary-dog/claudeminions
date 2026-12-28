"""Which soldiers are bought: gold is the only price, and what lapses with the month costs nothing."""
import pytest

from claudeminions.battles import matchups
from claudeminions.bot.decisions import choose_soldiers
from claudeminions.bot.questions.land_production import Means
from claudeminions.dominions import game_tables
from claudeminions.dominions.install import find_install

pytestmark = pytest.mark.skipif(find_install() is None, reason="reads the installed game")

ARCHER, WARRIOR, ICECLAD, MAMMOTH = 128, 131, 132, 419          # of Caelum
GLADIATOR, TRIARIUS = 12, 666                                   # of Pythium
FOES = {28: 10}


def bought(purse, have, *kinds, foes=FOES):
    return choose_soldiers.raised({k: game_tables.gold(k) for k in kinds}, purse, have, foes=foes)


def test_two_iceclads_come_before_a_mammoth():
    two = Means(2 * game_tables.kind(ICECLAD).arms, 2 * game_tables.kind(ICECLAD).points, 0)
    assert bought(1000, two, ICECLAD, MAMMOTH) == {ICECLAD: 2}                      # although gold for the mammoth is there
    assert bought(150, Means(900, 500, 0), ICECLAD, MAMMOTH) == {ICECLAD: 10}


def test_resources_are_used_when_they_are_there():
    lot = bought(420, Means(922, 487, 0), WARRIOR, ICECLAD, MAMMOTH)
    assert MAMMOTH not in lot and lot[ICECLAD] >= 20
    few = bought(300, Means(200, 487, 0), WARRIOR, ICECLAD, MAMMOTH)
    assert few[WARRIOR] > 20                                                        # resources run out first, so those who need little of them


def test_no_more_than_the_month_can_raise_and_half_of_them_shoot(monkeypatch):
    monkeypatch.setattr(choose_soldiers, "liked", lambda prices, foes, tailor: (
        [(game_tables.kind(k), price) for k, price in prices.items()], {k: 100 if k == ARCHER else 40 for k in prices}))
    for purse, have in ((300, Means(200, 300, 0)), (95, Means(1000, 1000, 0)), (3000, Means(5000, 5000, 0)), (-20, Means(-5, 3, -1))):
        lot = bought(purse, have, ARCHER, WARRIOR)
        kinds = {game_tables.kind(k): n for k, n in lot.items()}
        assert sum(game_tables.gold(k) * n for k, n in lot.items()) <= max(0, purse)
        assert sum(k.arms * n for k, n in kinds.items()) <= max(0, have.arms) and sum(k.points * n for k, n in kinds.items()) <= have.points
        assert sum(lot.values()) <= choose_soldiers.MOST_A_MONTH
        assert 2 * sum(n for k, n in lot.items() if matchups.shoots(k)) <= sum(lot.values())
        assert (lot.get(ARCHER, 0) >= 4) == (purse > 0)


def test_who_goes_home_after_one_battle_is_worth_one_battle(monkeypatch):
    monkeypatch.setattr(choose_soldiers, "liked", lambda prices, foes, tailor: (
        [(game_tables.kind(k), price) for k, price in prices.items()], {k: 60.0 for k in prices}))
    have = Means(1000, 1000, 0)
    assert choose_soldiers.raised({GLADIATOR: 10, TRIARIUS: 15}, 150, have) == {TRIARIUS: 10}       # dearer, but he fights about three times as often
    assert choose_soldiers.raised({GLADIATOR: 10}, 150, have) == {GLADIATOR: 15}                    # with nobody else on offer they still come


def test_shooters_never_stand_alone_when_gold_is_worth_more_elsewhere():
    """The warrior is not worth his gold here and the archer is: they still come in pairs, or not at all if the pair does not pay."""
    kinds = [game_tables.kind(k) for k in (ARCHER, WARRIOR)]
    here = choose_soldiers.Offer(kinds, [10, 10], [60.0, 25.0], Means(1000, 1000, 0))
    lot = here.lot(200, gold_worth=3.0)
    assert lot == {ARCHER: 10, WARRIOR: 10}
    assert here.lot(200, gold_worth=5.0) == {}
    alone = choose_soldiers.Offer(kinds[:1], [10], [60.0], Means(1000, 1000, 0))
    assert alone.lot(200, gold_worth=3.0) == {ARCHER: 20}                           # nobody could stand in front
