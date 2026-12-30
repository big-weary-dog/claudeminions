"""The plan that looks further than the next fight, on a made-up realm where one number says how strong everybody is."""
from collections import Counter
from types import SimpleNamespace

import pytest

from claudeminions.battles.battle_forecast import Curve
from claudeminions.bot.decisions import choose_attacks, march_range, win_chances
from claudeminions.bot.decisions.month import Month
from claudeminions.bot.decisions.temperament import STEWARD, tuned
from claudeminions.bot.questions import fight_outcome, travel
from claudeminions.dominions import game_tables

# 1 is ours. 2 is a dead end; 3 leads to 4 and that to 5
LINKS = {1: (2, 3), 2: (1,), 3: (1, 4), 4: (3, 5), 5: (4,)}


class Men(int):
    """An army of which only the number counts."""
    aid = 1.0


@pytest.fixture
def realm(monkeypatch):
    guards = dict.fromkeys(LINKS, 20)
    monkeypatch.setattr(game_tables, "gold", lambda kind, commander=False: 10)
    monkeypatch.setattr(fight_outcome.Army, "of", lambda view, team, more=Counter(): Men(sum(c.men for c in team) + sum(more.values())))
    monkeypatch.setattr(win_chances.Foe, "of", lambda m, n: SimpleNamespace(land=n, units=guards[n]))
    monkeypatch.setattr(choose_attacks.unit_strength, "army", lambda view, team: sum(c.men for c in team))
    monkeypatch.setattr(march_range.Range, "pace", lambda self, team, more=Counter(): travel.Pace(0, frozenset(), False))
    monkeypatch.setattr(march_range.Range, "ways", lambda self, start, who, won: self.view.near(start))
    monkeypatch.setitem(win_chances.FORECAST.versions, "learned", lambda m, us, foe: win_chances.Guess(us / foe.units, Curve(even=0.8, steep=6, few=0)))
    view = SimpleNamespace(mine={1}, home=1, gods={}, near=LINKS.get, borders={}, holders={}, treaties={},
                           reports={n: SimpleNamespace(scouted=True, throne=False) for n in LINKS}, paths=lambda goal: {1: (0, 1)},
                           orders=SimpleNamespace(nation=5, turn=6, commanders=[], army=lambda c: [SimpleNamespace(kind=7, rider=0)] * c.men))
    return view, guards


def party(number, men):
    c = SimpleNamespace(number=number, name=str(number), men=men, unit=SimpleNamespace(province=1, kind=1), order=0)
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


def test_a_short_plan_risks_no_more_than_a_long_one(realm):
    """The dead cost a plan what they would have won after its end, and a short one sees less of that itself."""
    view, _ = realm
    dials = Month(view, STEWARD).dials
    assert dials.mourned(0) == dials.blood > dials.mourned(1) > dials.mourned(3) and dials.mourned(-1) == dials.blood
    bold = lambda ahead, men, **more: bool(options(view, [party(1, men)], lambda t: 100, ahead=ahead, **more))               # noqa: E731
    fewest = {n: next(men for men in range(1, 100) if bold(n, men)) for n in (1, 2, 4)}
    assert fewest[1] >= fewest[2] >= fewest[4]                          # whom they dare to attack with


def later(plays):
    """The gold that these plays add up to beside their own lands."""
    return choose_attacks.altogether(tuple(plays)) - sum(p.worth for p in plays)


def crossroads(monkeypatch, guards, *ends):
    """Every land beside our own leads to 9, and that to nowhere."""
    for n in ends:
        monkeypatch.setitem(LINKS, n, (1, 9))
    monkeypatch.setitem(LINKS, 1, ends)
    monkeypatch.setitem(LINKS, 9, ())
    guards |= {n: 20 for n in (*ends, 9)}


def alone_now(plays, land, who):
    return next(p for p in plays if p.land == land and p.party == {who} and not p.months)


@pytest.fixture
def wide(realm, monkeypatch):
    view, guards = realm
    crossroads(monkeypatch, guards, 2, 3, 4)
    view.reports = {n: SimpleNamespace(scouted=True, throne=False) for n in LINKS}
    return view


@pytest.mark.parametrize("many", (2, 3))
def test_armies_do_not_count_on_the_same_land(wide, many):
    """All of them lead on to 9. It counts once, also if two meet there and a third goes by itself, or if those at home join one of them."""
    plays = options(wide, [party(n, 90) for n in range(4)])
    chosen = [alone_now(plays, land, who) for land, who in ((2, 0), (3, 1), (4, 2))][:many]
    one = sum(gold for _, gold in chosen[0].then)
    assert [n for n, _ in chosen[0].then][:1] == [9] and one > 0
    assert later(chosen) < 1.3 * one


