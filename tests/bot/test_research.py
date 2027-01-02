"""What the mages study: the school that brings most over two years, by what the mages we have make of it."""
from types import SimpleNamespace

import pytest

from claudeminions.bot.decisions import research
from claudeminions.dominions.order_file import SCHOOLS


@pytest.fixture
def ladders(monkeypatch):
    """Ladders of a staff that studies *pace* points a month, where *gold* says what each level of a school adds."""
    def make(pace, gold, known=None):
        known = dict.fromkeys(SCHOOLS, 0) | (known or {})
        staff = SimpleNamespace(pace=pace, worth=lambda k: sum(n for (school, level), n in gold.items() if k[school] >= level))
        monkeypatch.setattr(research, "Staff", lambda view: staff)
        monkeypatch.setattr(research, "useful", lambda view: [])
        return research.Ladders(SimpleNamespace(orders=SimpleNamespace(research=known)))
    return make


def test_a_deep_spell_counts_only_if_it_comes_in_time(ladders):
    far = {("Alteration", 9): 9000, ("Evocation", 3): 100}
    slow = ladders(200, far)
    assert slow.brings("Alteration") < slow.brings("Evocation")                 # only what it leaves time for afterwards
    fast = ladders(1500, far)
    assert fast.brings("Alteration") > fast.brings("Evocation")


def test_what_comes_on_the_way_and_afterwards_counts_too(ladders):
    alone = ladders(200, {("Alteration", 3): 100}).brings("Alteration")
    assert ladders(200, {("Alteration", 3): 100, ("Alteration", 2): 50}).brings("Alteration") > alone
    assert ladders(200, {("Alteration", 3): 100, ("Evocation", 1): 50}).brings("Alteration") > alone


def test_a_goal_that_is_no_spell_of_battle_counts_as_gold(ladders, monkeypatch):
    ladders(200, {})
    monkeypatch.setattr(research, "useful", lambda view: [research.Goal("Auspex", "Conjuration", 2, 240)])
    view = SimpleNamespace(orders=SimpleNamespace(research=dict.fromkeys(SCHOOLS, 0)))
    assert research.Ladders(view).brings("Conjuration") > 0
