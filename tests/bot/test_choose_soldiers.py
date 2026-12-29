"""Which soldiers are bought: gold is the only price, and what lapses with the month costs nothing."""
import pytest

from claudeminions.battles import matchups
from claudeminions.bot.decisions import choose_soldiers
from claudeminions.bot.decisions.choose_soldiers import Offer
from claudeminions.bot.questions.land_production import Means
from claudeminions.dominions import game_tables
from claudeminions.dominions.install import find_install

pytestmark = pytest.mark.skipif(find_install() is None, reason="reads the installed game")

ARCHER, WARRIOR, ICECLAD, MAMMOTH, HYDRA = 128, 131, 132, 419, 1831


def bought(purse, have, **likes):
    """What is bought of these types, if one more of each adds so much."""
    likes = {globals()[name]: like for name, like in likes.items()}
    return Offer.of({k: game_tables.gold(k) for k in likes}, have, likes).lot(purse)


def test_resources_are_a_limit_and_no_price():
    assert bought(420, Means(1200, 900, 0), WARRIOR=8.0, ICECLAD=17.0) == {ICECLAD: 28}
    few = bought(300, Means(200, 487, 0), WARRIOR=8.0, ICECLAD=17.0)
    assert few[WARRIOR] > 20                                                        # resources run out first, so those who need little of them


def test_no_more_than_the_month_can_raise_and_half_of_them_shoot():
    for purse, have in ((300, Means(200, 300, 0)), (95, Means(1000, 1000, 0)), (3000, Means(5000, 5000, 0)), (-20, Means(-5, 3, -1))):
        lot = bought(purse, have, ARCHER=100, WARRIOR=40)
        kinds = {game_tables.kind(k): n for k, n in lot.items()}
        assert sum(game_tables.gold(k) * n for k, n in lot.items()) <= max(0, purse)
        assert sum(k.arms * n for k, n in kinds.items()) <= max(0, have.arms) and sum(k.points * n for k, n in kinds.items()) <= have.points
        assert sum(lot.values()) <= choose_soldiers.MOST_A_MONTH
        assert 2 * sum(n for k, n in lot.items() if matchups.shoots(k)) <= sum(lot.values())
        assert (lot.get(ARCHER, 0) >= 4) == (purse > 0)


def test_shooters_never_stand_alone_when_gold_is_worth_more_elsewhere():
    """The warrior is not worth his gold here and the archer is: they still come in pairs, or not at all if the pair does not pay."""
    kinds = [game_tables.kind(k) for k in (ARCHER, WARRIOR)]
    here = Offer(kinds, [10, 10], [60.0, 25.0], Means(1000, 1000, 0))
    lot = here.lot(200, gold_worth=3.0)
    assert lot == {ARCHER: 10, WARRIOR: 10}
    assert here.lot(200, gold_worth=5.0) == {}
    alone = Offer(kinds[:1], [10], [60.0], Means(1000, 1000, 0))
    assert alone.lot(200, gold_worth=3.0) == {ARCHER: 20}                           # nobody could stand in front


def test_nobody_raises_beasts_that_poison_their_own_side():
    assert "poisoncloud" in game_tables.kind(HYDRA).abilities
    assert set(bought(300, Means(200, 200, 0), HYDRA=500.0, WARRIOR=1.0)) == {WARRIOR}
