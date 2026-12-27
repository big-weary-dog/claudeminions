"""Dealing soldiers out anew before the war plan, on a made-up realm where only numbers count, and on recorded months."""
import json
import pickle
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest

from pforge.players import gamedata
from pforge.players.ask import captains, companies, fights, situation, strength
from pforge.players.bots import Bot
from pforge.players.brain import dealing, forecast, leading, playout, prizes, war
from pforge.players.brain.month import Month
from pforge.players.brain.temper import STEWARD, tuned
from pforge.players.forecast import Curve
from pforge.players.view import View

LINKS = {1: (2, 3), 2: (1,), 3: (1,)}               # 1 is ours, with two dead ends next to it
FOOT, BOW, GHOST = 7, 8, 9
MONTHS = sorted((Path(__file__).parents[1] / "out" / "same").glob("*.pickle"))


@pytest.fixture
def realm(monkeypatch):
    """A function that makes a month of it: the soldiers of each commander go in, by type."""
    monkeypatch.setattr(gamedata, "gold", lambda kind, commander=False: 10)
    monkeypatch.setattr(gamedata, "kind", lambda k: SimpleNamespace(undead=k == GHOST, magical=False, map_move=16, mage=False, leads=80))
    monkeypatch.setattr(strength, "worth", lambda kind: 1.0)
    monkeypatch.setattr(strength, "mounted", lambda kind: 1.0)
    monkeypatch.setattr(strength, "army", lambda view, team: sum(len(view.orders.army(c)) for c in team))
    monkeypatch.setattr(strength, "men", lambda view, team, more=Counter(): sum(len(view.orders.army(c)) for c in team) + more.total())
    monkeypatch.setattr(fights.Army, "of", lambda view, team, more=Counter(): strength.army(view, team))
    monkeypatch.setattr(forecast.Foe, "of", lambda m, n: SimpleNamespace(land=n, units=20))
    monkeypatch.setitem(forecast.FORECAST.versions, "taught", lambda m, us, foe: forecast.Guess(us / foe.units, Curve(even=0.8, steep=6, few=0)))
    monkeypatch.setattr(prizes, "PRIZE", lambda m: lambda t: 600)
    monkeypatch.setattr(war, "next_levy", lambda m: Counter())
    monkeypatch.setattr(leading, "heads", lambda m, n: [c for c in m.f.commanders if c.number not in m.moved])
    monkeypatch.setattr(captains, "armies", lambda view, least: [[c for c in view.orders.commanders if view.orders.army(c)]])
    monkeypatch.setattr(companies, "room", lambda c: c.room)

    def month(*armies, room=80, **settings):
        heads = [SimpleNamespace(number=i, room=room, unit=SimpleNamespace(province=1, kind=i), order=0) for i in range(1, len(armies) + 1)]
        men = {i: [SimpleNamespace(kind=k, number=100 * i + 10_000 * k + j, rider=0) for k, n in a.items() for j in range(n)] for i, a in enumerate(armies, 1)}
        orders = SimpleNamespace(turn=6, nation=5, commanders=heads, army=lambda c: men[c.number])
        view = SimpleNamespace(mine={1}, home=1, near=LINKS.get, holders={}, treaties={}, companies=[], orders=orders, gods={},
                               reports={n: SimpleNamespace(scouted=True, throne=False) for n in LINKS}, paths=lambda goal: {1: (0, 1)})
        return Month(view, tuned(STEWARD, {"dealing": "weighed", **settings}), {"guard": {}})
    return month


def handed(monkeypatch, m):
    """What changes hands: {commander: how many of each type}, and nothing if everybody keeps theirs."""
    out = {}
    monkeypatch.setattr(dealing, "hand_over", lambda m, heads, lots: out.update({n: dict(Counter(u.kind for u in x)) for n, x in lots.items()}))
    war.DEALING(m, [[c for c in m.f.commanders if m.f.army(c)]])
    return out


