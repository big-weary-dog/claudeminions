"""What a scout's report says about who stands in a land."""
import pytest

from claudeminions.bot.questions import scouting
from claudeminions.dominions import game_tables

SWORDS, MAULS, CHIEF, ARCHER, MILITIA, NO_SHIELD, HEAVY_FOOT = 139, 140, 141, 33, 18, 30, 39


@pytest.fixture(autouse=True)
def _game():
    try:
        game_tables.kind(MAULS)
    except Exception:                                                                               # noqa: BLE001
        pytest.skip("needs Dominions 6")


@pytest.mark.parametrize("named", ((MAULS,), (MAULS, CHIEF)))
def test_barbarians_have_swords_and_mauls_though_a_scout_names_one_and_the_chiefs_are_no_troops(named):
    there = scouting.shares(named)
    assert set(there) == {SWORDS, MAULS} and min(there.values()) > 0.3


def test_the_sort_of_militia_that_was_named_stands_there_and_so_do_soldiers_whom_nobody_named():
    there = scouting.shares((MILITIA, ARCHER))
    assert MILITIA in there and NO_SHIELD not in there and HEAVY_FOOT in there
    assert sum(there.values()) == pytest.approx(1)


def test_types_that_were_never_met_together_make_equal_parts():
    never = tuple(k.number for k in game_tables.kinds() if not k.mage and k.name and not scouting._met((k.name,)))[:2]
    assert scouting.shares(never) == {k: 0.5 for k in never}


def test_nothing_is_said_of_soldiers_where_only_a_mage_was_named():
    mage = next(k.number for k in game_tables.kinds() if k.mage)
    assert scouting.shares((mage,)) == {}


def test_a_land_nobody_looked_at_is_not_one_where_scouts_could_name_nobody():
    """The second kind are a few rare small garrisons, and the bot once took every unscouted land for one of them."""
    nobody_looked = scouting.possible(scouting.Known())
    assert nobody_looked == scouting.anybody()
    assert 50 < sum(g.units for g in nobody_looked) / len(nobody_looked) < 80
    middle = sum(x * chance for x, chance in scouting.sizes(scouting.Known()))
    assert 45 < middle < 80


def test_a_counted_mage_leads_and_what_illusionists_conjure_is_no_garrison():
    there, = scouting.possible(scouting.Known(counted=((341, 2), (286, 3))))
    assert (341, 2) in there.chiefs and there.troops == ((286, 3),)
    assert not {k for g in scouting.met() for k, _ in g.troops} & set(scouting.ILLUSIONS)


def test_somebody_who_hides_stands_in_a_land_that_looks_empty():
    assert scouting.hidden() and all(any(game_tables.kind(k).mage for k, _ in g.chiefs) for g in scouting.hidden())
