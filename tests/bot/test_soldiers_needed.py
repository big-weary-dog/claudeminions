"""Soldiers are for foes whom our armies can get at."""
from collections import Counter
from types import SimpleNamespace

import pytest

from claudeminions.bot.decisions import raise_soldiers
from claudeminions.bot.questions import soldiers_needed


@pytest.fixture
def view(monkeypatch):
    """Lands 1 and 2 are ours, the fort in 2 is still held by others. 3 can be walked into, 4 cannot."""
    land = lambda fort, by: SimpleNamespace(fort=fort, fort_holder=by)                      # noqa: E731
    monkeypatch.setattr(soldiers_needed.fight_outcome.Foe, "of", lambda v, n, *dials: SimpleNamespace(might={2: 300, 3: 100, 4: 9999}[n]))
    monkeypatch.setattr(soldiers_needed.unit_strength, "worth", lambda k: 10)
    monkeypatch.setattr(soldiers_needed.army_future, "force", lambda v: Counter({7: v.men}))
    return SimpleNamespace(mine={1, 2}, near=lambda n: [1, 2, 3], reports={1: land(1, 5), 2: land(1, 6)}, orders=SimpleNamespace(nation=5), men=20)


DIALS = SimpleNamespace(unknown=30, glance=0, mage_fear=1)


def test_foes_are_those_next_door_and_in_forts_on_our_land(view):
    assert soldiers_needed.foes(view, DIALS) == {2: 300, 3: 100}


def test_nothing_lacks_when_we_are_strong_enough_for_all_of_them(view):
    assert soldiers_needed.lacking(view, DIALS) == pytest.approx((2 * 400 - 200) / soldiers_needed.unit_strength.WORTH_OF_GOLD)
    view.men = 80
    assert soldiers_needed.lacking(view, DIALS) == 0


def test_the_first_year_and_the_usual_version_spend_all(monkeypatch):
    monkeypatch.setattr(raise_soldiers.soldiers_needed, "lacking", lambda v, d: 40.4)
    m = lambda turn: SimpleNamespace(f=SimpleNamespace(gold=900, turn=turn), saving=100, view=None, dials=None)     # noqa: E731
    assert [raise_soldiers.for_foes(m(t)) for t in (12, 13)] == [800, 40] and raise_soldiers.all_gold(m(30)) == 800
