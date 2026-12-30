"""Who goes where, with whom: chosen for what it gains all of us together."""
from collections import Counter
from types import SimpleNamespace

import pytest

from claudeminions.bot.decisions import army_moves, choose_attacks, choose_soldiers, march_range, recruiting, win_chances
from claudeminions.bot.decisions.choose_attacks import Party, Play
from claudeminions.bot.decisions.month import Month
from claudeminions.bot.decisions.temperament import STEWARD, tuned
from claudeminions.bot.questions import fight_outcome, travel, unit_strength
from claudeminions.dominions import game_tables

LINKS = {1: [2, 5], 2: [1, 3], 3: [2, 4], 4: [3], 5: [1]}          # 1, 2 and 3 in a row are ours; 4 and 5 are free


@pytest.fixture
def realm(monkeypatch):
    """Every soldier is worth one, costs 10 gold, and the odds are about what quick_battle.py makes of plain infantry against *guards*."""
    guards = {4: 30, 5: 60}

    def met(men, lands):
        return [win_chances.Target(n, guards[n], 0.7 * (men / guards[n]) ** 2, fight_outcome.PLAYED.curve, 0, True, False) for n in lands if n in guards]
    monkeypatch.setattr(win_chances, "targets", lambda m, team, start, more=Counter(): met(sum(c.men for c in team) + sum(more.values()), LINKS[start]))
    monkeypatch.setattr(win_chances, "joined", lambda m, teams: met(sum(c.men for team in teams for c in team),
                                                                    set.intersection(*(set(LINKS[team[0].unit.province]) for team in teams))))
    monkeypatch.setattr(unit_strength, "army", lambda view, team: sum(c.men for c in team))
    monkeypatch.setattr(game_tables, "gold", lambda kind, commander=False: 10)
    monkeypatch.setattr(march_range.Range, "pace", lambda self, team, more=Counter(): travel.Pace(0, frozenset(), False))
    monkeypatch.setattr(march_range.Range, "ways", lambda self, start, who, won: self.view.near(start))
    view = SimpleNamespace(mine={1, 2, 3}, home=1, treaties={}, holders={}, gods={}, near=LINKS.get, borders={}, orders=SimpleNamespace(nation=5, commanders=[], turn=1, army=lambda c: [SimpleNamespace(kind=1)] * c.men),
                           paths=lambda start: {p: (abs(p - start), p + (start > p) - (start < p)) for p in (1, 2, 3)})
    return view, guards


def party(number, land, men):
    return Party((SimpleNamespace(number=number, name=str(number), men=men, unit=SimpleNamespace(province=land, kind=2)),), land)


def choose(view, parties, land=600, **dials):
    return choose_attacks.best(choose_attacks.plays(Month(view, tuned(STEWARD, dials)), parties, lambda t: land))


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


def test_two_parties_take_a_land_between_them_without_meeting_first(realm, monkeypatch):
    """Neither 22 nor 15 can take land 4 alone. It lies beside both, so they go at once and fight there as one army."""
    view, _ = realm
    monkeypatch.setitem(LINKS, 1, [2, 4, 5])
    p, = choose(view, [party(1, 3, 22), party(2, 1, 15)])
    assert (p.land, p.meet, p.months, p.party) == (4, 4, 0, {0, 1})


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


def test_no_wild_attacks_in_the_first_months(realm):
    """27 men have better than even chances here, which is not enough while they are all we have."""
    view, _ = realm
    options = lambda men, plan, month=1: (setattr(view.orders, "turn", month), choose_attacks.PLAN(                                       # noqa: E731
        Month(view, tuned(STEWARD, {"plan": plan, "early": 3})), [party(1, 3, men)], lambda t: 600))[1]
    p, = options(27, "together")
    assert p.win < 0.7 and not p.months
    assert options(27, "careful") == options(27, "careful", 3) == [] and options(27, "careful", 4) == [p]
    likely = options(60, "careful")
    assert likely and all(p.win >= 0.8 for p in likely)


