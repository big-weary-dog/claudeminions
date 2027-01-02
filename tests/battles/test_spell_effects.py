"""What a spell does depends on whom it meets."""
import pytest

from claudeminions.battles import spell_effects
from claudeminions.dominions import game_tables

try:
    game_tables.kind(18)
except Exception:                                                                                   # noqa: BLE001
    pytest.skip("needs Dominions 6", allow_module_level=True)


def spell(name):
    return next(s for s in game_tables.spells() if s.name == name and s.school and not s.ritual)


def share(name, kind):
    s, k = spell(name), game_tables.kind(kind)
    strike = spell_effects.hits(s, k, next(iter(s.needs.values())))
    return strike.chance * strike.harm / k.endures


MILITIA, KNIGHT, LONGDEAD, IRON_MAN, LION, FIRE_ELEMENTAL = 18, 22, 191, 532, 2958, 3714


def test_the_tables_say_what_the_manual_prints():
    s = spell("Fireball")                                                       # F2: range 35, area 1, damage 16, armour piercing
    assert [spell_effects.at_level(n, 2) for n in (s.distance, s.area, s.amount)] == [35, 1, 16]
    assert spell_effects.PIERCES in s.marks and spell_effects.NEGATES not in s.marks
    assert spell_effects.at_level(spell("Blade Wind").shots, 3) == 50


def test_only_magic_hurts_the_golden_lion():
    assert spell("Blade Wind").marks >= {spell_effects.MUNDANE}
    assert share("Blade Wind", LION) * 152 < 0.3 and share("Frozen Heart", LION) * 152 > 8


def test_cold_and_fire_leave_alone_who_is_used_to_them():
    assert share("Cold Bolt", LONGDEAD) < 0.1 < share("Shock Wave", LONGDEAD)
    assert share("Fire Darts", FIRE_ELEMENTAL) == 0


def test_some_spells_are_for_magic_beings_alone():
    assert share("Arcane Bolt", KNIGHT) == 0 and share("Arcane Bolt", IRON_MAN) > 0.5


def test_what_negates_armour_kills_a_knight_like_a_militia_man():
    assert share("Lightning Bolt", KNIGHT) > 0.85 and share("Fire Darts", KNIGHT) < share("Fire Darts", MILITIA) / 2


def test_resistances_are_those_the_manual_prints():
    assert game_tables.kind(LONGDEAD).resists == {"fire": 0, "cold": 15, "shock": 0, "poison": 25, "acid": 0}
    assert game_tables.kind(82).resists["fire"] == 25                           # an Abysian burns those around him