def test_an_army_for_two_lands_becomes_two(realm, monkeypatch):
    assert handed(monkeypatch, realm({FOOT: 80}, {})) == {1: {FOOT: 40}, 2: {FOOT: 40}}


def test_an_army_for_one_land_stays_one(realm, monkeypatch):
    assert handed(monkeypatch, realm({FOOT: 26}, {})) == {}


def test_who_has_orders_keeps_the_soldiers(realm, monkeypatch):
    m = realm({FOOT: 80}, {})
    m.moved.add(1)
    assert handed(monkeypatch, m) == {}


def test_hired_companies_and_ghosts_stay_with_their_leaders(realm, monkeypatch):
    m = realm({FOOT: 80}, {})
    m.view.companies = [SimpleNamespace(employer=5, leader=1)]              # the first commander is of type 1
    assert handed(monkeypatch, m) == {} == handed(monkeypatch, realm({FOOT: 40, GHOST: 40}, {}))


def test_everybody_gets_a_part_of_each_type(realm):
    m = realm({FOOT: 30, BOW: 30}, {})
    men, heads = m.f.army(m.f.commanders[0]), m.f.commanders
    assert dealing._types(dealing.dealt(men, heads, (1, 1))) == {n: {FOOT: 15, BOW: 15} for n in (1, 2)}
    assert dealing._types(dealing.dealt(men, heads, (2, 1))) == {1: {FOOT: 20, BOW: 20}, 2: {FOOT: 10, BOW: 10}}


def test_nobody_leads_more_than_they_can(realm):
    m = realm({FOOT: 60}, {}, room=40)
    men, heads = m.f.army(m.f.commanders[0]), m.f.commanders
    assert dealing.dealt(men, heads, (1,)) is None
    assert {n: len(x) for n, x in dealing.dealt(men, heads, (3, 1)).items()} == {1: 40, 2: 20}


def test_deals_that_are_turned_down_leave_no_trace(realm, monkeypatch):
    m = realm({FOOT: 13}, {FOOT: 13})
    monkeypatch.setattr(Month, "do", lambda *a, **k: pytest.fail("an order was given"))
    monkeypatch.setattr(dealing, "deals", lambda armies, heads, usual=dealing.deals: tried.append(1) or usual(armies, heads))
    monkeypatch.setitem(war.PLAN.versions, "ahead", lambda now, parties, worth_of: noisy(now) or [])
    tried, dice, memory, teams = [], m.dice.getstate(), json.dumps(m.memory), [m.f.commanders]

    def noisy(now):
        now.dice.random()
        now.tried.append("a play")
        now.memory["guard"]["1"] = 2.0
    assert war.DEALING(m, teams) is teams and tried
    assert m.dice.getstate() == dice and json.dumps(m.memory) == memory and not m.tried and not m.given and m.view.orders is m.f


@pytest.fixture
def paper(realm, monkeypatch):
    """The same realm for `tested`: how many guard each land is set by the test, and a captain costs 30."""
    guards = {2: 10, 3: 10}
    monkeypatch.setattr(forecast.Foe, "of", lambda m, n: SimpleNamespace(land=n, units=guards[n]))
    monkeypatch.setattr(captains, "leader", lambda view, n: (1, 30))
    return lambda *armies, **settings: realm(*armies, **{"dealing": "tested", **settings}), guards


def test_an_army_far_too_large_for_two_weak_lands_is_cut_in_two(paper, monkeypatch):
    month, _ = paper
    m = month({FOOT: 80}, {})
    assert handed(monkeypatch, m) == {1: {FOOT: 40}, 2: {FOOT: 40}} and m.promised["dealing"] > 0


@pytest.mark.parametrize("guards", [{2: 70, 3: 10}, {2: 70, 3: 70}], ids=["one strong neighbour", "nothing but strong ones"])
def test_an_army_that_only_beats_them_whole_stays_whole(paper, monkeypatch, guards):
    month, there = paper
    there.update(guards)
    m = month({FOOT: 80}, {})
    assert handed(monkeypatch, m) == {} and "dealing" not in m.promised


