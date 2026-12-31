"""A fort away from the capital hires mages and nobody else, where mages are on offer."""
from types import SimpleNamespace

import pytest

from claudeminions.bot.decisions import hire_commanders, hire_mages
from claudeminions.dominions import game_tables
from claudeminions.dominions.install import find_install

MAGE, CAPTAIN, PRIEST = 1, 2, 3


@pytest.mark.parametrize("n, mine, can, expected", [
    (2, {1, 2}, {MAGE: 100, CAPTAIN: 50}, [MAGE]),
    (1, {1, 2}, {MAGE: 100, CAPTAIN: 50}, [CAPTAIN, PRIEST, MAGE]),                 # the capital, where many soldiers wait for a leader
    (2, {2}, {MAGE: 100, CAPTAIN: 50}, [CAPTAIN, PRIEST, MAGE]),                    # the capital is lost
    (2, {1, 2}, {CAPTAIN: 50}, [CAPTAIN, PRIEST, MAGE])])                           # no mages here
def test_new_forts_hire_only_mages(monkeypatch, n, mine, can, expected):
    monkeypatch.setattr(game_tables, "kind", lambda k: SimpleNamespace(mage=k == MAGE, stealthy=False, leads=40 * (k == CAPTAIN), levels={}))
    monkeypatch.setattr(hire_commanders.hire_mages, "specialists", lambda m, n, can: [(PRIEST, 40), (MAGE, 100)])
    monkeypatch.setattr(hire_commanders.assign_leaders, "waiting", lambda m, n: 30)
    monkeypatch.setattr(hire_commanders, "beats_soldiers", lambda m, price, skill: True)
    monkeypatch.setattr(hire_commanders.mage_strength, "skill", lambda m, levels: 0)
    monkeypatch.setattr(hire_commanders, "queued", lambda m, n: [])
    monkeypatch.setattr(hire_commanders, "few", lambda m: False)
    monkeypatch.setattr(hire_commanders, "crowd", lambda m, n, waiting: True)
    monkeypatch.setattr(hire_commanders, "freed_one_comes", lambda m, n, waiting: False)
    monkeypatch.setattr(hire_commanders.commander_skills, "leader", lambda view, n: (CAPTAIN, 50))
    view = SimpleNamespace(home=1, mine=mine, reports={1: SimpleNamespace(fort=1), 2: SimpleNamespace(fort=1)})
    m = SimpleNamespace(f=SimpleNamespace(turn=9), view=view, temper=None, memory={}, builder=False, local_scouts=True)
    assert [who for who, _ in hire_commanders.wanted(m, n, can)] == expected


@pytest.mark.skipif(find_install() is None, reason="reads the installed game")
@pytest.mark.parametrize("turn, cold, fort, crafter", [(1, 3, 1, True), (9, 3, 1, True), (10, 3, 1, False), (1, 1, 1, False), (1, 3, 0, False)])
def test_mages_who_add_resources_come_first_while_they_can_pay_in_the_first_year(monkeypatch, turn, cold, fort, crafter):
    """An Ice Crafter is a weak scholar for 65 gold, but in the cold he pays for the armour of our soldiers every month."""
    seraph, smith = 202, 1283
    monkeypatch.setattr(hire_mages.recruitable_units, "hiring", lambda view, n: {"commanders": {seraph: 175, smith: 65}, "troops": {}})
    view = SimpleNamespace(chill=lambda n: cold, reports={1: SimpleNamespace(fort=fort)}, orders=SimpleNamespace(turn=turn, nation=71, gold=2000))
    assert (hire_mages.mage(view, 1, 2000)[0] == smith) == crafter
