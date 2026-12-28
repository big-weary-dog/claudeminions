import random
import struct

import pytest

from claudeminions.battles import garrison_lines as lines
from claudeminions.dominions.order_file import AFTER_NAME, END, KIND, MASK, OWNER, RIDER, SQUAD, SQUADS, UNIT
from claudeminions.dominions.special_orders import EXPERIENCE, FORMATION, PLACE_X, PLACE_Y, SQUAD_ORDER, STAND

COMMANDER, PRIEST, CHIEF, BARBARIAN, MILITIA, ARCHER, HEAVY = 35, 240, 141, 139, 30, 33, 40


def test_a_squad_that_shoots_stands_back_with_its_commander_far_behind():
    assert (lines.post(ARCHER, 20, COMMANDER).squad, lines.post(ARCHER, 20, COMMANDER).chief) == (-3, -6)
    assert lines.post(HEAVY, 20, COMMANDER) == lines.Post(-1, 2, "attack", "box")
    assert lines.post(HEAVY, 5, COMMANDER).order == "guard commander"
    assert lines.post(BARBARIAN, 20, CHIEF).chief == 4


def test_every_chief_gets_a_squad_of_his_own():
    led = lines.shared_out([PRIEST, COMMANDER, COMMANDER, COMMANDER], [(HEAVY, 40), (ARCHER, 21)], random.Random(1))
    assert [k for k, _ in led] == [COMMANDER, COMMANDER, COMMANDER, PRIEST]
    assert [squad[0] for _, (squad,) in led] == [HEAVY, HEAVY, ARCHER, HEAVY] and led[2:] == [(COMMANDER, [(ARCHER, 21)]), (PRIEST, [(HEAVY, 2)])]
    assert led[0][1][0][1] + led[1][1][0][1] == 38


def test_a_priest_leads_only_a_few_even_if_others_must_then_lead_two_squads():
    led = lines.shared_out([COMMANDER, PRIEST, PRIEST], [(HEAVY, 40), (ARCHER, 20)], random.Random(1))
    assert led == [(COMMANDER, [(HEAVY, 36), (ARCHER, 20)]), (PRIEST, [(HEAVY, 2)]), (PRIEST, [(HEAVY, 2)])]


def test_the_few_of_a_further_type_go_to_the_priest():
    led = lines.shared_out([PRIEST, COMMANDER, COMMANDER], [(HEAVY, 20), (ARCHER, 9), (MILITIA, 1)], random.Random(1))
    assert led == [(COMMANDER, [(HEAVY, 20)]), (COMMANDER, [(ARCHER, 9)]), (PRIEST, [(MILITIA, 1)])]


def test_priests_lead_everybody_if_there_is_nobody_else():
    led = lines.shared_out([PRIEST, PRIEST], [(HEAVY, 40), (ARCHER, 20)], random.Random(1))
    assert led == [(PRIEST, [(HEAVY, 40)]), (PRIEST, [(ARCHER, 20)])]


def test_nobody_leads_a_fifth_type():
    for plain, attended in ((1, 1), (1, 2), (2, 1), (2, 3)):
        chiefs = [COMMANDER] * plain + [PRIEST] * attended
        for types in range(1, lines.HEAD * len(chiefs) + 1):
            for first in (1, 10):
                troops = [(MILITIA + i, first if not i else 10) for i in range(types)]
                led = lines.shared_out(chiefs, troops, random.Random(1))
                assert all(len({k for k, _ in own}) <= lines.HEAD for _, own in led)
                assert sum(n for _, own in led for _, n in own) == sum(n for _, n in troops)


def test_no_soldier_is_lost_or_made_up():
    for chiefs, troops in (([COMMANDER] * 4, [(HEAVY, 2)]), ([PRIEST], [(HEAVY, 1)]), ([COMMANDER], [(HEAVY, 7), (ARCHER, 3)]), ([COMMANDER], []),
                           ([COMMANDER, PRIEST, PRIEST, PRIEST], [(HEAVY, 3), (ARCHER, 2)])):
        led = lines.shared_out(chiefs, troops, random.Random(1))
        squads = [s for _, own in led for s in own]
        assert sorted(k for k, _ in led) == sorted(chiefs)
        assert {k: sum(n for q, n in squads if q == k) for k, _ in troops} == dict(troops) and all(n for _, n in squads)


