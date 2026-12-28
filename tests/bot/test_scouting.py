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
