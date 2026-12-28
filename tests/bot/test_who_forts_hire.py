"""A fort away from the capital hires mages and nobody else, where mages are on offer."""
from collections import Counter
from types import SimpleNamespace

import pytest

from claudeminions.bot.decisions import hire_commanders
from claudeminions.bot.questions import travel
from claudeminions.dominions import game_tables

MAGE, CAPTAIN, PRIEST = 1, 2, 3


@pytest.mark.parametrize("n, mine, can, expected", [
    (2, {1, 2}, {MAGE: 100, CAPTAIN: 50}, [MAGE]),
    (1, {1, 2}, {MAGE: 100, CAPTAIN: 50}, [CAPTAIN, PRIEST, MAGE]),                 # the capital, where many soldiers wait for a leader
    (2, {2}, {MAGE: 100, CAPTAIN: 50}, [CAPTAIN, PRIEST, MAGE]),                    # the capital is lost
    (2, {1, 2}, {CAPTAIN: 50}, [CAPTAIN, PRIEST, MAGE])])                           # no mages here
def test_new_forts_hire_only_mages(monkeypatch, n, mine, can, expected):
    monkeypatch.setattr(game_tables, "kind", lambda k: SimpleNamespace(mage=k == MAGE, stealthy=False, leads=40 * (k == CAPTAIN)))
    monkeypatch.setattr(hire_commanders.hire_mages, "specialists", lambda m, n, can: [(PRIEST, 40), (MAGE, 100)])
    monkeypatch.setattr(hire_commanders.assign_leaders, "waiting", lambda m, n: 30)
    monkeypatch.setattr(hire_commanders, "queued", lambda m, n: [])
    monkeypatch.setattr(hire_commanders, "few", lambda m: False)
    monkeypatch.setattr(hire_commanders, "crowd", lambda m, n, waiting: True)
    monkeypatch.setattr(hire_commanders, "freed_one_comes", lambda m, n, waiting: False)
    monkeypatch.setattr(hire_commanders.commander_skills, "leader", lambda view, n: (CAPTAIN, 50))
    view = SimpleNamespace(home=1, mine=mine, reports={1: SimpleNamespace(fort=1), 2: SimpleNamespace(fort=1)})
    m = SimpleNamespace(f=SimpleNamespace(turn=9), view=view, temper=None, memory={}, priest=0, builder=False, local_scouts=True)
    assert [who for who, _ in hire_commanders.wanted(m, n, can)] == expected


@pytest.mark.parametrize("can, reached, asked, left", [
    ({MAGE: 100, PRIEST: 40}, [1, 2, 5], [PRIEST], 0),
    ({MAGE: 100, PRIEST: 40}, [5], [], 5),          # cut off: another priest would wait at home as well
    ({MAGE: 100}, [1, 2, 5], [], 5)])               # nobody holy here: another fort may have somebody
def test_a_priest_for_the_temple_is_hired_where_he_can_get_there(monkeypatch, can, reached, asked, left):
    monkeypatch.setattr(game_tables, "kind", lambda k: SimpleNamespace(number=k, mage=k == MAGE, stealthy=False, sacred=k == PRIEST, leads=0))
    monkeypatch.setattr(travel, "pace", lambda kinds: Counter(kinds))
    monkeypatch.setattr(hire_commanders, "Range", lambda m: SimpleNamespace(walk=lambda goal, who: {n: (1, goal) for n in reached} if goal == 5 else {}))
    monkeypatch.setattr(hire_commanders.hire_mages, "specialists", lambda m, n, can: [])
    monkeypatch.setattr(hire_commanders.assign_leaders, "waiting", lambda m, n: 0)
    for name in ("queued", "few", "crowd"):
        monkeypatch.setattr(hire_commanders, name, lambda *a: False)
    view = SimpleNamespace(home=1, mine={1, 5}, reports={1: SimpleNamespace(fort=1), 5: SimpleNamespace(fort=0)})
    m = SimpleNamespace(f=SimpleNamespace(turn=9), view=view, temper=None, memory={}, priest=5, builder=False, local_scouts=True)
    assert [who for who, _ in hire_commanders.wanted(m, 1, can)] == asked and m.priest == left
