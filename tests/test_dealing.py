"""Dealing soldiers out anew before the war plan, on a made-up realm where only numbers count, and on recorded months."""
import json
import pickle
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest

from pforge.players import gamedata
from pforge.players.ask import captains, companies, fights, strength
from pforge.players.bots import Bot
from pforge.players.brain import dealing, forecast, leading, prizes, war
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
    monkeypatch.setattr(strength, "army", lambda view, team: sum(len(view.orders.army(c)) for c in team))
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
        men = {i: [SimpleNamespace(kind=k, number=100 * i + 10_000 * k + j) for k, n in a.items() for j in range(n)] for i, a in enumerate(armies, 1)}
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


def test_recorded_months_give_orders_that_go_through(tmp_path, monkeypatch):
    """Every commander ends up with exactly the soldiers of the deal, nobody is lost, and only those without orders took part."""
    if not MONTHS:
        pytest.skip("record months with scripts/same.py first")
    file, game, seen = tmp_path / "turn.trn", pickle.loads(MONTHS[0].read_bytes()), []

    def hand_over(m, heads, lots, usual=dealing.hand_over):
        men = lambda: Counter(u.kind for c in m.f.commanders for u in m.f.army(c))                               # noqa: E731
        before = men()
        usual(m, heads, lots)
        assert men() == before and not {c.number for c in heads} & m.moved
        assert all(Counter(u.kind for u in m.f.army(c)) == dealing._types(lots).get(c.number, Counter()) for c in heads)
        seen.append(m.f.turn)
    monkeypatch.setattr(dealing, "hand_over", hand_over)
    for month in game["months"][::2]:
        for turn in month["turns"].values():
            file.write_bytes(turn["file"])
            view = View(file, *game["ground"])
            view.home, view.silent = turn["home"], set(turn["silent"])
            Bot(tuned(STEWARD, {"dealing": "weighed"}), turn["seed"], json.loads(json.dumps(turn["memory"]))).turn(view)
    assert seen