@pytest.mark.parametrize("first", (True, False))
def test_a_play_that_is_not_ours_counts_for_its_own_land_only(wide, first):
    """`follow_up_attack.scout` adds plays of parties that the look-ahead never saw. Two others still count 9 only once beside them."""
    plays = options(wide, [party(1, 90), party(2, 90)])
    ours, lone = [alone_now(plays, 2, 0), alone_now(plays, 3, 1)], choose_attacks.Play(4, 1, frozenset({7}), 0, 2, 100)
    assert later([lone, *ours] if first else [*ours, lone]) == pytest.approx(later(ours))


def plan(view, parties):
    return {(p.land, p.party, p.months) for p in choose_attacks.best(options(view, parties))}


def test_two_armies_take_two_lands_and_meet_again(realm, monkeypatch):
    """Each wins its own land now, and only both together the strong one behind. One army of both would leave a land for that."""
    view, guards = realm
    monkeypatch.setitem(LINKS, 2, (1, 4))
    monkeypatch.setitem(LINKS, 4, (2, 3, 5))
    guards |= {4: 60}
    armies = [party(1, 40), party(2, 40)]
    two = {p.land: p for p in options(view, armies) if len(p.party) == 1 and not p.months and (p.land, *p.party) in {(2, 0), (3, 1)}}
    assert choose_attacks.altogether(tuple(two.values())) > sum(p.total for p in two.values()) + 50
    assert {land for land, _, _ in plan(view, armies)} == {2, 3}


def test_an_army_that_attacks_now_is_met_by_those_who_stay(realm, monkeypatch):
    """The captain at home has nobody to lead but next month's recruits, and the first army cannot take the land behind without them."""
    view, guards = realm
    monkeypatch.setitem(LINKS, 1, (2, 3, 4))
    guards |= {2: 200, 3: 25, 4: 50, 5: 200}
    home = [party(2, 0), choose_attacks.Party((), 1, Counter({7: 40}))]
    now = next(p for p in options(view, [party(1, 40), *home]) if p.land == 3 and p.party == {0} and not p.months)
    assert choose_attacks.altogether((now,)) > now.total + 50
    nobody = next(p for p in options(view, [party(1, 40), home[1]]) if p.land == 3 and p.party == {0} and not p.months)
    assert choose_attacks.altogether((nobody,)) == pytest.approx(nobody.total)                # recruits without a captain meet nobody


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


def test_whoever_is_to_join_an_army_next_month_is_told_to_be_there(realm, monkeypatch):
    """The plan names the place and the parties, and they go there or stay: nobody else may march them away."""
    view, guards = realm
    monkeypatch.setitem(LINKS, 1, (2, 3, 4))
    guards |= {2: 200, 3: 25, 4: 50, 5: 200}
    parties = [party(1, 40), party(2, 0), choose_attacks.Party((), 1, Counter({7: 40}))]
    now = next(p for p in options(view, parties) if p.land == 3 and p.party == {0} and not p.months)
    then, m = choose_attacks.later((now,)), Month(view, STEWARD)
    assert (then.land, then.place, then.party) == (4, 1, {1, 2})
    choose_attacks.gather(m, then.land, then.place, [parties[i] for i in sorted(then.party)])
    assert m.moved == {2} and not m.given
    assert m.memory["massing"][:3] == [4, 1, 40]


def test_soldiers_whose_captain_is_hired_now_attack_next_month_and_not_before(realm):
    view, _ = realm
    waiting = choose_attacks.Party(party(-1, 0).team, 1, Counter({7: 60}), to_come=True)
    alone = options(view, [waiting])
    assert alone and {p.months for p in alone} == {1}
    now = [p for p in options(view, [party(1, 60), waiting]) if not p.months]
    assert now and {p.party for p in now} == {frozenset({0})}


def test_the_plan_sends_word_that_it_wants_the_captain(realm):
    view, _ = realm
    waiting = choose_attacks.Party(party(-1, 0).team, 1, Counter({7: 60}), to_come=True)
    m = Month(view, STEWARD)
    choose_attacks.gather(m, 2, 1, [waiting])
    assert m.awaited == {1} and not m.given and not m.moved


def test_whatever_was_possible_without_the_soldiers_who_wait_stays_possible(realm):
    view, _ = realm
    armies = [party(1, 30), party(2, 25), choose_attacks.Party((), 1, Counter({7: 20}))]
    waiting = choose_attacks.Party(party(-1, 0).team, 1, Counter({7: 40}), to_come=True)
    plays = lambda parties: {(p.land, p.meet, p.months, p.party): p.worth for p in options(view, parties)}                      # noqa: E731
    before, after = plays(armies), plays([*armies, waiting])
    assert before.items() <= after.items() and len(after) > len(before)
    value = lambda parties: choose_attacks.altogether(tuple(choose_attacks.best(options(view, parties))))                       # noqa: E731
    assert value([*armies, waiting]) >= value(armies)
