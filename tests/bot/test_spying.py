"""Scouts far from home."""
from types import SimpleNamespace

import pytest

from claudeminions.bot.decisions import spying
from claudeminions.dominions import game_tables

ROW = {n: [x for x in (n - 1, n + 1) if 0 < x < 9] for n in range(1, 9)}         # eight lands in a row, 1 is ours


@pytest.fixture
def month(monkeypatch):
    monkeypatch.setattr(game_tables, "kind", lambda k: SimpleNamespace(mage=False, stealthy=True, assassin=False, leads=0))

    def make(at, holders=(), seen=(), memory=None):
        scouts = [SimpleNamespace(number=i, unit=SimpleNamespace(province=p, kind=1)) for i, p in enumerate(at)]
        reports = {n: SimpleNamespace(scouted=n in seen) for n in ROW}
        view = SimpleNamespace(mine={1}, near=lambda n: ROW.get(n, []), links=ROW, holders=dict(holders), reports=reports)
        m = SimpleNamespace(view=view, f=SimpleNamespace(turn=20, nation=60, commanders=scouts, army=lambda c: []), moved=set(), memory=memory if memory is not None else {}, orders=[], spies=None)
        m.do = lambda a, quiet=False: m.orders.append((a["who"], a["to"])) or True
        return m
    return make


def test_two_scouts_do_not_go_the_same_way_for_nothing(month):
    m = month([4, 4])
    spying.far(m)
    assert sorted(to for _, to in m.orders) == [3, 5]


def test_what_was_just_seen_is_left_for_what_was_not(month):
    m = month([4], memory={"looked": {"3": 19, "5": 19, "6": 19}})
    spying.far(m)
    assert m.orders == [(0, 5)]                             # through 5 and 6 to land 7


def test_a_scout_lost_between_the_worlds_stays_where_he_is(month):
    m = month([-7])
    spying.far(m)
    assert m.orders == []
