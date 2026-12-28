"""What the unit sheet says of armour and encumbrance, read from the installed game."""
import pytest

from claudeminions.dominions import game_tables

try:
    game_tables.kind(18)
except Exception:                                                                                   # noqa: BLE001
    pytest.skip("needs Dominions 6", allow_module_level=True)


@pytest.mark.parametrize("number, covered, tiring", [
    (40, (18, 18, 13, 13), 6),          # Heavy Infantry: mail and half helmet; the shield is not in it
    (437, (19, 20, 16, 16), 6),         # Jotun Herse, a giant: his hide of 5 under the same mail
    (139, (0, 9, 9, 9), 3),             # Barbarian: leather, and nothing on his head
    (46, (16, 11, 5, 5), 3),            # Mounted Commander, without his horse
    (3513, (3, 3, 3, 3), 2),            # the horse: only its hide
    (3516, (22, 16, 13, 13), 4),        # a war horse, its barding thicker at the head
    (2628, (18, 18, 18, 18), 8),        # a gryphon in barding that covers all of it alike
])
def test_armour_by_place_and_what_blows_cost(number, covered, tiring):
    kind = game_tables.kind(number)
    assert tuple(kind.cover_by_place.values()) == covered and kind.tiring == tiring


def test_what_has_no_encumbrance_of_its_own_never_tires():
    assert game_tables.kind(40).burden and any(k.burden and not k.tiring for k in map(game_tables.kind, range(1, 3000)))


@pytest.mark.parametrize("ritual, takes, refuses", [
    ("Herd of Moose", (80, 78), (57, 76)), ("Pride of Lions", (76, 67), (57, 80)), ("Herd of Elephants", (20, 76), (57, 80)),
    ("Sloth of Bears", (12, 80), (32, 57)), ("Summon Animals", (57, 80), ())])
def test_a_ritual_of_one_part_of_the_world_is_only_for_its_nations(ritual, takes, refuses):
    """By region, by name, or for all. Moose and lions were tried in the game with Jotunheim (80), Machaka (76) and Man (57)."""
    s = next(s for s in game_tables.spells() if s.name == ritual and s.school)
    assert all(s.open_to(n) for n in takes) and not any(s.open_to(n) for n in refuses)


def test_who_can_stand_up_again_endures_more():
    """Nidbathed have 'extralives 50' and Nidhere 100. Nobody else has the mark."""
    marked = {k: game_tables.kind(k).stands_up for k in (3675, 3677, 3685)}
    assert marked == {3675: 0, 3677: 0.5, 3685: 1}
    bathed, plain = game_tables.kind(3677), game_tables.kind(3675)
    assert bathed.endures == 1.5 * bathed.health and plain.endures == plain.health
