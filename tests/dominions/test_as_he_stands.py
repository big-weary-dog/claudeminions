"""What spells and blessings make of somebody, against the words of the game's own help."""
import pytest

from claudeminions.battles import fight_traits
from claudeminions.dominions import game_tables
from claudeminions.dominions.as_he_stands import _skin, as_he_stands

WISDOM = 600                    # a titan with 3 points of hide
KNIGHT, SPEARMAN = 22, 40


def him(**how):
    return game_tables.kind(as_he_stands(WISDOM, **how))


@pytest.mark.parametrize("mark, naked, hide", [(1 << 16, 10, 15), (1 << 28, 13, 20), (1 << 4, 7, 10)])
def test_a_skin_adds_up_to_its_limit(mark, naked, hide):
    assert (_skin(0, mark), _skin(hide - 1, mark)) == (naked, hide + {1 << 16: 2, 1 << 28: 4, 1 << 4: 0}[mark])


def test_only_the_hardest_skin_counts():
    assert him(spells=["Personal Stoneskin", "Personal Ironskin"]).protection == him(spells=["Personal Ironskin"]).protection == 16


def test_blessings_do_what_the_table_says():
    plain, blessed = him(), him(blessings=["Quickness", "Attack Skill", "Hard Skin", "Fortitude", "Regeneration"])
    assert (blessed.attack - plain.attack, blessed.defence - plain.defence, blessed.protection - plain.protection) == (3, 2, 5)
    assert blessed.fortified and blessed.value(game_tables.REGENERATES) == 10
    assert [a.pace for a in blessed.arsenal] == [2 * a.pace for a in plain.arsenal]


def test_the_same_man_has_the_same_number():
    assert as_he_stands(WISDOM, blessings=("Luck", "Awe")) == as_he_stands(WISDOM, blessings=["Awe", "Luck"])


@pytest.mark.parametrize("how", [dict(items=(230,)), dict(spells=("Personal Ironskin",)), dict(spells=("Body Ethereal",)), dict(spells=("Personal Mistform",)),
                                 dict(blessings=("Fortitude",)), dict(blessings=("Displacement",))])
def test_protection_of_every_sort_costs_him_less_health(how):
    assert fight_traits.pair(KNIGHT, as_he_stands(WISDOM, **how), 4).harm < fight_traits.pair(KNIGHT, WISDOM, 4).harm


@pytest.mark.parametrize("name, holds", [("Carrion Bow", ["Enchanted Spear", "Owl", "Carrion Bow"]), ("Horned Helmet", ["Enchanted Spear", "Owl", "Gore"]),
                                         ("Fire Sword", ["Owl", "Fire Sword"])])
def test_only_what_is_held_in_the_hand_takes_the_place_of_the_spear(name, holds):
    assert him(items=(next(i.number for i in game_tables.items() if i.name == name),)).weapons == holds
