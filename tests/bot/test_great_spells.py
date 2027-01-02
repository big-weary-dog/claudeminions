"""Who could cast a spell that is too high for him, and with which boosters."""
import pytest

from claudeminions.bot.questions import great_spells
from claudeminions.dominions import game_tables

SPELL = {s.name: s for s in game_tables.spells() if s.school}
ITEM = {i.name: i for i in game_tables.items()}
ANYBODY = next(k for k in map(game_tables.kind, (242,)))


def names(way):
    return sorted(i.name for i in way.boosters)


def short_by(spell, n):
    """A mage with that many levels too few in the spell's first path."""
    path = next(iter(spell.needs))
    return {p: v - (n if p == path else 0) for p, v in spell.needs.items()}


def test_a_gem_is_enough_for_one_level():
    spell = SPELL["Marble Warriors"]
    way = great_spells.cheapest_way(spell, ANYBODY, short_by(spell, 1), [])
    assert way.boosters == () and way.gems_to_cast["earth"] == spell.gems + 1


def test_the_second_level_takes_a_booster_that_somebody_can_forge():
    spell = SPELL["Marble Warriors"]
    his = short_by(spell, 2)
    assert great_spells.cheapest_way(spell, ANYBODY, his, []) is None
    way = great_spells.cheapest_way(spell, ANYBODY, his, [{"earth": 2}])
    assert names(way) == ["Earth Boots"] and way.gems_to_forge == {"earth": 10}


def test_what_lies_ready_costs_nothing_and_worn_slots_are_taken():
    spell, boots = SPELL["Marble Warriors"], ITEM["Earth Boots"]
    his = short_by(spell, 2)
    way = great_spells.cheapest_way(spell, ANYBODY, his, [], treasury=[boots])
    assert names(way) == ["Earth Boots"] and not way.to_forge
    assert great_spells.cheapest_way(spell, ANYBODY, his, [{"earth": 2}], worn=[boots]) is None


def test_nothing_gives_a_path_that_he_does_not_have():
    assert great_spells.cheapest_way(SPELL["Marble Warriors"], ANYBODY, {"fire": 9}, [{"earth": 9, "blood": 9}]) is None


def test_research_counts_the_forging_too():
    spell = SPELL["Marble Warriors"]
    way = great_spells.cheapest_way(spell, ANYBODY, short_by(spell, 2), [{"earth": 2}])
    boots = ITEM["Earth Boots"].level
    assert way.research({}) == great_spells.points(0, spell.level) + great_spells.points(0, boots)
    assert way.research({spell.school: 9, "Construction": 9}) == 0
    assert great_spells.points(0, 8) == 9550 and great_spells.points(0, 9) == 17650
