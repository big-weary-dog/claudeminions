"""A fort away from the capital hires mages and nobody else, where mages are on offer."""
from types import SimpleNamespace

import pytest

from claudeminions.bot.decisions import hire_commanders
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
    m = SimpleNamespace(f=SimpleNamespace(turn=9), view=view, temper=None, memory={}, priest=False, builder=False, local_scouts=True)
    assert [who for who, _ in hire_commanders.wanted(m, n, can)] == expected