def unit(number: int, kind: int, land: int, owner: int = 0, squad: int = -1, horse_of: int = 0xFFFFFFFF) -> bytes:
    out = bytearray(UNIT)
    struct.pack_into("<I", out, 0, number)
    struct.pack_into("<i", out, SQUAD, squad)
    struct.pack_into("<3h", out, KIND, kind, 0, land)
    struct.pack_into("<h", out, OWNER, owner)
    struct.pack_into("<I", out, RIDER, horse_of)
    return bytes(out)


def commander(place: int, number: int, *squads: int) -> bytes:
    after = bytearray(AFTER_NAME)
    struct.pack_into("<I", after, 0, number)
    struct.pack_into("<5i", after, SQUADS, *squads, *[-1] * (5 - len(squads)))
    return struct.pack("<i", place) + b"abc" + bytes([MASK]) + bytes(after)


@pytest.fixture
def state(tmp_path):
    units = [unit(500, COMMANDER, 15), *(unit(501 + i, HEAVY, 15, squad=7) for i in range(6)), unit(600, COMMANDER, 16, owner=61), unit(601, HEAVY, 16, 61, 8)]
    file = tmp_path / "state"
    file.write_bytes(bytes(300) + b"".join(units) + END + commander(0, 500, 7) + commander(1, 600, 8) + END + bytes(400))
    return file


def test_only_the_independents_of_these_lands_are_moved(state):
    before = state.read_bytes()
    assert lines.line_up(state, {15, 16}, random.Random(1)) == {15: 1}
    after = state.read_bytes()
    spot = lines._lists(after)[1][0]
    x, y = struct.unpack_from("2b", after, spot + STAND)
    assert x == -1 and abs(y) <= 6
    assert (after[spot + PLACE_X], struct.unpack_from("b", after, spot + PLACE_Y)[0]) == (2, y)
    assert {i for i, (a, b) in enumerate(zip(before, after)) if a != b} <= {spot + STAND, spot + STAND + 1, *(spot + f for f in (PLACE_X, PLACE_Y, SQUAD_ORDER, FORMATION))}


def test_those_who_stand_up_again_get_one_life_to_spare(tmp_path):
    nidbathed = 3677
    units = [unit(500, COMMANDER, 15), unit(501, nidbathed, 15, squad=7), unit(502, HEAVY, 15, squad=7), unit(600, COMMANDER, 16, owner=61)]
    file = tmp_path / "state"
    file.write_bytes(bytes(300) + b"".join(units) + END + commander(0, 500, 7) + commander(1, 600, 8) + END + bytes(400))
    before = file.read_bytes()
    lines.spare_lives(file)
    after = file.read_bytes()
    spot = lines._lists(after)[0][501] + lines.LIVES
    assert [i for i, (a, b) in enumerate(zip(before, after)) if a != b] == [spot] and after[spot] == 1


def test_experience_is_given_to_one_side_of_one_land_by_type(state):
    before = state.read_bytes()
    lines.set_experience(state, {(15, 0): {HEAVY: 30}, (16, 61): 7})
    after, units = state.read_bytes(), lines._lists(state.read_bytes())[0]
    got = {n: struct.unpack_from("<h", after, at + EXPERIENCE)[0] for n, at in units.items() if n}
    assert got == {500: 0, **{501 + i: 30 for i in range(6)}, 600: 7, 601: 7}
    assert {i for i, (a, b) in enumerate(zip(before, after)) if a != b} <= {at + EXPERIENCE + i for at in units.values() for i in (0, 1)}


def test_a_file_without_the_lists_is_left_alone(tmp_path):
    file = tmp_path / "state"
    file.write_bytes(bytes(5000))
    with pytest.raises(ValueError):
        lines.line_up(file, {1}, random.Random(1))
    assert file.read_bytes() == bytes(5000)