def test_how_sure_the_careful_plan_must_be_is_a_number(realm):
    view, _ = realm
    options = lambda sure: choose_attacks.PLAN(Month(view, tuned(STEWARD, {"plan": "careful", "sure": sure})), [party(1, 3, 27)], lambda t: 600)   # noqa: E731
    p, = options(0.0)
    assert options(p.win) == [p] and options(p.win + 0.01) == []


def test_the_plan_takes_its_chances_from_the_forecast_that_was_chosen(realm, monkeypatch):
    view, _ = realm
    monkeypatch.undo()                                                       # the real targets, with the ground around them made up
    monkeypatch.setattr(game_tables, "gold", lambda kind, commander=False: 10)
    monkeypatch.setattr(unit_strength, "army", lambda view, team: 1)
    monkeypatch.setattr(march_range.Range, "pace", lambda self, team, more=Counter(): travel.Pace(0, frozenset(), False))
    monkeypatch.setattr(march_range.Range, "ways", lambda self, start, who, won: self.view.near(start))
    monkeypatch.setattr(fight_outcome.Army, "of", lambda *a: None)
    monkeypatch.setattr(win_chances.Foe, "of", lambda m, n: SimpleNamespace(land=n, units=30))
    view.holders, view.reports, view.treaties, view.counted, view.leaders, view.near = {}, {}, {}, {}, {}, LINKS.get
    for name, odds in (("raw", 9.0), ("taught", 0.1)):
        monkeypatch.setitem(win_chances.FORECAST.versions, name, lambda m, us, foe, odds=odds: win_chances.Guess(odds, win_chances.FORECASTS[name].curve))
    plays = lambda name: choose_attacks.PLAN(Month(view, tuned(STEWARD, {"plan": "careful", "forecast": name})), [party(1, 3, 27)], lambda t: 600)  # noqa: E731
    assert plays("raw") and all(p.win >= 0.8 for p in plays("raw")) and not plays("taught")


def test_every_plan_that_was_weighed_is_noted(realm):
    view, _ = realm
    m = Month(view, STEWARD)
    good = choose_attacks.plays(m, [party(1, 3, 22), party(2, 2, 15)], lambda t: 600 if t.land == 4 else 0)
    assert {p.land for p in good} == {4} and {p.land for p in m.tried} == {4, 5} and set(good) <= set(m.tried)


def test_no_party_and_no_land_is_used_twice():
    play = lambda land, who, worth: Play(land, 1, frozenset(who), 0, 2, worth)       # noqa: E731
    got = choose_attacks.best([play(4, {0, 1}, 100), play(4, {0}, 80), play(5, {1}, 70), play(5, {0}, 60)])
    assert {(p.land, *p.party) for p in got} == {(4, 0), (5, 1)}


def test_better_odds_win_more_and_cost_less():
    odds = (0.3, 0.7, 1, 1.5, 2.5, 5)
    assert sorted(map(fight_outcome.PLAYED.curve.chance, odds)) == list(map(fight_outcome.PLAYED.curve.chance, odds))
    assert sorted(map(fight_outcome.PLAYED.curve.losses, odds), reverse=True) == list(map(fight_outcome.PLAYED.curve.losses, odds))
    assert fight_outcome.PLAYED.curve.chance(1.5, nation=True) < fight_outcome.PLAYED.curve.chance(1.5)


