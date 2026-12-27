"""Soldiers sorted by how fast they march."""
from collections import Counter
from types import SimpleNamespace

import pytest

from claudeminions.bot.decisions import march_groups
from claudeminions.dominions import game_tables

FLIER, WALKER, CAPTAIN, HAWK = 1, 2, 11, 12                 # made up: a hawk is a captain who flies
FAR = {FLIER: 10, WALKER: 3, CAPTAIN: 3, HAWK: 10}


@pytest.fixture(autouse=True)
def tame(monkeypatch):
    monkeypatch.setattr(game_tables, "gold", lambda k: 10)
    monkeypatch.setattr(march_groups, "room", lambda c: 40)


def lands(leader, kinds):
    return min(FAR[k] for k in (leader, *kinds))


def head(number, kind):
    return SimpleNamespace(number=number, unit=SimpleNamespace(kind=kind))


def sort(heads, armies, idle, power=0.33, how_far=lands):
    armies = {c.number: Counter(armies.get(c.number, {})) for c in heads}
    after = {n: Counter(men) for n, men in armies.items()}
    out = march_groups.sort_out(heads, armies, Counter(idle), how_far, power)
    for a in out or []:
        if a["do"] == "dismiss":
            after[a["who"]] = Counter()
        else:
            after[a["who"]] += Counter({int(k): n for k, n in a["troops"].items()})
    everybody = sum(armies.values(), Counter(idle))
    assert not sum(after.values(), Counter()) - everybody and all(men.total() <= 40 for men in after.values())
    return None if out is None else after


BOTH = [head(1, HAWK), head(2, CAPTAIN)]


def test_fliers_go_with_the_flier_and_walkers_with_the_walker():
    mixed = {1: {FLIER: 10, WALKER: 5}, 2: {FLIER: 5, WALKER: 10}}
    assert sort(BOTH, mixed, {}) == {1: {FLIER: 15}, 2: {WALKER: 15}}


def test_one_walker_is_left_behind_but_not_half_the_army():
    assert sort(BOTH[:1], {1: {FLIER: 20, WALKER: 1}}, {}) == {1: {FLIER: 20}}
    assert sort(BOTH[:1], {1: {FLIER: 10, WALKER: 10}}, {}) is None


def test_recruits_who_would_hold_an_army_up_stay_until_somebody_slow_comes():
    assert sort(BOTH[:1], {1: {FLIER: 20}}, {WALKER: 2}) == {1: {FLIER: 20}}


def test_nothing_changes_where_nobody_is_faster_or_speed_does_not_count():
    mixed = {1: {FLIER: 10, WALKER: 5}, 2: {FLIER: 5, WALKER: 10}}
    assert sort(BOTH, mixed, {}, power=0) is None
    assert sort(BOTH, mixed, {}, how_far=lambda leader, kinds: 5) is None


def test_who_is_sorted_already_stays_put():
    assert sort(BOTH, {1: {FLIER: 15}, 2: {WALKER: 15}}, {}) is None
