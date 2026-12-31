"""A small army goes over to the captain beside it if the month is worth no less, and the captain it frees saves the price of another."""
from types import SimpleNamespace

import pytest

from claudeminions.bot.decisions import building, hire_commanders, merge_armies
from claudeminions.bot.decisions.march_range import Range
from claudeminions.bot.decisions.month import Month
from claudeminions.bot.decisions.temperament import STEWARD
from claudeminions.bot.questions import commander_skills
from claudeminions.dominions import game_tables, order_codes
from claudeminions.dominions.install import find_install

pytestmark = pytest.mark.skipif(find_install() is None, reason="reads the installed game")

COMMANDER, SPEAR = 34, 28


@pytest.fixture
def month(monkeypatch):
    """A month with these armies, as {commander: (land, soldiers)}. Lands 1 to 3 lie in a row and are ours, with a fort in 1."""
    monkeypatch.setattr(Range, "paths", lambda self, to, team: {n: (abs(n - to), n + (to > n) - (to < n)) for n in (1, 2, 3)})

    def make(armies, turn=8, gold=2000):
        people = [SimpleNamespace(number=n, name=f"c{n}", order=order_codes.DEFEND, target=0, unit=SimpleNamespace(kind=COMMANDER, province=land, number=100 + n))
                  for n, (land, _) in armies.items()]
        men = {n: [SimpleNamespace(kind=SPEAR, rider=0, number=1000 * n + i, province=land) for i in range(many)] for n, (land, many) in armies.items()}
        f = SimpleNamespace(turn=turn, nation=52, gold=gold, commanders=people, army=lambda c: men[c.number], provinces={n: SimpleNamespace(commanders=[], troops=[]) for n in (1, 2, 3)}, units={})
        view = SimpleNamespace(orders=f, mine={1, 2, 3}, gods={}, home=1, near=lambda n: [9], holders={}, reports={n: SimpleNamespace(fort=n == 1) for n in (1, 2, 3)})
        m = Month(view, STEWARD)

        def do(*actions, quiet=False):
            for a in actions:
                c = next(c for c in people if c.number == a["who"])
                if a["do"] == "move":
                    c.order, c.target = order_codes.MOVE, a["to"]
            m.given.extend(actions)
            return True
        m.do = do
        return m
    return make


def test_the_small_armies_of_a_land_go_to_its_strongest_captain(month):
    assert merge_armies.pairs(month({1: (2, 20), 2: (2, 6), 3: (2, 4), 4: (3, 5)})) == [(1, 3), (1, 2)]


def test_an_army_goes_over_whole_or_not_at_all(month):
    most = game_tables.kind(COMMANDER).leads
    assert merge_armies.pairs(month({1: (2, most - 8), 2: (2, 9), 3: (2, 8)})) == [(1, 3)]


def test_who_has_other_work_or_a_real_army_keeps_the_soldiers(month, monkeypatch):
    busy = month({1: (2, 20), 2: (2, 5), 3: (2, 5), 4: (2, 5)})
    busy.memory["mason"], busy.apart = 2, {3}
    busy.moved.add(4)
    assert merge_armies.pairs(busy) == []
    monkeypatch.setattr(merge_armies, "REMNANT", 5 * game_tables.gold(SPEAR))
    assert merge_armies.pairs(month({1: (2, 20), 2: (2, 5), 3: (2, 4)})) == [(1, 3)]


def test_the_prophet_keeps_his_army(month):
    m = month({1: (2, 20), 2: (2, 6), 3: (2, 4)})
    m.memory["prophet"] = 3
    assert merge_armies.pairs(m) == [(1, 2)]


@pytest.mark.parametrize("worth, merged", [
    ({(): 100, (2,): 100, (2, 3): 100}, {2, 3}),
    ({(): 100, (3,): 90, (2,): 100, (2, 3): 90}, {2}),
    ({(): 100, (3,): 90, (2,): 90, (2, 3): 90}, set())])
def test_it_is_weighed(month, monkeypatch, worth, merged):
    def month_worth(m, change):
        trial = month({1: (2, 20), 2: (2, 6), 3: (2, 4)})
        change(trial)
        return worth[tuple(sorted(a["who"] for a in trial.given if a["do"] == "dismiss"))]
    monkeypatch.setattr(merge_armies, "month_worth", month_worth)
    monkeypatch.setattr(building, "nearer_builder", lambda m, others: None)
    m = month({1: (2, 20), 2: (2, 6), 3: (2, 4)})
    merge_armies.merge(m)
    assert m.freed == merged == {a["who"] for a in m.given if a["do"] == "dismiss"}
    assert sum(sum(a["troops"].values()) for a in m.given if a["do"] == "gather") == sum({2: 6, 3: 4}[n] for n in merged)


@pytest.mark.parametrize("gold, builder", [(2000, 2), (50, 1)])
def test_a_freed_captain_nearer_the_site_becomes_the_builder(month, monkeypatch, gold, builder):
    monkeypatch.setattr(building, "fort_sites", lambda view, crowded=False: [3])
    monkeypatch.setattr(building, "forts", lambda view: [1, 9])
    monkeypatch.setattr(building, "unfinished", lambda view: [])
    m = month({1: (1, 0), 2: (3, 0)}, gold=gold)
    monkeypatch.setattr(building, "wants_first_fort", lambda m: True)
    m.memory["mason"] = 1
    building.nearer_builder(m, {2})
    assert m.memory["mason"] == builder                                                              # without the gold he is worth more as a captain


@pytest.mark.parametrize("land, freed, hired", [(2, {5}, False), (3, {5}, True), (2, set(), True)])
def test_a_freed_captain_next_door_saves_the_price_of_a_new_one(month, monkeypatch, land, freed, hired):
    monkeypatch.setattr(hire_commanders.assign_leaders, "waiting", lambda m, n: 20)
    monkeypatch.setattr(commander_skills, "leader", lambda view, n: (COMMANDER, 60))
    monkeypatch.setattr(commander_skills, "spies", lambda view: 99)
    monkeypatch.setattr(hire_commanders.hire_mages, "specialists", lambda m, n, can: [])
    m = month({5: (land, 0)})
    m.freed = freed
    for _ in range(2):                                                                               # a fort may have places for two
        assert bool(hire_commanders.wanted(m, 1, {})) == hired
    assert [(a["who"], a["to"]) for a in m.given] == ([] if hired else [(5, 1)])


@pytest.mark.parametrize("asked", [False, True])
def test_a_few_soldiers_get_a_captain_of_their_own_if_the_war_plan_wants_them(month, asked):
    m = month({})
    m.awaited = {1} if asked else set()
    assert hire_commanders.crowd(m, 1, m.dials.captain_for - 1) == asked
