"""The resources that a land has, and what a fort draws from the lands beside it."""
from types import SimpleNamespace

import pytest

from claudeminions.bot.questions import land_production
from claudeminions.bot.questions.land_production import Means
from claudeminions.dominions import game_tables
from claudeminions.dominions.install import find_install
from claudeminions.dominions.order_file import Given, Province

pytestmark = pytest.mark.skipif(find_install() is None, reason="reads the installed game")
CAELUM, ULM, IND, ICE_FORT, GREAT_IRON_MINE, IRON_THRONE, MASTER_SMITH, FRIAR, ICE_CRAFTER = 71, 60, 67, 23, 603, 1363, 325, 148, 1283


def land(resources=100, fort=0, sites=(), unrest=0, scales=None, throne=0, temple=False):
    return SimpleNamespace(temple=temple, resources=resources, fort=fort, scales=scales or {}, unrest=unrest, population=5000, sites=sites, throne=throne, strength=1)


def realm(reports, nation=CAELUM, cold=3, terrain=None, borders=None, commanders=()):
    """All these lands lie beside each other, and all are ours."""
    return SimpleNamespace(links={n: [x for x in reports if x != n] for n in reports}, reports=reports, mine=set(reports), terrain=terrain or {}, borders=borders or {},
                           chill=lambda n: cold, orders=SimpleNamespace(nation=nation, commanders=commanders, god_dominion=6))


def test_a_fort_draws_from_the_land_beside_it_and_not_from_a_fort():
    view = realm({1: land(fort=1), 2: land(), 3: land(fort=20)})
    assert land_production.drawn(view, 1, 2) == 15 and land_production.drawn(view, 1, 3) == 0 and land_production.drawn(view, 2, 1) == 0


def test_a_mine_adds_its_resources_whatever_the_scales_and_the_unrest():
    """The recruitment screen of a Caelum game with this mine showed our sum to the last resource, month after month."""
    assert game_tables.site(GREAT_IRON_MINE).arms == 150
    assert land_production.iron(realm({1: land(sites=(GREAT_IRON_MINE,))}), 1) == 250
    assert land_production.iron(realm({1: land(sites=(GREAT_IRON_MINE,), unrest=100, scales={"sloth": 2})}), 1) == 35 + 150
    assert land_production.iron(realm({1: land(sites=(IRON_THRONE,), throne=2)}), 1) == 100             # only for whoever claimed it
    assert land_production.iron(realm({1: land(sites=(IRON_THRONE, GREAT_IRON_MINE), throne=2)}), 1) == 250      # which does not hide the mine


def test_an_ice_fort_draws_more_the_colder_it_is():
    drew = {cold: land_production.drawn(realm({1: land(fort=ICE_FORT), 2: land()}, cold=cold), 1, 2) for cold in (0, 3, 4, 5)}
    assert drew == {0: 42, 3: 60, 4: 66, 5: 72}


def test_nothing_is_drawn_out_of_the_sea_or_over_a_wall():
    lands = {1: land(fort=1), 2: land()}
    assert land_production.drawn(realm(lands, terrain={2: 4}), 1, 2) == land_production.drawn(realm(lands, borders={frozenset((1, 2)): 4}), 1, 2) == 0


def test_forts_that_want_more_than_all_divide_it():
    view = realm({1: land(fort=4), 2: land(fort=4), 3: land()})
    assert [land_production.drawn(view, n, 3) for n in (1, 2)] == [49, 49] and land_production.means(view, 3).arms == 0


def test_ulm_and_its_smiths_get_more_out_of_a_fort():
    smith = SimpleNamespace(unit=SimpleNamespace(kind=MASTER_SMITH, province=1))
    assert land_production.means(realm({1: land(fort=1)}, nation=ULM, commanders=[smith]), 1).arms == 125 + 10


def test_ice_crafters_add_resources_for_each_degree_of_cold():
    """As the game showed them: four for each degree, each of them, and none in the warmth."""
    crafters = [SimpleNamespace(unit=SimpleNamespace(kind=ICE_CRAFTER, province=1))] * 2
    added = {cold: land_production.smiths(realm({1: land(fort=1)}, cold=cold, commanders=crafters), 1) for cold in (-2, 0, 1, 3)}
    assert added == {-2: 0, 0: 0, 1: 8, 3: 24}


def test_sacred_soldiers_are_limited_by_the_god_and_not_by_the_land():
    """In 1274 recorded queues never more came than this, and in three more than the dominion in the land."""
    lands = {1: land(fort=1), 2: land()} | {n: land(temple=True) for n in range(3, 8)}
    assert land_production.means(realm(lands), 1).holy == 6 + 1
    assert land_production.means(realm(lands, nation=IND), 1).holy == 6 + 1 + 5


def test_a_sacred_commander_takes_holy_points_in_the_month_he_is_begun():
    queue = Province(1, "", [(FRIAR, 60)] * 2, [])
    view = SimpleNamespace(orders=SimpleNamespace(provinces={1: queue}))
    assert land_production.left(view, 1, Means(100, 100, 7)).holy == 5
    queue.begun = Given(holy=1), Given()
    assert land_production.left(view, 1, Means(100, 100, 7)).holy == 6


def test_month_one_counts_the_taxes_while_the_score_table_says_nothing():
    """A recorded capital of Arcoscephale: the game put 601 into its table a month later."""
    home = land(fort=3, scales={"turmoil": -3, "sloth": -3, "death": -3})
    home.population = 40210
    view = realm({1: home}, nation=50, cold=0)
    view.scores = {50: [SimpleNamespace(income=0)]}
    assert land_production.income(view) == pytest.approx(601, abs=3)
    view.scores[50].append(SimpleNamespace(income=743))
    assert land_production.income(view) == 743
