"""How much food there is, who needs how much, and who goes elsewhere for it."""
from types import SimpleNamespace

import pytest

from claudeminions.bot.decisions import feeding
from claudeminions.bot.questions import food
from claudeminions.dominions import game_tables, order_codes

MILITIA, LONGDEAD = 18, 186
FLAT = {"death": 0, "cold": 0}


def test_people_feed_soldiers_and_growth_and_climate_change_how_many():
    """The land of the manual's example. Its own sums take 20% for a step of growth, its table and the game's news 10%."""
    assert food.grown(21_000, FLAT) == 600
    assert food.grown(21_000, {"death": -1, "cold": -3}) == pytest.approx(600 * 1.1 * 0.7)


def test_the_dead_eat_nothing():
    assert food.eats(MILITIA) == 1 and food.eats(LONGDEAD) == 0


class Row:
    """Lands 1 to 4 in a row, all ours. Each of these captains needs 10 and stands in land 1 or goes there."""

    def __init__(self, monkeypatch, room, *starts):
        self.view = SimpleNamespace(mine=set(room), near=lambda n: [x for x in (n - 1, n + 1) if x in room])
        self.idle = [SimpleNamespace(number=i, target=1, order=order_codes.MOVE if start != 1 else 0, unit=SimpleNamespace(province=start)) for i, start in enumerate(starts)]
        monkeypatch.setattr(food, "supplies", lambda v: dict(room))
        monkeypatch.setattr(food, "hunger", lambda v: {1: 10 * len(starts)})
        monkeypatch.setattr(food, "company", lambda v, c: c)
        monkeypatch.setattr(food, "needs", lambda v, c: 10)
        monkeypatch.setattr(feeding, "Range", lambda m: SimpleNamespace(near=lambda team: self.view.near(team[0].unit.province)))

    def all(self, team, do, to=0):
        for c in team:
            c.order, c.target = (order_codes.MOVE, to) if do == "move" else (0, 0)

    def ends(self):
        feeding.spread(self, self.idle)
        return sorted(feeding.goal(c) for c in self.idle)


def test_only_as_many_leave_as_it_takes_and_to_the_nearest_land_with_room(monkeypatch):
    assert Row(monkeypatch, {1: 20, 2: 10, 3: 100}, 1, 1, 2, 2).ends() == [1, 1, 2, 3]


def test_nobody_leaves_a_land_that_feeds_them_or_for_one_that_does_not(monkeypatch):
    assert Row(monkeypatch, {1: 30, 2: 100}, 1, 1, 1).ends() == [1, 1, 1]
    assert Row(monkeypatch, {1: 10, 2: 5}, 1, 1).ends() == [1, 1]
