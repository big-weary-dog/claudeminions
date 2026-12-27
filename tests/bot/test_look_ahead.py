"""The plan that looks further than the next fight, on a made-up realm where one number says how strong everybody is."""
from collections import Counter
from dataclasses import replace
from types import SimpleNamespace

import pytest

from claudeminions.battles.battle_forecast import Curve
from claudeminions.bot.decisions import choose_attacks, look_ahead, win_chances
from claudeminions.bot.decisions.month import Month
from claudeminions.bot.decisions.temperament import STEWARD, tuned
from claudeminions.bot.questions import fight_outcome
from claudeminions.dominions import game_tables

# 1 is ours. 2 is a dead end; 3 leads to 4 and that to 5
LINKS = {1: (2, 3), 2: (1,), 3: (1, 4), 4: (3, 5), 5: (4,)}


@pytest.fixture
def realm(monkeypatch):
    guards = dict.fromkeys(LINKS, 20)
    monkeypatch.setattr(game_tables, "gold", lambda kind, commander=False: 10)
    monkeypatch.setattr(fight_outcome.Army, "of", lambda view, team, more=Counter(): sum(c.men for c in team) + sum(more.values()))
    monkeypatch.setattr(win_chances.Foe, "of", lambda m, n: SimpleNamespace(land=n, units=guards[n]))
    monkeypatch.setattr(choose_attacks.unit_strength, "army", lambda view, team: sum(c.men for c in team))
    monkeypatch.setitem(win_chances.FORECAST.versions, "taught", lambda m, us, foe: win_chances.Guess(us / foe.units, Curve(even=0.8, steep=6, few=0)))
    view = SimpleNamespace(mine={1}, home=1, near=LINKS.get, borders={}, holders={}, treaties={},
                           reports={n: SimpleNamespace(scouted=True, throne=False) for n in LINKS}, paths=lambda goal: {1: (0, 1)},
                           orders=SimpleNamespace(turn=6, commanders=[], army=lambda c: [SimpleNamespace(kind=7)] * c.men))
    return view, guards


def party(number, men):
    c = SimpleNamespace(number=number, men=men, unit=SimpleNamespace(province=1, kind=1), order=0)
    return choose_attacks.Party((c,), 1)


def options(view, parties, gold=lambda t: 600, **settings):
    return choose_attacks.PLAN(Month(view, tuned(STEWARD, {"plan": "ahead", **settings})), parties, gold)


def test_the_land_that_leads_on_comes_first(realm):
    view, _ = realm
    first, second = options(view, [party(1, 60)])
    assert (first.land, [n for n, _ in first.then]) == (3, [4, 5]) and (second.land, second.then) == (2, ())
    assert first.worth == pytest.approx(second.worth)


def test_what_comes_later_counts_for_less(realm):
    view, _ = realm
    p = options(view, [party(1, 60)])[0]
    assert p.worth > p.then[0][1] > p.then[1][1] > 0


def test_it_looks_as_far_as_it_is_told(realm):
    view, _ = realm
    assert [len(options(view, [party(1, 60)], ahead=n)[0].then) for n in (1, 2, 3, 4)] == [0, 1, 2, 2]


def test_the_dead_are_missing_in_the_next_fight(realm):
    """An army that just manages one land has too few left for the next as strong; if nobody died, it would go on."""
    view, guards = realm
    tired, fresh = options(view, [party(1, 24)])[0], options(view, [party(1, 60)])[0]
    assert tired.win > 0.7 and sum(g for _, g in tired.then) / tired.worth < 0.75 * sum(g for _, g in fresh.then) / fresh.worth


def test_two_armies_do_not_count_on_the_same_land(realm):
    then = lambda *lands: tuple((n, 50.0) for n in lands)                                                      # noqa: E731
    play = lambda land, who, after: choose_attacks.Play(land, 1, frozenset({who}), 0, 2, 100, then=after)                 # noqa: E731
    assert choose_attacks.altogether((play(2, 0, then(4)), play(3, 1, then(4)))) == 250
    assert choose_attacks.altogether((play(2, 0, then(3)), play(3, 1, ()))) == 200


