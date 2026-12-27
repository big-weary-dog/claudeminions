"""The morale M that the game's log printed for staged squads."""
import pytest

from claudeminions.battles.squad_morale import alone, morale
from claudeminions.dominions import game_tables

try:
    game_tables.kind(18)
except Exception:                                                                                   # noqa: BLE001
    pytest.skip("needs Dominions 6", allow_module_level=True)

HEAVY, MILITIA, KNIGHT, RUNNER, ROYAL_GUARD = 40, 30, 22, 173, 134
MOOSE_RIDER, BARBARIAN, HORSE_TRIBE_CAVALRY = 1085, 139, 137
COMMANDER, LIZARD_LORD, TASKMASTER = 34, 162, 169                                                   # they lead 50, 100 and 50


@pytest.mark.parametrize("men, leader, squads, more, logged", [
    ({HEAVY: 16}, COMMANDER, 2, {}, 10),
    ({HEAVY: 16}, COMMANDER, 3, {}, 9),
    ({HEAVY: 16}, LIZARD_LORD, 2, {}, 11),
    ({HEAVY: 16}, LIZARD_LORD, 4, {}, 10),
    ({HEAVY: 16}, COMMANDER, 2, {"formation": "skirmish"}, 9),
    ({HEAVY: 16}, COMMANDER, 2, {"ground": 1}, 11),
    ({MILITIA: 16}, LIZARD_LORD, 2, {"ground": 1}, 10),
    ({KNIGHT: 10}, COMMANDER, 2, {}, 12),                                                           # 13, on horses with 11
    ({MOOSE_RIDER: 10, HEAVY: 10}, LIZARD_LORD, 2, {}, 9),                                          # 7 and 7 on one moose with 9
    ({BARBARIAN: 22}, COMMANDER, 1, {"garrison": True, "ground": 1}, 10),
    ({HORSE_TRIBE_CAVALRY: 22}, COMMANDER, 1, {"garrison": True, "ground": 1}, 10),
    ({RUNNER: 16}, COMMANDER, 2, {}, 8),
    ({RUNNER: 16}, TASKMASTER, 2, {}, 10),                                                          # slaves
    ({HEAVY: 16}, TASKMASTER, 2, {}, 10),                                                           # nobody's slaves
])
def test_a_squad_has_the_morale_in_the_games_log(men, leader, squads, more, logged):
    assert morale(men, leader, squads, **more) == logged


def test_a_bodyguard_is_braver_only_while_he_guards():
    assert morale({ROYAL_GUARD: 10}, COMMANDER, guarding=True) > morale({ROYAL_GUARD: 10}, COMMANDER)


@pytest.mark.parametrize("commander, logged", [
    (LIZARD_LORD, 13),
    (1335, 15),                                                                                     # a Gandharva, who carries a standard
    (46, 11),                                                                                       # on a horse with 7
    (2661, 30),                                                                                     # a Mallqui on four bearers with 6
])
def test_a_commander_has_the_morale_of_his_type_alone(commander, logged):
    assert alone(commander) == logged