def test_when_nothing_is_better_it_is_as_if_nothing_was_tried(paper, monkeypatch):
    month, guards = paper
    guards.update({2: 70, 3: 70})
    monkeypatch.setattr(Month, "do", lambda *a, **k: pytest.fail("an order was given"))
    m = month({FOOT: 40}, {})
    dice, memory, teams = m.dice.getstate(), json.dumps(m.memory), [m.f.commanders]
    assert war.DEALING(m, teams) is teams and m.dice.getstate() == dice and json.dumps(m.memory) == memory
    assert not m.tried and not m.given and not m.promised and m.view.orders is m.f


def test_the_same_seed_gives_the_same_answer(paper, monkeypatch):
    month, _ = paper
    answers = []
    for _ in range(2):
        m = month({FOOT: 80}, {})
        answers.append((handed(monkeypatch, m), m.promised["dealing"]))
    assert answers[0] == answers[1]


def course(m):
    table = dealing.Table(m, [[c for c in m.f.commanders if m.f.army(c)]])
    return table.course(table.armies)


def test_the_same_luck_plays_the_same_months(paper):
    month, guards = paper
    guards.update({2: 60, 3: 60})
    c = course(month({FOOT: 80}, {}))
    assert c.play(0.3) == c.play(0.3) and len({c.play(x / 20) for x in range(20)}) > 1


def test_a_lost_battle_costs_men_and_brings_nothing(paper, monkeypatch):
    month, guards = paper
    guards.update({2: 60, 3: 60})
    c = course(month({FOOT: 80}, {}, early=0))
    monkeypatch.setattr(playout, "fate", lambda luck, land: 0.999)
    gold, won = c.play(0.0)
    assert won == 0 and gold < 0


def test_captains_cost_only_when_none_is_spare(paper):
    month, _ = paper
    c = course(month({FOOT: 80}, {}))
    state = playout.Paper(c, 0.5)
    assert state.spare == 1
    state.leaders(1, 0)
    assert state.gold == 0
    state.leaders(1, 1)
    assert state.gold == pytest.approx(-30 * c.m.dials.patience)
    state.leaders(-1, 1)
    assert state.spare == 1


def test_two_halves_make_the_whole_again():
    whole = playout.Host(1, {0: 1.0, 2: 0.5})
    assert playout.joined(playout.halves(whole)) == whole


@pytest.mark.parametrize("version", ["weighed", "tested"])
def test_recorded_months_give_orders_that_go_through(version, tmp_path, monkeypatch):
    """Every commander ends up with exactly the soldiers of the deal, nobody is lost, and only those without orders took part."""
    if not MONTHS:
        pytest.skip("record months with scripts/same.py first")
    file, games, seen = tmp_path / "turn.trn", [pickle.loads(x.read_bytes()) for x in MONTHS], []

    def hand_over(m, heads, lots, usual=dealing.hand_over):
        men = lambda: Counter(u.kind for c in m.f.commanders for u in situation.led(m.view, c))                               # noqa: E731
        before = men()
        usual(m, heads, lots)
        assert men() == before and not {c.number for c in heads} & m.moved
        assert all(Counter(u.kind for u in situation.led(m.view, c)) == dealing._types(lots).get(c.number, Counter()) for c in heads)
        seen.append(m.f.turn)
    monkeypatch.setattr(dealing, "hand_over", hand_over)
    for game, month in ((g, x) for g in games for x in g["months"][::2]):
        for turn in month["turns"].values():
            file.write_bytes(turn["file"])
            view = View(file, *game["ground"])
            view.home, view.silent = turn["home"], set(turn["silent"])
            Bot(tuned(STEWARD, {"dealing": version}), turn["seed"], json.loads(json.dumps(turn["memory"]))).turn(view)
        if len(seen) >= 3:                                              # enough to have seen it work
            break
    assert seen
