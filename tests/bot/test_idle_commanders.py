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
        c = SimpleNamespace(number=9, name="Tom", order=order, unit=SimpleNamespace(province=land, kind=1))
        f = SimpleNamespace(turn=10, nation=5, commanders=[c], army=lambda c: [], why_not=lambda c, order: "cannot")
        return idle_commanders.household(SimpleNamespace(orders=f, mine={1}, near={1: [2, 3], 2: [1, 3], 3: [1, 2]}.get, silent=(), gods={}), wandered)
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


@pytest.mark.parametrize("health, order, does", [(-1, order_codes.DEFEND, ["call god"]), (-1, order_codes.RESEARCH, ["call god"]), (-1, order_codes.PREACH, ["call god"]),
                                                 (98, order_codes.DEFEND, ["research"]), (98, order_codes.CALL_GOD, ["research"]), (98, order_codes.PREACH, [])])
def test_priests_call_a_dead_god_but_not_a_sleeping_one(monkeypatch, health, order, does):
    """Both stand in no land, but only the dead one has no health. A mage who is a priest leaves his books for it, and goes back to them."""
    monkeypatch.setattr(game_tables, "kind", lambda k: SimpleNamespace(mage=True, stealthy=False, assassin=False, leads=0))
    god = SimpleNamespace(number=1, name="Leo", order=order_codes.MOVE, unit=SimpleNamespace(province=-7, kind=1, health=health))
    priest = SimpleNamespace(number=2, name="Tom", order=order, unit=SimpleNamespace(province=1, kind=1, health=10))
    f = SimpleNamespace(turn=10, nation=5, commanders=[god, priest], army=lambda c: [], why_not=lambda c, order: "")
    view = SimpleNamespace(orders=f, mine={1}, near={1: [2]}.get, silent=(), gods={5: "Leo"})
    assert [a["do"] for a in idle_commanders.household(view, {})] == does


@pytest.mark.parametrize("order, goes", [(order_codes.DEFEND, True), (order_codes.PREACH, True), (order_codes.FORT, False)])
def test_a_mage_without_a_laboratory_walks_to_one_even_if_he_preached_and_soldiers_stand_there(monkeypatch, order, goes):
    """Mages who are priests preached for years in lands without a laboratory, and nobody left a land in which soldiers stood."""
    monkeypatch.setattr(game_tables, "kind", lambda k: SimpleNamespace(mage=k == 1, stealthy=False, assassin=False, leads=0))
    monkeypatch.setattr(idle_commanders.fighting_god, "awake", lambda v: None)
    monkeypatch.setattr(idle_commanders, "household", lambda v, wandered: [])
    monkeypatch.setattr(idle_commanders.assign_leaders, "walk", lambda m: None)
    monkeypatch.setattr(idle_commanders.magic, "hand_out", lambda m: None)
    monkeypatch.setattr(idle_commanders, "Range", lambda m: SimpleNamespace(paths=lambda to, who: {3: (2, 2)}))
    mage, captain = (SimpleNamespace(number=n, order=order, unit=SimpleNamespace(province=3, kind=n, health=10)) for n in (1, 2))
    f = SimpleNamespace(turn=20, commanders=[mage, captain], army=lambda c: [SimpleNamespace(kind=2)] if c is captain else [], levels=lambda c: {})
    lands = {1: SimpleNamespace(lab=True), 2: SimpleNamespace(lab=False), 3: SimpleNamespace(lab=False)}
    done = []
    idle_commanders.errands(SimpleNamespace(f=f, view=SimpleNamespace(orders=f, mine={1, 2, 3}, reports=lands, home=1), memory={}, moved=set(), do=lambda a, quiet: done.append(a)))
    assert done == ([{"do": "move", "who": 1, "to": 2}] if goes else [])
