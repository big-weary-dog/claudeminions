"""What a fort draws from the lands beside it."""
from types import SimpleNamespace

from claudeminions.bot.questions import land_production


def land(resources=100, fort=0, holder=None):
    return SimpleNamespace(resources=resources, fort=fort, fort_holder=holder, scales={}, unrest=0, population=5000)


def test_a_fort_draws_from_the_land_beside_it_and_not_from_a_fort():
    view = SimpleNamespace(links={1: [2, 3]}, reports={1: land(fort=1), 2: land(), 3: land(fort=1)})
    assert land_production.drawn(view, 1, 2) == 15 and land_production.drawn(view, 1, 3) == 0 and land_production.drawn(view, 2, 1) == 0
