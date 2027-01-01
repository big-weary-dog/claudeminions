"""What a spell is worth depends on whom it meets, and on how long the mage stays awake."""
import pytest

from claudeminions.battles import spell_worth
from claudeminions.dominions import game_tables

try:
    game_tables.kind(18)
except Exception:                                                                                   # noqa: BLE001
    pytest.skip("needs Dominions 6", allow_module_level=True)

KNIGHTS, OURS = {22: 40}, {65: 60}


def spell(name):
    return next(s for s in game_tables.spells() if s.name == name and s.school and not s.ritual)


def test_a_gem_is_a_hundred_fatigue_and_a_stronger_mage_bears_it_better():
    s = spell("Summon Lesser Earth Elemental")
    assert [spell_worth.tires(s, level) for level in (1, 2, 4)] == [100, 50, 25]


def test_nobody_is_told_to_cast_until_he_drops():
    known = [spell("Summon Lesser Earth Elemental"), spell("Blade Wind"), spell("Poison Darts")]
    for level in range(1, 6):
        levels = {"earth": level, "nature": level}
        steps = spell_worth.script([s for s in known if level >= next(iter(s.needs.values()))], levels, {"earth": 9}, KNIGHTS, OURS)
        assert sum(spell_worth.tires(s, level) for s in steps) < 100


def test_no_more_casts_than_gems_and_creatures_first():
    known = [spell("Summon Lesser Earth Elemental"), spell("Magma Bolts")]
    steps = [s.name for s in spell_worth.script(known, {"earth": 5, "fire": 5}, {"earth": 2}, KNIGHTS, OURS)]
    assert steps[:2] == ["Summon Lesser Earth Elemental"] * 2 and set(steps[2:]) == {"Magma Bolts"}


def test_what_reaches_nobody_from_behind_the_foot_is_worth_nothing():
    assert spell_worth.worth(spell("Flame Eruption"), 3, KNIGHTS, OURS) == 0 < spell_worth.worth(spell("Lightning Bolt"), 3, KNIGHTS, OURS)


def test_who_becomes_a_slave():
    assert [n for n in ("Communion Master", "Communion Slave", "Body Ethereal") if spell_worth.gives_himself_up(spell(n))] == ["Communion Slave"]


def test_one_gem_lifts_a_mage_by_one_level_and_never_by_more():
    storm = spell("Flame Storm")                                                                    # fire 5, and a gem for its own fatigue
    assert spell_worth.gem_bill(storm, {"fire": 5}) == {"fire": storm.gems}
    assert spell_worth.gem_bill(storm, {"fire": 4}) == {"fire": storm.gems + 1}
    assert spell_worth.gem_bill(storm, {"fire": 3}) is None and spell_worth.gem_bill(storm, {"air": 9}) is None


def test_a_script_pays_for_the_gem_that_lifts_him():
    bolt = spell("Lightning Bolt")                                                                  # air 2
    assert [len(spell_worth.script([bolt], {"air": 1}, {"air": n}, KNIGHTS, OURS)) for n in (0, 1, 2)] == [0, 1, 2]
    assert len(spell_worth.script([bolt], {"air": 2}, {}, KNIGHTS, OURS)) == spell_worth.STEPS


def test_there_are_no_holy_gems():
    assert spell_worth.gem_bill(next(s for s in game_tables.spells() if s.name == "Smite" and "holy" in s.needs), {"holy": 2}) is None
