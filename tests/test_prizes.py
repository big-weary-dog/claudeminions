"""What the resources of a land beside a fort are worth: on a made-up realm with one fort and one kind of soldier."""
from types import SimpleNamespace

import pytest

from pforge.players import gamedata, matchup
from pforge.players.ask import hiring, means, strength
from pforge.players.brain import buying, prizes
from pforge.players.brain.month import Month
from pforge.players.brain.temper import STEWARD
from pforge.players.party import Means

MAN = 7                 # 10 gold, 10 resources, 1 recruitment point, strength 10


def land(resources=100, fort=0, holder=None):
    return SimpleNamespace(resources=resources, fort=fort, fort_holder=holder, scales={}, unrest=0, population=5000)


@pytest.fixture
def realm(monkeypatch):
    """A function that makes a month: our fort 1, with land 2 beside it, and land 3 that nobody has counted."""
    monkeypatch.setattr(gamedata, "kind", lambda k: SimpleNamespace(
        number=k, map_move=16, abilities={}, arms=10, points=1, holy=0, rides=0, crew=(), value=lambda x: 0))
    monkeypatch.setattr(matchup, "shoots", lambda k: False)
    monkeypatch.setattr(strength, "worth", lambda k: 10.0)
    monkeypatch.setattr(hiring, "hiring", lambda view, n: {"troops": {MAN: 10}, "commanders": {}})
    monkeypatch.setattr(buying, "prey", lambda m, n: {})
    monkeypatch.setattr(means, "income", lambda view: 1000)

    def month(arms=100, points=100):
        monkeypatch.setattr(means, "means", lambda view, n: Means(arms, points, 0))
        links = {1: [2, 3], 2: [1], 3: [1]}
        view = SimpleNamespace(mine={1}, home=1, links=links, near=links.get, reports={1: land(fort=2, holder=5), 2: land(), 3: land(None)},
                               orders=SimpleNamespace(turn=3, nation=5, commanders=[]))
        return Month(view, STEWARD, {"better": {"1": 1.0}})
    return month


def test_resources_are_worth_the_soldiers_they_add(realm):
    m = realm()                                             # 100 resources buy 10 men, the land's 30 more buy 3 more, for 30 gold
    assert prizes.levied_gold(m, 2) == pytest.approx(m.dials.months * 30)


def test_nothing_where_something_else_runs_out(realm):
    assert prizes.levied_gold(realm(points=10), 2) == 0                     # recruitment points
    assert prizes.levied_gold(realm(arms=10000), 2) == 0                    # gold: 600 of it, and resources for far more


def test_the_best_basket_beats_picking_one_by_one(monkeypatch):
    monkeypatch.setattr(gamedata, "kind", lambda k: SimpleNamespace(
        number=k, map_move=16, abilities={}, arms={1: 60, 2: 50}[k], points=1, holy=0, rides=0, crew=(), value=lambda x: 0))
    monkeypatch.setattr(matchup, "shoots", lambda k: False)
    monkeypatch.setattr(strength, "worth", {1: 13.0, 2: 10.0}.get)
    prices, have = {1: 1, 2: 1}, Means(100, 100, 0)                 # the better one leaves room for no second
    assert buying.raised(prices, 100, have) == {1: 1}
    assert buying.fullest([(prices, have, None)], 100) == ([{2: 2}], 20.0)


def test_a_first_month_without_income_still_counts_resources(realm, monkeypatch):
    m = realm()
    monkeypatch.setattr(means, "income", lambda view: 0)
    assert prizes.levied_gold(m, 2) > 0


def test_a_land_nobody_has_counted_is_taken_to_have_some(realm):
    m = realm()
    assert prizes.levied_gold(m, 3) == prizes.levied_gold(m, 2)


def test_each_land_is_worked_out_once_a_month(realm, monkeypatch):
    m, asked = realm(), []
    real = buying.fullest
    monkeypatch.setattr(buying, "fullest", lambda *given: asked.append(1) or real(*given))
    for _ in range(3):
        prizes.levied_gold(m, 2), prizes.levied_gold(m, 3)
    assert len(asked) == 3                                  # today, and each land


def test_a_fort_draws_from_the_land_beside_it_and_not_from_a_fort():
    view = SimpleNamespace(links={1: [2, 3]}, reports={1: land(fort=1), 2: land(), 3: land(fort=1)})
    assert means.drawn(view, 1, 2) == 15 and means.drawn(view, 1, 3) == 0 and means.drawn(view, 2, 1) == 0
