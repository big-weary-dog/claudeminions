"""A battle as a film."""
from types import SimpleNamespace

import pytest

from claudeminions.battles.battle_film import _Film
from claudeminions.battles.battle_log import LEFT, RIGHT
from claudeminions.dominions import game_tables

try:
    JOTUNHEIM = game_tables.nation(80).name
except Exception:                                                                                   # noqa: BLE001
    pytest.skip("needs Dominions 6", allow_module_level=True)


@pytest.mark.parametrize("stranger", [None, 0, 1, 4])
def test_monsters_who_belong_to_no_nation_can_fight_and_run(stranger):
    """Monsters of a random event come as nation 1, which is in no table."""
    film = SimpleNamespace(b=SimpleNamespace(attacker=stranger, defender=80, winner=80))
    assert _Film._routed(film, JOTUNHEIM) == RIGHT
    assert _Film._routed(film, "Special Monsters") == LEFT
