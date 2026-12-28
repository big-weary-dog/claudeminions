from types import SimpleNamespace as N

import pytest

from claudeminions.battles.quick_battle import Ground
from claudeminions.bot.questions import fight_outcome

US, THEM, THIRD = 57, 61, 80


@pytest.mark.parametrize("holder, faith, strength, there", (
    (0, US, 3, Ground(False, 1)),
    (0, None, None, Ground(False, 0)),
    (0, THIRD, 2, Ground(False, -1)),
    (THEM, US, 1, Ground(True, 1)),
    (THEM, THEM, 4, Ground(True, -1, holders=True)),
    (THEM, THIRD, 4, Ground(True, -1)),
    (THEM, THEM, 0, Ground(True, 0)),
))
def test_whose_dominion_a_land_has(holder, faith, strength, there):
    view = N(reports={7: N(faith=faith, strength=strength)}, holders={7: holder}, orders=N(nation=US))
    assert fight_outcome.ground(view, 7) == there
