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


def test_he_stays_awake_until_his_last_step():
    known = [spell("Summon Lesser Earth Elemental"), spell("Blade Wind"), spell("Poison Darts")]
    for level in range(1, 6):
        levels = {"earth": level, "nature": level}
        steps = spell_worth.script([s for s in known if level >= next(iter(s.needs.values()))], levels, {"earth": 9}, KNIGHTS, OURS, 14)
        assert steps and sum(spell_worth.tires(s, level) for s in steps[:-1]) < 100


def test_who_has_no_strength_for_five_casts_is_told_fewer():
    for name, path, casts in (("Fire Darts", "fire", 4), ("Animate Dead", "death", 4), ("Flying Shards", "earth", 3)):           # 20, 20 and 30 fatigue
        assert spell_worth.script([spell(name)], {path: 1}, {}, KNIGHTS, OURS, 14) == [spell(name)] * casts


def test_a_creature_that_costs_him_all_his_strength_is_his_last_step():
    creature = spell("Summon Lesser Earth Elemental")                                               # a hundred fatigue for a mage of level 1
    assert spell_worth.script([creature], {"earth": 1}, {"earth": 3}, KNIGHTS, OURS, 14) == [creature]


def test_no_more_casts_than_gems_and_creatures_first():
    known = [spell("Summon Lesser Earth Elemental"), spell("Magma Bolts")]
    steps = [s.name for s in spell_worth.script(known, {"earth": 5, "fire": 5}, {"earth": 2}, KNIGHTS, OURS, 14)]
    assert steps[:2] == ["Summon Lesser Earth Elemental"] * 2 and set(steps[2:]) == {"Magma Bolts"}


def test_with_all_research_done_he_is_told_to_use_his_gems():
    for levels in (game_tables.kind(202).levels, game_tables.kind(203).levels):                     # the seraphs of Caelum
        known = [s for s in game_tables.spells() if s.school and not s.ritual and s.needs and not s.nations and spell_worth.gem_bill(s, levels)]
        bare, rich = (spell_worth.script(known, levels, dict.fromkeys(levels, n), KNIGHTS, OURS, 14) for n in (0, 3))
        assert bare and not any(s.gems for s in bare) and any(s.gems for s in rich)
        assert sum(spell_worth.tires(s, levels[next(iter(s.needs))]) for s in rich[:-1]) < 100


def test_from_farther_forward_he_needs_less_reach():
    near, far = spell("Flame Eruption"), spell("Lightning Bolt")
    assert [spell_worth.worth(near, 3, KNIGHTS, OURS, x) > 0 for x in (-7, 14, 20)] == [False, False, True]
    assert all(spell_worth.worth(far, 3, KNIGHTS, OURS, x) > 0 for x in (-7, 14))


def test_who_becomes_a_slave():
    assert [n for n in ("Communion Master", "Communion Slave", "Body Ethereal") if spell_worth.gives_himself_up(spell(n))] == ["Communion Slave"]


def test_one_gem_lifts_a_mage_by_one_level_and_never_by_more():
    storm = spell("Flame Storm")                                                                    # fire 5, and a gem for its own fatigue
    assert spell_worth.gem_bill(storm, {"fire": 5}) == {"fire": storm.gems}
    assert spell_worth.gem_bill(storm, {"fire": 4}) == {"fire": storm.gems + 1}
    assert spell_worth.gem_bill(storm, {"fire": 3}) is None and spell_worth.gem_bill(storm, {"air": 9}) is None


def test_a_script_pays_for_the_gem_that_lifts_him():
    bolt = spell("Lightning Bolt")                                                                  # air 2
    assert [len(spell_worth.script([bolt], {"air": 1}, {"air": n}, KNIGHTS, OURS, 14)) for n in (0, 1, 2)] == [0, 1, 2]
    assert len(spell_worth.script([bolt], {"air": 2}, {}, KNIGHTS, OURS, 14)) == spell_worth.STEPS


def test_there_are_no_holy_gems():
    assert spell_worth.gem_bill(next(s for s in game_tables.spells() if s.name == "Smite" and "holy" in s.needs), {"holy": 2}) is None