def test_those_who_met_for_a_hard_fight_part_afterwards(realm, monkeypatch):
    view, guards = realm
    monkeypatch.setitem(LINKS, 3, (1, 4, 5))
    monkeypatch.setitem(LINKS, 5, (3,))
    monkeypatch.setitem(LINKS, 4, (3,))
    guards |= {3: 70, 4: 15, 5: 15}
    p = next(p for p in options(view, [party(1, 60), party(2, 60)]) if p.land == 3 and len(p.party) == 2)
    assert {n for n, _ in p.then} == {4, 5}


def test_a_campaign_is_not_put_off_for_a_few_recruits(realm):
    view, _ = realm
    both = options(view, [party(1, 60), choose_attacks.Party((), 1, Counter({7: 20}))])
    assert not both[0].months and {p.months for p in both} == {0, 1}


def test_others_plan_as_before(realm):
    view, _ = realm
    assert all(not p.then and p.total == p.worth for p in choose_attacks.PLAN(Month(view, tuned(STEWARD, {"plan": "careful"})), [party(1, 60)], lambda t: 600))


def fork(monkeypatch, guards):
    """2 and 3 lie beside home, and both beside 4, which only both armies together can take."""
    for n, near in {1: (2, 3), 2: (1, 4), 3: (1, 4), 4: (2, 3)}.items():
        monkeypatch.setitem(LINKS, n, near)
    guards |= {2: 15, 3: 15, 4: 45}


def two_lands(plays):
    return tuple(next(p for p in plays if p.land == land and p.party == {who} and not p.months) for land, who in ((2, 0), (3, 1)))


def test_armies_that_part_may_meet_again(realm, monkeypatch):
    view, guards = realm
    fork(monkeypatch, guards)
    before, after = (two_lands(options(view, [party(1, 30), party(2, 30)], plan=plan)) for plan in ("ahead", "rejoin"))
    assert choose_attacks.altogether(after) > choose_attacks.altogether(before) and after[0].again(*after, False)[4] > 100


def test_meeting_again_counts_only_as_far_as_both_have_won(realm, monkeypatch):
    view, guards = realm
    fork(monkeypatch, guards)
    gold = []
    for guards[3] in (15, 30):
        pair = two_lands(options(view, [party(1, 30), party(2, 30)], plan="rejoin", early=0, blood=0.1))
        gold.append(pair[0].again(*pair, False)[4])
    assert gold[1] < 0.8 * gold[0]


def test_nobody_has_to_meet_again(realm):
    view, _ = realm
    both = options(view, [party(1, 60), party(2, 60)], plan="rejoin")
    pairs = [(a, b) for a in both for b in both if a.land != b.land and not a.party & b.party]
    assert pairs and all(choose_attacks.altogether(pair) >= choose_attacks.altogether(tuple(replace(p, again=None) for p in pair)) for pair in pairs)


def test_an_army_walks_back_out_of_a_dead_end(realm):
    view, _ = realm
    then = [next(p.then for p in options(view, [party(1, 60)], plan=plan) if p.land == 2) for plan in ("ahead", "rejoin")]
    assert not then[0] and [n for n, _ in then[1]] == [3, 4]


def test_the_recruits_join_one_army_only(realm):
    plays = [choose_attacks.Play(land, 1, frozenset({i}), 0, 2, 100, then=((n, 50.0),), helped=((n, 80.0),)) for i, (land, n) in enumerate(((2, 4), (3, 5)))]
    assert choose_attacks.altogether(tuple(plays)) == 200 + 50 + 80 and plays[0].total == 180


@pytest.mark.parametrize("captains", [0, 1])
def test_recruits_make_the_way_on_worth_more(realm, monkeypatch, captains):
    """Whether a free captain brings them or the army goes home for them."""
    view, _ = realm
    monkeypatch.setattr(look_ahead.hire_commanders, "queued", lambda m, n: [0] * captains)
    monkeypatch.setattr(look_ahead.assign_leaders, "heads", lambda m, n: [])
    levy = choose_attacks.Party((), 1, Counter({7: 30}))
    p = next(p for p in options(view, [party(1, 30), levy], plan="rejoin", ahead=6) if p.land == 2 and p.party == {0} and not p.months)
    assert sum(g for _, g in p.helped) > sum(g for _, g in p.then)