def test_mages_of_any_land_go_along_when_armies_attack_from_two(monkeypatch):
    """Army 1 stands in land 1 with no mage beside it, army 2 in the capital with three. The two best at fighting go along, and four stay at home."""
    magic = {3: 9, 4: 7, 5: 8, 6: 0, 7: 0, 8: 0}
    people = [SimpleNamespace(number=n, name=str(n), unit=SimpleNamespace(province=1 if n == 1 else 2, kind=n)) for n in (1, 2, *magic)]
    monkeypatch.setattr(game_tables, "kind", lambda kind: SimpleNamespace(mage=kind in magic))
    monkeypatch.setattr(army_moves.situation, "led", lambda view, c: [0] * 15)
    monkeypatch.setattr(army_moves.research, "battle_magic", lambda view, c: magic[c.number])
    monkeypatch.setattr(army_moves, "Range", lambda m: SimpleNamespace(near=lambda team: [4]))
    orders = SimpleNamespace(nation=5, commanders=people, army=lambda c: [1] if c.number < 3 else [])
    view = SimpleNamespace(orders=orders, mine={1, 2}, gods={}, reports={1: SimpleNamespace(lab=False), 2: SimpleNamespace(lab=True)})
    m = SimpleNamespace(f=orders, view=view, moved=set(), casters=None, do=lambda *a, **k: True)
    assert [c.number for c in army_moves.staffed(m, people[:2], 4)] == [1, 2, 3, 5]
    people[-1].unit.province = -7                       # one of those at home is dead: too few would stay
    assert [c.number for c in army_moves.staffed(m, people[:2], 4)] == [1, 2]


def recruits(land, men):
    return Party((), land, Counter({1: men}))


def test_recruits_of_a_conquered_land_are_waited_for(realm):
    """12 cannot take a place with 30, but 45 can: whoever stands in land 3 waits a month for the 33 who are raised there."""
    view, _ = realm
    p, = choose(view, [party(1, 3, 12), recruits(3, 33)])
    assert (p.land, p.meet, p.months, p.party) == (4, 3, 1, {0, 1})


def test_recruits_of_two_lands_join_one_army(realm):
    """The leader in 2 brings his recruits to 3, where others were raised: they are there after one month to be equipped and one on the road."""
    view, _ = realm
    p = max((p for p in choose_attacks.plays(Month(view, STEWARD), [party(1, 3, 12), party(2, 2, 2), recruits(3, 10), recruits(2, 20)], lambda t: 600)
             if p.land == 4), key=lambda p: len(p.party))
    assert (p.meet, p.party, p.months) == (3, {0, 1, 2, 3}, 2)


def test_recruits_whom_nobody_leads_are_left_out(realm):
    view, _ = realm
    parties = [party(1, 3, 12), recruits(3, 33), recruits(1, 50)]
    assert choose_attacks.with_leaders(parties, (0, 1, 2), 3) == (0, 1) and choose_attacks.with_leaders(parties, (0, 1, 2), 1) == (0, 1, 2)
    assert not any(2 in p.party for p in choose_attacks.plays(Month(view, STEWARD), parties, lambda t: 600) if p.meet == 3)


def test_whoever_is_with_the_recruits_waits_for_them(realm):
    """Land 2 is not the capital. Its leader stays there although the others meet in 3, and the leader without recruits sets out."""
    view, _ = realm
    parties, m = [party(1, 2, 12), party(2, 1, 12), recruits(2, 20)], Month(view, STEWARD)
    m.do = lambda *orders, quiet=False: sent.extend(orders) or True
    sent = []
    choose_attacks.carry_out(m, Play(4, 3, frozenset({0, 1, 2}), 2, 1.0, 100), parties)
    assert [(o["do"], o["who"], o["to"]) for o in sent] == [("move", 2, 2)] and m.moved == {1, 2}


def test_of_two_plans_that_wait_for_recruits_the_first_is_remembered(realm):
    """The one with the best worth comes first and is the one that is remembered."""
    view, _ = realm
    parties, m = [party(1, 3, 12), recruits(3, 33), party(2, 1, 12), recruits(1, 8)], Month(view, STEWARD)
    m.parties, m.chosen = parties, [Play(4, 3, frozenset({0, 1}), 1, 1.0, 200), Play(5, 1, frozenset({2, 3}), 1, 1.0, 100)]
    for p in m.chosen:
        choose_attacks.carry_out(m, p, [parties[i] for i in sorted(p.party)])
    assert m.memory["massing"][:3] == [4, 3, 33]


