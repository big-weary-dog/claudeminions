"""What the soldiers did all year: the notes must be right, and taking them must not change a single order."""
from types import SimpleNamespace

import pytest

from pforge.arena.play import ready
from pforge.players import campaign, trace
from pforge.players.bots import STEWARD, Bot
from pforge.players.campaign import Play
from test_campaign import party, realm                # noqa: F401  the small realm of five lands


def group(who, men, why, now=(), **more):
    return {"who": who, "name": "Joe", "at": 3, "men": men, "leads": 80, "why": why, "to": 0, "goal": 0, "months": 0, "meet": 0, "free": 1, "now": list(now), "best": [], "passed": [], **more}


def month(n, *parties, loose=(), **more):
    return {"game": "map 1", "nation": 60, "month": n, "home": 1, "lands": 3, "gold": 0, "beside": [4, 5], "parties": list(parties), "heads": [], "need": {"4": 30, "5": 0},
            "loose": [{"at": 1, "men": k, "why": why, "home": True, "lost": 0, "nearest": 1, "mage": False, "since": n} for k, why in loose], **more}


def test_every_plan_that_was_weighed_is_told_and_none_is_changed(realm):                         # noqa: F811
    view, _ = realm
    parties, dials, heard = [party(1, 3, 22), party(2, 2, 15)], STEWARD.dials, []
    lands = lambda t: 600 if t.land == 4 else 0                                                  # noqa: E731
    quiet = campaign.plays(view, parties, lands, {}, dials)
    assert campaign.plays(view, parties, lands, {}, dials, tried=heard) == quiet
    assert {p.land for p in quiet} == {4} and {x[0].land for x in heard} == {4, 5}
    assert set(quiet) <= {x[0] for x in heard}


def test_why_somebody_stands_still():
    bot = trace.Watched(STEWARD, 1, {})
    plan = lambda worth: Play(4, 3, frozenset({0}), 0, 1.0, worth)                               # noqa: E731
    assert bot._still([], None, {}) == "other" and bot._still([], 0, {}) == "none"
    assert bot._still([(plan(9), 0, 0.9, 1)], 0, {}) == "rival"
    assert bot._still([(plan(9), 600, 0.2, 1)], 0, {}) == "weak"
    assert bot._still([(plan(-9), 600, 0.8, 1)], 0, {}) == "dear"
    assert bot._still([(plan(9), 600, 0.8, 1)], 0, {}) == "taken"


def test_how_an_attack_ended():
    months = [month(1, group(1, 20, "attack", to=4), group(2, 20, "attack", to=5), group(3, 20, "attack", to=6), group(4, 20, "attack", to=7), group(5, 9, "meet"))]
    fight = lambda land, winner: SimpleNamespace(attacker=60, winner=winner, province=land)      # noqa: E731
    trace.settle(months, [fight(4, 60), fight(5, 0)], {60: SimpleNamespace(mine={4, 6})})
    assert [p.get("end") for p in months[0]["parties"]] == ["won", "lost", "walked in", "never arrived", None]


def test_soldier_months_by_quarter():
    months = [month(1, group(1, 20, "attack")), month(4, group(1, 15, "meet"), loose=[(7, "busy")]), month(12, group(1, 5, "meet"))]
    assert trace.causes(months) == {"attack": [20, 0, 0, 0], "meet": [0, 15, 0, 5], "loose busy": [0, 7, 0, 0]}


def test_what_a_cause_costs():
    """40 soldiers won one land. So 80 soldiers on the march cost two at most, and at least the one that was offered twice and never taken."""
    miss = [5, 1.0, 0.8, 0, 1, 300]
    months = [month(1, group(1, 40, "attack", to=4, end="won"), group(2, 20, "meet", now=miss)), month(2, group(2, 20, "meet", now=miss)),
              month(3, group(2, 40, "meet", now=[4, 1.0, 0.9, 0, 1, 300]), loose=[(20, "nobody")])]
    assert trace.cost(months) == {"meet": (0.8, 2.0), "loose nobody": (0, 0.5)}


def test_what_became_of_a_march():
    months = [month(4, group(1, 20, "meet", goal=4), group(2, 20, "meet", goal=4), group(3, 20, "meet", goal=4)),
              month(5, group(1, 20, "attack", to=4), group(2, 20, "meet", goal=5)), month(6, group(2, 20, "attack", to=5))]
    assert trace.plans_kept(months) == {"attacked the land it was for": 1, "attacked another land": 1, "never attacked": 1, "months on the way": 3}


def test_the_best_place_for_everybody():
    m = month(1, group(1, 40, "wait"), loose=[(30, "nobody"), (99, "gift")], need={"4": 30, "5": 0, "6": 35, "7": 20})
    assert trace.ideal(m) == 2 and trace.ideal(m, leaders=True) == 1


def test_the_report_reads_well():
    game = {"map": "map", "seed": 1, "trace": [month(1, group(1, 40, "attack", to=4, end="won", half=0.2), group(2, 20, "meet", goal=4, months=1), loose=[(9, "busy")])]}
    text = trace.report([game], {"top": {60}})
    assert "WITH A LEADER" in text and trace.LOOSE["busy"] in text and "won: 1" in text
    assert "marches to meet others, for 4" in trace.diary([game], 60) and "Nothing" in trace.report([], {})


@pytest.mark.skipif(bool(ready()), reason="needs Dominions 6 and a saved pretender")
def test_a_watched_bot_gives_the_same_orders(tmp_path):
    from copy import deepcopy

    from pforge.core.config import MapConfig
    from pforge.dominions import export
    from pforge.pipeline import forge_one
    from pforge.players.match import Match

    world = export(forge_one(MapConfig(seed=5, players=2, provinces_per_player=10, candidates=1, winter=False)), tmp_path / "maps", winter=False).folder
    match = Match.create(tmp_path / "game", world, [60, 63], seed=3, own_god=False)
    bots = {n: trace.Watched(STEWARD, n, {}) for n in (60, 63)}
    for _ in range(6):
        for n, bot in bots.items():
            plain, view, same = Bot(STEWARD, n, deepcopy(bot.memory)), match.view(n), match.view(n)
            plain.turn(view)
            bot.turn(same)
            notes = bot.month(same)
            assert bot.given == plain.given and bot.memory == plain.memory
            view.orders.write(tmp_path / "plain")
            same.orders.write(tmp_path / "watched")
            assert (tmp_path / "plain").read_bytes() == (tmp_path / "watched").read_bytes()
            assert sum(p["men"] for p in notes["parties"]) == sum(len(same.orders.army(c)) for c in same.orders.commanders)
            match.save(same)
        done = match.host(replays=False)
        for n, bot in bots.items():
            bot.learn(n, done.battles)
