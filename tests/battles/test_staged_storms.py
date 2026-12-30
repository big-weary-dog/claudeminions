import struct
from collections import Counter
from pathlib import Path

import pytest

from claudeminions.battles import staged_storms as storms
from claudeminions.battles.staged_battles import CAPTAIN, Squad
from claudeminions.battles.staged_storms import KNOWN, Mage, Party, Storm, StormStage, usual
from claudeminions.dominions import game_tables
from claudeminions.dominions.install import find_install

WARDEN, HUSCARL_FOE, DRAGON, SMITH, ARCHER = 65, 62, 86, 325, 50          # without archers nobody casts Flaming Arrows


def test_no_captain_leads_more_than_he_can():
    led = storms.shared_out([Squad(WARDEN, 120), Squad(HUSCARL_FOE, 10)])
    assert [sum(s.count for s in own) for own in led] == [50, 50, 30]
    assert sum((Counter({s.kind: s.count}) for own in led for s in own), Counter()) == {WARDEN: 120, HUSCARL_FOE: 10}


def test_there_are_two_captains_even_for_a_few_men_or_none():
    assert [len(own) for own in storms.shared_out([Squad(WARDEN, 5)])] == [1, 0]
    assert storms.shared_out([]) == [[], []]


def test_sappers_come_only_where_the_army_is_too_weak_for_the_walls():
    few, many = Party((Squad(WARDEN, 5),)), Party((Squad(WARDEN, 400),))
    assert storms.sappers(Storm(few, fort=4)) > storms.sappers(Storm(few, fort=1)) > 0 == storms.sappers(Storm(many, fort=1))
    assert storms.sappers(Storm(few, many, 4)) > storms.sappers(Storm(few, fort=4))


def test_the_map_puts_mages_after_the_captains_and_gives_them_their_luck():
    lines = storms._lines(7, 61, Party((Squad(WARDEN, 60),), (Mage(DRAGON, learnt=(("fire", 4),)),)), 3)
    assert lines == ["#land 7", "#owner 61", "#defence 0", f"#population {storms.TAXPAYERS}", f"#commander {CAPTAIN}", f"#units 50 {WARDEN}",
                     f"#commander {CAPTAIN}", f"#units 10 {WARDEN}", f"#commander {CAPTAIN}", f"#units 3 {storms.SAPPER}", f"#commander {DRAGON}", "#mag_fire 4"]


def test_the_map_gives_a_mage_what_he_wears():
    sword = next(i for i in game_tables.items() if i.name == "Frost Brand")
    lines = storms._lines(7, 61, Party((), (Mage(SMITH, learnt=(("earth", 3),), items=(sword.number,)), Mage(DRAGON))))
    assert lines[-4:] == [f"#commander {SMITH}", "#mag_earth 3", '#additem "Frost Brand"', f"#commander {DRAGON}"]


@pytest.mark.parametrize("orders", [False, True])
def test_a_nation_is_taught_the_spells_of_a_school_and_forgets_nothing(orders):
    head = b"" if orders else b"\x02\x01\xff\xff" + struct.pack("<i", 61)
    before = b"before" + head + KNOWN + b"\xff\xff" + struct.pack("<7H", 1, 0, 0, 2, 0, 0, 0) + b"after"
    after = storms.taught(before, 61, {"Conjuration": 0, "Enchantment": 3}, orders)
    assert after.startswith(b"before" + head + KNOWN) and after.endswith(struct.pack("<7H", 1, 0, 0, 2, 3, 0, 0) + b"after")
    known = struct.unpack(f"<{(len(after) - len(b'before' + head) - 16 - 5) // 2}h", after[len(b"before" + head):-16 - 5])
    flaming = next(s for s in game_tables.spells() if s.name == "Flaming Arrows")
    assert len(known) == len(set(known)) > 6 and (flaming.number in known) == (flaming.level <= 3)


@pytest.mark.game
@pytest.mark.skipif(not (find_install() and Path("out/Forge_Test").is_dir()), reason="storms forts in the real game, on a map in out/")
def test_a_storm_is_fought_at_the_walls_and_the_mage_casts(tmp_path):
    arrows = next(s for s in game_tables.spells() if s.name == "Flaming Arrows")
    mage = Mage(DRAGON, (arrows.number,), (("fire", arrows.gems),))
    party = Party(usual({WARDEN: 60, ARCHER: 30}), (mage,), ((arrows.school, arrows.level),))
    strong, empty = StormStage(Path("out/Forge_Test"), folder=tmp_path).storm([Storm(party, Party(usual({WARDEN: 10})), 1), Storm(party, fort=2)], "a")
    assert strong.ours == empty.ours == {WARDEN: 60, ARCHER: 30} and strong.theirs == {WARDEN: 10} and not empty.theirs
    assert strong.won and strong.spells["Flaming Arrows"]


@pytest.mark.game
@pytest.mark.skipif(not (find_install() and Path("out/Forge_Test").is_dir()), reason="fights in the real game, on a map in out/")
def test_armies_meet_in_the_open_and_the_mages_of_either_side_cast(tmp_path):
    curse = next(s for s in game_tables.spells() if s.name == "Curse of Stones")        # Flaming Arrows the game often leaves out in small armies
    men, mage = usual({WARDEN: 30, ARCHER: 60}), Mage(SMITH, (curse.number,), (("earth", curse.gems + 1),), (("earth", 3),))
    plain, taught = Party(men), Party(men, (mage,), ((curse.school, curse.level),))
    for fight in StormStage(Path("out/Forge_Test"), folder=tmp_path).field([(taught, plain), (plain, taught)], "a"):
        assert fight.ours == fight.theirs == {WARDEN: 30, ARCHER: 60} and fight.spells["Curse of Stones"]


@pytest.mark.game
@pytest.mark.skipif(not (find_install() and Path("out/Forge_Test").is_dir()), reason="fights in the real game, on a map in out/")
def test_the_game_gives_a_mage_what_he_wears(tmp_path):
    sword = next(i.number for i in game_tables.items() if i.name == "Frost Brand")
    mages = Mage(SMITH, items=(sword,)), Mage(DRAGON)
    _, match, *_ = StormStage(Path("out/Forge_Test"), folder=tmp_path)._staged([(Party(usual({WARDEN: 10}), mages), Party(usual({WARDEN: 10})), 0, ())], "")
    orders = match.view(storms.LEFT).orders
    worn = {c.unit.kind: list(orders.worn(c).values()) for c in orders.commanders if c.unit.kind in (SMITH, DRAGON)}
    assert worn == {SMITH: [sword], DRAGON: []}
