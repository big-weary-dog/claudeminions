import random

import pytest

from claudeminions.bot_lab import fights_to_learn_from as new
from claudeminions.bot_lab.army_drills import Army, Garrison
from claudeminions.bot_lab.real_armies import MADE, Attack

HEAVY_INFANTRY, MILITIA, CAPTAIN = 38, 30, 34


def attack(game, guards, nation=80):
    return Attack(f"{dict(a=30, b=31)[game]} {HEAVY_INFANTRY} box 14 0 attack/closest led by {CAPTAIN}", f"{CAPTAIN}: {MILITIA}x{guards}", 0.5, 0.5, MADE, "", True, 0, game, nation, 3, 7, True,
                  [(MILITIA, guards * 1.2, False), (CAPTAIN, 2, True)])


@pytest.mark.parametrize("drawn_by", [new.GARRISON, new.REPORT])
def test_an_army_meets_garrisons_of_other_games_at_all_chances(drawn_by):
    met = [attack(game, guards) for game, sizes in (("a", range(10, 90, 2)), ("b", range(11, 91, 2))) for guards in sizes]
    lot = new.draw(random.Random(1), met, 40, drawn_by, lambda a: (MILITIA,))
    assert len(lot) > 20 and {x.drawn_by for x in lot} == {drawn_by}
    assert not {(x.army, x.foe) for x in lot} & {(a.army, a.foe) for a in met}
    said = [new.says(Army.read("", x.army), next(a for a in met if a.foe == x.foe), drawn_by) for x in lot]
    assert min(said) < 0.35 and max(said) > 0.7
    assert all(Garrison.read(x.foe).troops for x in lot)
