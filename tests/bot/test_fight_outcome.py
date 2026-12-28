from types import SimpleNamespace as N

import pytest

from claudeminions.battles.quick_battle import Ground
from claudeminions.bot.questions import fight_outcome
from claudeminions.dominions.install import find_install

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


@pytest.mark.skipif(find_install() is None, reason="reads the installed game")
def test_a_counted_garrison_needs_no_new_report():
    view = N(reports={7: N(faith=None, strength=None, scouted=None, throne=False)}, holders={7: 0}, orders=N(nation=US), averages={7: 10}, unsure={7: 0.0},
             counted={7: {40: 10}}, leaders={7: 4})
    foe = fight_outcome.Foe.of(view, 7, 58, 0.5, 1.1)
    assert foe.units == 10 and foe.share == {40: 1}
    assert foe.line()[-1].count == 4
    view.counted, view.leaders = {}, {}
    foe = fight_outcome.Foe.of(view, 7, 58, 0.5, 1.1)
    assert foe.units == 58 and foe.line()[-1].count == fight_outcome.LEADERS
