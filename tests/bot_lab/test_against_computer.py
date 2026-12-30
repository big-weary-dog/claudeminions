"""Two games against the computer from one kept month, in the real game."""
from pathlib import Path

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
