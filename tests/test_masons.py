"""Who raises a fort stays until it stands, and a fort that nobody works on gets somebody."""
from types import SimpleNamespace

import pytest

from pforge.players import brief, codes, gamedata
from pforge.players.ask import buildings, captains
from pforge.players.brain import building, leading
from pforge.players.brain.month import Month

LINKS = {1: [2], 2: [1, 3], 3: [2]}


def commander(number, land, order=codes.DEFEND):
    return SimpleNamespace(number=number, name=f"c{number}", order=order, unit=SimpleNamespace(province=land, kind=1))


@pytest.fixture
def month(monkeypatch):
    """Three lands in a row, a fort in the first and another begun in the third. All the forts that are wanted."""
    monkeypatch.setattr(gamedata, "kind", lambda k: SimpleNamespace(mage=False, stealthy=False, leads=40))
    monkeypatch.setattr(building, "forts_wanted", lambda *a: 2)
    monkeypatch.setattr(buildings, "lab_sites", lambda view: [])
    land = lambda fort, building: SimpleNamespace(fort=fort, building=building, lab=True)                      # noqa: E731
    f = SimpleNamespace(nation=5, turn=12, gold=300, commanders=[], army=lambda c: [], levels=lambda c: {})
    view = SimpleNamespace(mine=[1, 2, 3], home=1, gods={}, orders=f, reports={1: land(1, 0), 2: land(0, 0), 3: land(0, 1)},
                           paths=lambda to: {p: (abs(p - to), p + (to > p) - (to < p)) for p in LINKS})

    def people(*them):
        f.commanders = list(them)
        out = Month(view)
        out.do = lambda *actions, quiet=False: not out.given.extend(actions)
        return out
    return people


def test_nobody_else_is_sent_while_the_builder_is_at_work(month):
    now = month(commander(7, 3, codes.FORT), commander(8, 1))
    building.BUILD(now)
    assert building.mason(now) == 0 and now.given == []


def test_an_abandoned_fort_gets_a_new_builder(month):
    building.BUILD(now := month(commander(7, 1), commander(8, 1)))
    assert [(a["do"], a["to"]) for a in now.given] == [("move", 2)]


def test_the_work_goes_on_without_paying_again(month):
    building.BUILD(now := month(commander(7, 3), commander(8, 3)))
    assert [a["do"] for a in now.given] == ["build fort"]


def test_a_builder_is_given_no_soldiers(month, monkeypatch):
    monkeypatch.setattr(brief, "idle_troops", lambda view, n: [1] * 20)
    monkeypatch.setattr(gamedata, "kind", lambda k: SimpleNamespace(mage=False, leads=40))
    now = month(commander(7, 3, codes.FORT))
    monkeypatch.setattr(building, "mason", lambda m: 0)
    leading.LEAD(now).fill()
    assert now.given == []
    assert [a["who"] for a in leading.muster(now.view)] == [7]
