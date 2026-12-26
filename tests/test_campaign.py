"""Who goes where, with whom: chosen for what it gains all of us together."""
from collections import Counter
from types import SimpleNamespace

import pytest

from pforge.players import campaign, prudence, steward
from pforge.players.campaign import Party, Play
from pforge.players.dials import Dials

LINKS = {1: [2, 5], 2: [1, 3], 3: [2, 4], 4: [3], 5: [1]}          # 1, 2 and 3 in a row are ours; 4 and 5 are free


@pytest.fixture
def realm(monkeypatch):
    """Every soldier is worth one, costs 10 gold, and the odds are about what clash.py makes of plain infantry against *guards*."""
    guards = {4: 30, 5: 60}

    def targets(view, team, guard, start, dials, more=Counter()):
        men = sum(c.men for c in team) + sum(more.values())
        return [steward.Target(n, guards[n], 0.7 * (men / guards[n]) ** 2, 0, True, False) for n in LINKS[start] if n in guards]
    monkeypatch.setattr(steward, "targets", targets)
    monkeypatch.setattr(steward, "strength", lambda view, team: sum(c.men for c in team))
    monkeypatch.setattr(campaign.gamedata, "gold", lambda kind, commander=False: 10)
    view = SimpleNamespace(mine={1, 2, 3}, home=1, near=LINKS.get, orders=SimpleNamespace(army=lambda c: [SimpleNamespace(kind=1)] * c.men),
                           paths=lambda start: {p: (abs(p - start), p + (start > p) - (start < p)) for p in (1, 2, 3)})
    return view, guards


def party(number, land, men):
    return Party((SimpleNamespace(number=number, men=men, unit=SimpleNamespace(province=land, kind=2)),), land)


def choose(view, parties, land=600, **dials):
    return campaign.best(campaign.plays(view, parties, lambda t: land, {}, Dials(**dials)))


def test_a_small_party_goes_alone_where_it_is_strong_enough(realm):
    view, guards = realm
    guards[4] = 8
    first = choose(view, [party(1, 3, 12)])[0]
    assert (first.land, first.months) == (4, 0)


def test_the_weak_support_another_party(realm):
    """Neither 22 nor 15 can take a place with 30. Together they can."""
    view, _ = realm
    p, = choose(view, [party(1, 3, 22), party(2, 2, 15)])
    assert (p.land, p.meet, p.months, p.party) == (4, 3, 1, {0, 1})


def test_strong_parties_split_up(realm):
    view, guards = realm
    guards[5] = 30
    assert {(p.land, p.months) for p in choose(view, [party(1, 3, 60), party(2, 1, 60)])} == {(4, 0), (5, 0)}


def test_a_party_fetches_recruits_when_nobody_else_can_help(realm):
    view, guards = realm
    guards[5] = 40
    recruits = Party((), 1, Counter({7: 60}))
    p, = choose(view, [party(1, 1, 20), recruits])
    assert (p.land, p.meet, p.months) == (5, 1, 1)
    assert not choose(view, [recruits])                                      # nobody to lead them


def test_nobody_dies_for_nothing(realm):
    view, _ = realm
    assert not choose(view, [party(1, 3, 10)])


def test_no_party_and_no_land_is_used_twice():
    play = lambda land, who, worth: Play(land, 1, frozenset(who), 0, 2, worth)       # noqa: E731
    got = campaign.best([play(4, {0, 1}, 100), play(4, {0}, 80), play(5, {1}, 70), play(5, {0}, 60)])
    assert {(p.land, *p.party) for p in got} == {(4, 0), (5, 1)}


def test_better_odds_win_more_and_cost_less():
    odds = (0.3, 0.7, 1, 1.5, 2.5, 5)
    assert sorted(map(campaign.chance, odds)) == list(map(campaign.chance, odds))
    assert sorted(map(campaign.losses, odds), reverse=True) == list(map(campaign.losses, odds))
    assert campaign.chance(1.5, nation=True) < campaign.chance(1.5)


def test_no_meeting_for_those_who_can_win_now(realm):
    """A trial switch. 60 men can take the place next door at once, and are not sent to help with a bigger one."""
    view, guards = realm
    guards[4], guards[5] = 20, 95
    parties = [party(1, 3, 60), party(2, 1, 40)]
    lands = lambda t: 600 if t.land == 4 else 6000                                               # noqa: E731
    pick = lambda **dials: {(p.land, p.months) for p in campaign.best(campaign.plays(view, parties, lands, {}, Dials(**dials)))}    # noqa: E731
    assert (5, 2) in pick() and (4, 0) not in pick()
    assert (4, 0) in pick(first=True) and (5, 2) not in pick(first=True)


def test_no_wild_attacks_in_the_first_months(realm):
    """A trial switch. 27 men have better than even chances here, which is not enough while they are all we have."""
    view, _ = realm
    options = campaign.plays(view, [party(1, 3, 27)], lambda t: 600, {}, Dials())
    p, = options
    assert not p.sure and not p.months
    early = Dials(early=3)
    assert prudence.careful(options, 1, Dials()) == options and prudence.careful(options, 4, early) == options
    assert prudence.careful(options, 3, early) == []
    likely = campaign.plays(view, [party(1, 3, 60)], lambda t: 600, {}, Dials())
    assert likely[0].sure and prudence.careful(likely, 1, early) == likely


def test_the_second_and_third_join_while_the_strongest_goes_elsewhere(realm, monkeypatch):
    view, guards = realm
    guards.update({4: 60, 6: 26})
    monkeypatch.setitem(LINKS, 3, [2, 4, 6])
    parties = [party(1, 3, 90), party(2, 3, 22), party(3, 3, 17)]
    both = lambda **d: {(p.land, p.party) for p in campaign.best(campaign.plays(view, parties, lambda t: 2000, {}, Dials(**d)))}   # noqa: E731
    assert (6, frozenset({1, 2})) not in both()
    assert both(mates=True) == {(4, frozenset({0})), (6, frozenset({1, 2}))}
    assert prudence.together([0, 1, 2, 3], [0, 0, 0, 1]) == {(1, 2)}


def test_a_march_to_a_later_attack_counts_for_less():
    assert prudence.promised(100, 0, Dials(promise=0.7)) == 100 and prudence.promised(100, 2, Dials(promise=0.7)) == 70
    assert prudence.promised(100, 2, Dials()) == 100
