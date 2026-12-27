"""The morale M that the game's log printed for staged squads."""
import pytest

from claudeminions.battles.squad_morale import morale
from claudeminions.dominions import game_tables

try:
    game_tables.kind(18)
except Exception:                                                                                   # noqa: BLE001
    pytest.skip("needs Dominions 6", allow_module_level=True)

HEAVY, MILITIA, KNIGHT, RUNNER, ROYAL_GUARD = 40, 30, 22, 173, 134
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
    ({RUNNER: 16}, COMMANDER, 2, {}, 8),
    ({RUNNER: 16}, TASKMASTER, 2, {}, 10),                                                          # slaves
    ({HEAVY: 16}, TASKMASTER, 2, {}, 10),                                                           # nobody's slaves
])
def test_a_squad_has_the_morale_in_the_games_log(men, leader, squads, more, logged):
    assert morale(men, leader, squads, **more) == logged


def test_a_bodyguard_is_braver_only_while_he_guards():
    assert morale({ROYAL_GUARD: 10}, COMMANDER, guarding=True) > morale({ROYAL_GUARD: 10}, COMMANDER)


def test_a_commander_gets_nothing_from_his_own_leadership():
    assert morale({LIZARD_LORD: 1}) == game_tables.kind(LIZARD_LORD).morale