def test_a_rehearsal_changes_nothing(realm, monkeypatch):
    """Whatever the buying does to its copy of the month. test_next_month.py asks the same of the real buying."""
    view, _ = realm
    view.orders = SimpleNamespace(commanders=[], turn=1, gold=500, queue=[1])
    m = Month(view, STEWARD, {"queued": {"1": [2]}})
    m.saving, dice = 300, m.dice.getstate()

    def buy(trial):
        assert (trial.f.gold, trial.saving, trial.memory, trial.dice.getstate()) == (500, 300, {"queued": {"1": [2]}}, dice)
        trial.f.gold, trial.saving = 0, 0
        trial.view.orders.queue.append(2)
        trial.memory["queued"]["1"].append(3)
        trial.moved.add(1)
        trial.given.append({})
        trial.dice.random()
    monkeypatch.setattr(recruiting, "RECRUIT", buy)
    monkeypatch.setattr(recruiting, "means", lambda view, n: None)
    monkeypatch.setattr(recruiting, "equipped", lambda view, n, have: ([7] * len(view.orders.queue) if n == 3 else [], []))
    assert recruiting.next_month(m) == {3: Counter({7: 2})}
    assert (view.orders.gold, view.orders.queue, m.saving, m.memory, m.moved, m.given) == (500, [1], 300, {"queued": {"1": [2]}}, set(), [])
    assert m.view is view and m.f is view.orders and m.dice.getstate() == dice


@pytest.mark.parametrize("before_a_fort, walls, strength, order", [
    (True, 5, 5000, "defend"), (True, 0, 5000, "storm"), (True, 0, 100, "defend"), (False, 0, 5000, None)])
def test_an_army_before_a_fort_stays_there_and_storms_only_a_breached_one(monkeypatch, before_a_fort, walls, strength, order):
    monkeypatch.setattr(army_moves, "arrange", lambda m, c, men: None)
    monkeypatch.setattr(unit_strength, "army", lambda view, team: strength)
    monkeypatch.setattr(choose_attacks, "hopeless", lambda m, land: False)
    orders = SimpleNamespace(army=lambda c: [1], besieges=lambda land: before_a_fort, why_not=lambda c, what: "the walls still stand" if walls else "")
    given = []
    m = SimpleNamespace(casters=None, f=orders, view=None, chance=lambda share: False, all=lambda team, what: given.append(what))
    team = [SimpleNamespace(unit=SimpleNamespace(province=3))]
    assert choose_attacks.besiege(m, team) == before_a_fort                 # whoever is not besieging is free for the plan
    assert given == ([order] if order else [])


@pytest.fixture
def siege(monkeypatch):
    """What an army of so many heavy foot does before a palisade: whether it besieges, and its order."""
    monkeypatch.setattr(army_moves, "arrange", lambda m, c, men: None)
    monkeypatch.setattr(unit_strength, "army", lambda view, team: 5000)

    def ask(men, news=(), breached=False):
        units = {n: SimpleNamespace(kind=67, province=3 if n < men else 4, owner=5) for n in range(200)}          # the others are elsewhere
        orders = SimpleNamespace(nation=5, units=units, army=lambda c: [1], besieges=lambda land: True, facts=lambda land: {"fort": 1},
                                 why_not=lambda c, what: "" if breached else "the walls still stand")
        given = []
        m = SimpleNamespace(casters=None, f=orders, view=SimpleNamespace(news=news), chance=lambda share: False, all=lambda team, what: given.append(what))
        return choose_attacks.besiege(m, [SimpleNamespace(unit=SimpleNamespace(province=3))]), given
    return ask


def test_an_army_too_weak_for_the_fort_alone_leaves_the_siege(siege):
    assert siege(10) == (False, []) and siege(40) == (True, ["defend"])
    assert siege(10, breached=True) == (True, ["storm"])                    # but not once the walls are down


def test_an_army_that_the_game_calls_too_small_leaves_the_siege_that_month(siege):
    news = lambda land: [SimpleNamespace(province=land, text="The fortification in Ulm is unharmed, we need more men to breach it.")]        # noqa: E731
    assert siege(40, news(3)) == (False, []) and siege(40, news(4)) == (True, ["defend"])
