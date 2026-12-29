"""Flyers leave the soldiers behind who walk, if the month is worth more for it."""
from types import SimpleNamespace

import pytest

from claudeminions.bot.decisions import merge_armies, split_armies
from claudeminions.bot.decisions.month import Month
from claudeminions.bot.decisions.temperament import STEWARD
from claudeminions.bot.questions import travel
from claudeminions.dominions import game_tables, order_codes
from claudeminions.dominions.install import find_install

pytestmark = pytest.mark.skipif(find_install() is None, reason="reads the installed game")

COMMANDER, SPEAR, FLYER = 34, 28, 29


@pytest.fixture
def month(monkeypatch):
    """A month with these captains in land 1, as {number: (whether he flies, flyers, walkers)}. A captain who flies is of type 35."""
    monkeypatch.setattr(travel, "flies", lambda kind: kind in (FLYER, 35))

    def make(captains):
        people = [SimpleNamespace(number=n, name=f"c{n}", order=order_codes.DEFEND, target=0, unit=SimpleNamespace(kind=35 if flies else COMMANDER, province=1, number=100 + n))
                  for n, (flies, _, _) in captains.items()]
        men = {n: [SimpleNamespace(kind=k, rider=0) for k in [FLYER] * fly + [SPEAR] * walk] for n, (_, fly, walk) in captains.items()}
        f = SimpleNamespace(turn=8, nation=52, gold=500, commanders=people, army=lambda c: men[c.number], units={})
        m = Month(SimpleNamespace(orders=f, mine={1}, gods={}, home=1), STEWARD)
        m.do = lambda *actions, quiet=False: m.given.extend(actions)
        return m
    return make


def test_only_an_army_of_both_sorts_can_part(month):
    assert split_armies.splits(month({1: (True, 5, 0), 2: (False, 0, 5)})) == []
    assert split_armies.splits(month({1: (True, 5, 3)})) == [(1, ((SPEAR, 3),), 0)]


@pytest.mark.parametrize("other, taker", [((False, 0, 4), 2), ((False, 0, 0), 2), ((True, 6, 0), 0), ((False, 0, game_tables.kind(COMMANDER).leads - 2 if find_install() else 0), 0)])
def test_who_takes_the_walkers_is_not_slowed_and_has_room(month, other, taker):
    found = {s.captain: s.taker for s in split_armies.splits(month({1: (True, 5, 3), 2: other}))}
    assert found[1] == taker


@pytest.mark.parametrize("gain, parted", [(50, True), (0, False), (-50, False)])
def test_it_is_weighed(month, monkeypatch, gain, parted):
    def month_worth(m, change):
        trial = month({1: (True, 5, 3)})
        change(trial)
        return 100 + gain * bool(trial.given)
    monkeypatch.setattr(merge_armies, "month_worth", month_worth)
    m = month({1: (True, 5, 3)})
    split_armies.split(m)
    assert bool(m.splits) == bool(m.given) == parted
    if parted:
        assert [a["do"] for a in m.given] == ["dismiss", "gather"] and m.given[1]["troops"] == {str(FLYER): 5}
