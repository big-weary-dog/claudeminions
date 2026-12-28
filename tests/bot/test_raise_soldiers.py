"""One purse for the soldiers of all lands: a gold piece goes where it buys most."""
import itertools

import pytest

from claudeminions.bot.decisions import raise_soldiers
from claudeminions.bot.decisions.choose_soldiers import Offer
from claudeminions.bot.decisions.raise_soldiers import Land, share_out, worth_of_gold
from claudeminions.bot.questions.land_production import Means
from claudeminions.dominions import game_tables
from claudeminions.dominions.install import find_install

pytestmark = pytest.mark.skipif(find_install() is None, reason="reads the installed game")

WARRIOR, ICECLAD, MAMMOTH, SPEAR = 131, 132, 419, 28


def offered(have, **likes):
    kinds = [game_tables.kind(globals()[name]) for name in likes]
    return Offer(kinds, [game_tables.gold(k.number) for k in kinds], list(likes.values()), have)


def capital(resources=400):
    return Land(1, offered(Means(resources, 400, 0), ICECLAD=105.0, MAMMOTH=195.0))


def village(room=40, **more):
    have = Means(100, 100, 0)
    return Land(2, offered(have, SPEAR=40.0), room=room, fewest=4, after=offered(have, SPEAR=40.0), **more)


def test_good_soldiers_first_then_villagers_then_mammoths():
    few = share_out([capital(), village()], 60)
    assert set(few[0].troops) == {ICECLAD} and not few[1].troops
    some = share_out([capital(), village()], 260)
    assert some[0].troops[ICECLAD] == 10 and some[1].troops[SPEAR] >= 8 and MAMMOTH not in some[0].troops
    much = share_out([Land(1, offered(Means(400, 800, 0), ICECLAD=105.0, MAMMOTH=195.0)), village()], 5000)
    assert much[1].troops[SPEAR] >= 8 and sum(lot.gold for lot in much) <= 5000


def test_a_captain_is_part_of_the_price():
    assert not share_out([village(room=0)], 1000)[0].troops                                   # nobody could lead them
    lot = share_out([village(room=0, captain=(34, 60, 40))], 1000)[0]
    assert lot.captain == 34 and lot.gold == 60 + sum(game_tables.gold(k) * n for k, n in lot.troops.items())
    assert not share_out([village(room=0, captain=(34, 60, 40))], 90)[0].troops                # too few for the rest of the gold
    assert not share_out([village(captain=(34, 60, 40))], 1000)[0].captain                    # somebody with room is there


def test_never_more_than_the_purse_and_close_to_the_best():
    lands = [capital(200), village(), village(room=0, captain=(34, 60, 40))]
    for purse in range(0, 700, 45):
        lots = share_out(lands, purse)
        assert sum(lot.gold for lot in lots) <= purse
        steps = [[land.lot(gold, 0.0) for gold in range(0, purse + 1, 15)] for land in lands]
        best = max(sum(lot.worth for lot in some) for some in itertools.product(*steps) if sum(lot.gold for lot in some) <= purse)
        assert sum(lot.worth for lot in lots) >= 0.9 * best


def test_gold_is_kept_only_where_next_month_could_use_it():
    """Two months of one capital: the purse of today, and what comes in by next month."""
    now = capital(200)
    short = worth_of_gold([now, capital(400)], 100 + 50)
    assert MAMMOTH not in share_out([now], 200, short)[0].troops and sum(lot.gold for lot in share_out([now], 200, short)) < 200
    assert worth_of_gold([now, capital(400)], 5000) == 0 and MAMMOTH in share_out([now], 200, 0.0)[0].troops


def test_no_land_buys_nothing():
    assert share_out([], 100) == [] and raise_soldiers.Lot().gold == 0
