"""One full square against another. The types are read from the game's own tables, so the game has to be there."""
import pytest

from claudeminions.battles import duels
from claudeminions.dominions import game_tables

try:
    game_tables.kind(18)
except Exception:                                                                                   # noqa: BLE001
    pytest.skip("needs Dominions 6", allow_module_level=True)

MILITIA, BARBARIAN, GUARD, HEAVY, HOPLITE, PIKENEER, KNIGHT, GIANT, TROLL, MAMMOTH, DOG, CORAL = 18, 139, 358, 38, 14, 79, 22, 842, 518, 419, 2153, 108
ONE = 1, 1


def fight(a, b, many=None, **more):
    return duels.duel(duels.standing(a), duels.standing(b), many, **more)


@pytest.mark.parametrize("a, b", [(HEAVY, MILITIA), (KNIGHT, HEAVY), (MAMMOTH, GIANT), (CORAL, HOPLITE), (DOG, HEAVY)])
def test_somebody_wins_or_nobody_and_it_is_the_same_from_the_other_side(a, b):
    d, turned = fight(a, b), fight(b, a).turned()
    assert 0.97 < d.win + d.lose < 1.0001
    assert tuple(d) == pytest.approx(tuple(turned), abs=0.02)


def test_like_against_like_is_even():
    d = fight(HEAVY, HEAVY, ONE)
    assert d.win == pytest.approx(d.lose, abs=1e-6)


def test_as_many_stand_on_a_square_as_there_is_room_for():
    assert [duels.standing(k).fits for k in (HEAVY, HOPLITE, KNIGHT, GIANT, DOG)] == [3, 4, 2, 1, 5]


def test_a_giant_beats_any_man_but_not_always_three():
    assert fight(GIANT, GUARD, ONE).win > 0.98 and fight(GIANT, GUARD).win < 0.95


def test_it_goes_by_what_they_are_like_and_not_by_their_type():
    man = duels.standing(HEAVY)
    skilled = man._replace(halves=(man.halves[0]._replace(attack=14, nimble=14),))
    assert duels.duel(skilled, man, ONE).win > 0.75


def test_a_lance_helps_who_has_one():
    assert fight(KNIGHT, HOPLITE, charge=True).win > fight(KNIGHT, HOPLITE).win + 0.03
    assert fight(HEAVY, HOPLITE, charge=True) == fight(HEAVY, HOPLITE)


def test_healing_and_poison_tell():
    troll, guard, foe = duels.standing(TROLL), duels.standing(CORAL), duels.standing(GIANT)
    assert duels.duel(troll, foe).win > duels.duel(troll._replace(regrows=(0.0, 0.0)), foe).win + 0.03
    assert duels.duel(guard, foe).win > duels.duel(guard, foe._replace(withstands=(5, 0))).win + 0.03


def test_the_timid_do_not_get_past_a_long_weapon():
    man, pike = duels.standing(BARBARIAN), duels.standing(PIKENEER)
    assert duels.duel(man._replace(morale=20), pike).win > duels.duel(man._replace(morale=5), pike).win + 0.02
