"""What people do whom nobody gave a job."""
from types import SimpleNamespace

import pytest

from pforge.players import codes, gamedata
from pforge.players.brain import errands


@pytest.fixture
def scout(monkeypatch):
    """Land 1 is ours, 2 and 3 beside it are not. Gives what a scout in *land* does who had *order* last month."""
    monkeypatch.setattr(gamedata, "kind", lambda k: SimpleNamespace(mage=False, stealthy=True, assassin=False, leads=0))

    def ask(land, order, wandered):
        c = SimpleNamespace(number=9, order=order, unit=SimpleNamespace(province=land, kind=1))
        f = SimpleNamespace(turn=10, commanders=[c], army=lambda c: [], why_not=lambda c, order: "cannot")
        return errands.household(SimpleNamespace(orders=f, mine={1}, near={1: [2, 3], 2: [1, 3], 3: [1, 2]}.get, silent=()), wandered)
    return ask


def test_a_scout_who_hid_last_month_moves_on(scout):
    assert scout(2, codes.HIDE, {"2": 5}) == [{"do": "sneak", "who": 9, "to": 3}]
    assert scout(1, codes.HIDE, {"2": 5}) == [{"do": "sneak", "who": 9, "to": 3}]


def test_a_scout_looks_around_for_a_month_first(scout):
    assert scout(2, codes.DEFEND, {"2": 9}) == [{"do": "hide", "who": 9}]


def test_other_orders_are_left_alone(scout):
    assert scout(2, codes.FORT, {}) == []
