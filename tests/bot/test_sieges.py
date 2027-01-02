"""What an army does before a rival's fort, and who is called to help."""
from collections import Counter
from types import SimpleNamespace

import pytest

from claudeminions.bot.decisions import army_moves, learn_from_battles, march_range, sieges
from claudeminions.bot.decisions.temperament import STEWARD
from claudeminions.bot.questions import unit_strength

HEAVY = 67


@pytest.mark.parametrize("before_a_fort, walls, strength, order", [
    (True, 5, 5000, "defend"), (True, 0, 5000, "storm"), (True, 0, 100, "defend"), (False, 0, 5000, None)])
def test_an_army_before_a_fort_stays_there_and_storms_only_a_breached_one(monkeypatch, before_a_fort, walls, strength, order):
    monkeypatch.setattr(army_moves, "arrange", lambda m, c, men: None)
    monkeypatch.setattr(unit_strength, "army", lambda view, team: strength)
    monkeypatch.setattr(sieges, "hopeless", lambda m, land: False)
    orders = SimpleNamespace(turn=30, army=lambda c: [1], besieges=lambda land: before_a_fort, why_not=lambda c, what: "the walls still stand" if walls else "")
    given = []
    m = SimpleNamespace(casters=None, f=orders, view=SimpleNamespace(news=()), chance=lambda share: False, all=lambda team, what: given.append(what), memory={})
    team = [SimpleNamespace(unit=SimpleNamespace(province=3))]
    assert sieges.at_once(m, team) == before_a_fort                 # whoever is not besieging is free for the plan
    assert given == ([order] if order else [])


@pytest.fixture
def siege(monkeypatch):
    """What an army of so many heavy foot does before a palisade: whether it besieges, and its order."""
    monkeypatch.setattr(army_moves, "arrange", lambda m, c, men: None)
    monkeypatch.setattr(unit_strength, "army", lambda view, team: 5000)

    def ask(men, news=(), breached=False):
        units = {n: SimpleNamespace(kind=67, province=3 if n < men else 4, owner=5) for n in range(200)}          # the others are elsewhere
        orders = SimpleNamespace(turn=30, nation=5, units=units, army=lambda c: [1], besieges=lambda land: True, facts=lambda land: {"fort": 1},
                                 why_not=lambda c, what: "" if breached else "the walls still stand")
        given = []
        m = SimpleNamespace(casters=None, f=orders, view=SimpleNamespace(news=news), chance=lambda share: False, all=lambda team, what: given.append(what), memory={})
        return sieges.at_once(m, [SimpleNamespace(unit=SimpleNamespace(province=3))]), given
    return ask


def test_an_army_too_weak_for_the_fort_alone_leaves_the_siege(siege):
    assert siege(10) == (False, []) and siege(40) == (True, ["defend"])
    assert siege(10, breached=True) == (True, ["storm"])                    # but not once the walls are down


def test_an_army_that_the_game_calls_too_small_leaves_the_siege_that_month(siege):
    news = lambda land: [SimpleNamespace(province=land, text="The fortification in Ulm is unharmed, we need more men to breach it.")]        # noqa: E731
    assert siege(40, news(3)) == (False, []) and siege(40, news(4)) == (True, ["defend"])


class Field:
    """Lands 1, 2, 3 and so on in a row, all ours, and a rival's palisade in land 1. An army for each (land, how many heavy foot)."""

    def __init__(self, *armies, breached=True, inside=None):
        self.armies = {n: [HEAVY] * men for n, (_, men) in enumerate(armies)}
        self.teams = [[SimpleNamespace(number=n, unit=SimpleNamespace(province=land, number=n))] for n, (land, _) in enumerate(armies)]
        self.f = SimpleNamespace(turn=0, nation=5, besieges=lambda land: land == 1, facts=lambda land: {"fort": 1}, units={
            (n, i): SimpleNamespace(kind=HEAVY, province=land, owner=5) for n, (land, men) in enumerate(armies) for i in range(men)},
            army=lambda c: [SimpleNamespace(kind=k, number=1000) for k in self.armies[c.number]], why_not=lambda c, what: "" if breached else "walls")
        self.temper = STEWARD
        self.view, self.casters, self.short, self.orders = SimpleNamespace(news=()), None, {}, {}
        self.memory = {"looked inside": {"1": 0}, "inside": {"1": inside or {}}}

    def all(self, team, order, to=0):
        self.orders |= {c.number: (order, to) if to else order for c in team}

    def month(self):
        left = [t for t in self.teams if not sieges.by_odds(self, t)]
        return self.orders, [t[0].number for t in sieges.reinforce(self, left)]


@pytest.fixture(autouse=True)
def in_a_row(monkeypatch):
    monkeypatch.setattr(march_range, "Range", None)
    monkeypatch.setattr(sieges, "Range", lambda m: SimpleNamespace(paths=lambda goal, team: {n: (n - goal, n - 1) for n in range(goal, 9)}))
    monkeypatch.setattr(army_moves, "arrange", lambda m, c, men: None)


def test_enough_men_storm_and_nobody_is_called():
    assert Field((1, 240), (2, 50)).month() == ({0: "storm"}, [1])
    assert Field((1, 240), (2, 50), breached=False).month() == ({0: "defend"}, [1])


def test_too_few_wait_for_the_nearest_who_suffice():
    assert Field((1, 30), (4, 220), (2, 220), (5, 220)).month() == ({0: "defend", 2: ("move", 1)}, [1, 3])


def test_who_beat_us_off_there_counts():
    assert Field((1, 240), (2, 400), inside={str(HEAVY): 100}).month() == ({0: "defend", 1: ("move", 1)}, [])


def test_nobody_is_called_in_vain():
    assert Field((1, 20), (2, 5), inside={str(HEAVY): 500}).month()[1] == [1]
    assert Field((1, 30), (6, 200)).month() == ({0: "defend"}, [1])         # too far


def test_a_siege_that_can_never_breach_the_walls_is_kept_only_if_help_comes():
    assert Field((1, 5), (3, 5), breached=False).month() == ({}, [0, 1])
    assert Field((1, 5), (3, 300), breached=False).month() == ({0: "defend", 1: ("move", 2)}, [])


def test_a_rival_who_beats_us_off_is_remembered_until_we_win_there():
    units = [SimpleNamespace(kind=HEAVY, owner=9, number=n) for n in range(5)] + [SimpleNamespace(kind=HEAVY, owner=5, number=n) for n in range(5, 9)]
    battle = lambda winner: SimpleNamespace(province=1, sides=(5, 9), attacker=5, defender=9, winner=winner, certain=True, units=units, leaders=[],        # noqa: E731
                                            rounds=[SimpleNamespace(deaths=[(0, 1), (0, 6)], health={"defender": 40})])
    memory = {}
    learn_from_battles.learn(memory, STEWARD, 5, [battle(9)])
    assert "inside" not in memory or not memory["inside"]                    # a battle before the walls shows nobody inside
    memory["storming"] = {"1": 7}
    learn_from_battles.learn(memory, STEWARD, 5, [battle(9)])
    assert memory["inside"] == {"1": {str(HEAVY): 4}} and memory["looked inside"] == {"1": 7}
    memory["storming"] = {"1": 8}
    learn_from_battles.learn(memory, STEWARD, 5, [battle(5)])
    assert memory["inside"] == {}
