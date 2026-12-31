"""Games against the computer from one kept month, and what is counted in them."""
from pathlib import Path
from types import SimpleNamespace

import pytest

from claudeminions.bot_lab import against_computer
from claudeminions.dominions import fixed_dice

WORLD = Path(__file__).parents[2] / "out" / "mapnuke" / "nuke_a"


@pytest.mark.game
@pytest.mark.skipif(not WORLD.is_dir() or not fixed_dice.library(), reason="no map, or no fixed dice here")
def test_two_games_from_one_start_are_the_same_with_the_same_dice(tmp_path):
    start = tmp_path / "start"
    against_computer.play(WORLD, 60, 1, {}, months=3, leave=start)
    play = lambda luck: [{k: v for k, v in r.items() if k not in ("thought", "hosted")}                                       # noqa: E731
                         for r in against_computer.play(WORLD, 60, 1, {}, months=5, start=start, luck=luck)["rows"]]
    first = play("a")
    assert [r["month"] for r in first] == [4, 5] and play("a") == first


def test_the_log_calls_a_caster_by_name_and_kind():
    b = SimpleNamespace(province=7, attacker=57, defender=60, winner=57, full_health={"attacker": 10, "defender": 5},
                        rounds=[SimpleNamespace(spells=[("Fodla the Man-made Mage", "Howl"), ("Radan the Wolf Tribe Shaman", "Barkskin")])])
    assert against_computer._fight(b, 57, {"Fodla"})["cast"] == {"Howl": 1}


def test_a_rival_shut_in_his_last_fort_still_lives():
    assert not against_computer._beaten({"rivals": {"50": 0, "51": 0}, "their_forts": {"50": 1, "51": 0}})
    assert not against_computer._beaten({"rivals": {"50": 2}, "their_forts": {"50": 0}})
    assert against_computer._beaten({"rivals": {"50": 0, "51": 0}, "their_forts": {"50": 0}})
