"""The resources that a land has, and what a fort draws from the lands beside it."""
from types import SimpleNamespace

import pytest

from claudeminions.bot.questions import land_production
from claudeminions.dominions import game_tables
from claudeminions.dominions.install import find_install

pytestmark = pytest.mark.skipif(find_install() is None, reason="reads the installed game")
CAELUM, ULM, ICE_FORT, GREAT_IRON_MINE, IRON_THRONE, MASTER_SMITH = 71, 60, 23, 603, 1363, 325


def land(resources=100, fort=0, sites=(), unrest=0, scales=None, throne=0):
    return SimpleNamespace(resources=resources, fort=fort, scales=scales or {}, unrest=unrest, population=5000, sites=sites, throne=throne, strength=1)


def realm(reports, nation=CAELUM, cold=3, terrain=None, borders=None, commanders=()):
    """All these lands lie beside each other, and all are ours."""
    return SimpleNamespace(links={n: [x for x in reports if x != n] for n in reports}, reports=reports, mine=set(reports), terrain=terrain or {}, borders=borders or {},
                           chill=lambda n: cold, orders=SimpleNamespace(nation=nation, commanders=commanders))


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
