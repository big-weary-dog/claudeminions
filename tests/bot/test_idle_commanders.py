"""What people do whom nobody gave a job."""
from types import SimpleNamespace

import pytest

from claudeminions.bot.decisions import idle_commanders
from claudeminions.dominions import game_tables, order_codes


@pytest.fixture
def scout(monkeypatch):
    """Land 1 is ours, 2 and 3 beside it are not. Gives what a scout in *land* does who had *order* last month."""
    monkeypatch.setattr(game_tables, "kind", lambda k: SimpleNamespace(mage=False, stealthy=True, assassin=False, leads=0))

    def ask(land, order, wandered):
        c = SimpleNamespace(number=9, order=order, unit=SimpleNamespace(province=land, kind=1))
        f = SimpleNamespace(turn=10, commanders=[c], army=lambda c: [], why_not=lambda c, order: "cannot")
        return idle_commanders.household(SimpleNamespace(orders=f, mine={1}, near={1: [2, 3], 2: [1, 3], 3: [1, 2]}.get, silent=()), wandered)
    return ask


def test_a_scout_who_hid_last_month_moves_on(scout):
    assert scout(2, order_codes.HIDE, {"2": 5}) == [{"do": "sneak", "who": 9, "to": 3}]
    assert scout(1, order_codes.HIDE, {"2": 5}) == [{"do": "sneak", "who": 9, "to": 3}]


def test_a_scout_looks_around_for_a_month_first(scout):
    assert scout(2, order_codes.DEFEND, {"2": 9}) == [{"do": "hide", "who": 9}]


def test_other_orders_are_left_alone(scout):
    assert scout(2, order_codes.FORT, {}) == []


def test_who_hid_comes_out_to_lead_soldiers_who_cannot_hide(monkeypatch):
    """The game refuses such an order: "invalid host_order 2", three times out of three in a recorded game."""
    monkeypatch.setattr(game_tables, "kind", lambda k: SimpleNamespace(stealthy=k == 1))
    armies = {5: [1, 2], 6: [1, 1], 7: [], 8: [2]}                      # soldiers of type 2 are loud
    heads = [SimpleNamespace(number=n, order=order_codes.HIDE if n < 8 else order_codes.MOVE) for n in armies]
    f = SimpleNamespace(commanders=heads, army=lambda c: [SimpleNamespace(kind=k) for k in armies[c.number]])
    assert idle_commanders.come_out(SimpleNamespace(orders=f)) == [{"do": "defend", "who": 5}]
