"""What the soldiers did all year: the notes must be right, and taking them must not change a single order."""
from types import SimpleNamespace

import pytest

from claudeminions.ai_wars.play import ready
from claudeminions.bot.bot_player import Bot
from claudeminions.bot.decisions.choose_attacks import Play
from claudeminions.bot.decisions.temperament import STEWARD
from claudeminions.bot_lab import soldier_trace


def group(who, men, why, now=(), **more):
    return {"who": who, "name": "Joe", "at": 3, "men": men, "leads": 80, "why": why, "to": 0, "goal": 0, "months": 0, "meet": 0, "free": 1, "now": list(now), "best": [], "passed": [], **more}


def month(n, *parties, loose=(), **more):
    return {"game": "map 1", "nation": 60, "month": n, "home": 1, "lands": 3, "gold": 0, "beside": [4, 5], "parties": list(parties), "heads": [], "need": {"4": 30, "5": 0},
            "loose": [{"at": 1, "men": k, "why": why, "home": True, "lost": 0, "nearest": 1, "mage": False, "since": n} for k, why in loose], **more}


def test_why_somebody_stands_still():
    plan = lambda worth, prize, win: Play(4, 3, frozenset({0}), 0, 1.0, worth, win, prize)       # noqa: E731
    assert soldier_trace._still([], None) == "other" and soldier_trace._still([], 0) == "none"
    assert soldier_trace._still([plan(9, 0, 0.9)], 0) == "rival"
    assert soldier_trace._still([plan(9, 600, 0.2)], 0) == "weak"
    assert soldier_trace._still([plan(-9, 600, 0.8)], 0) == "dear"
    assert soldier_trace._still([plan(9, 600, 0.8)], 0) == "taken"


def test_the_best_chance_for_each_land_that_was_weighed():
    play = lambda land, months, win, prize=600: Play(land, 3, frozenset({0}), months, 1.0, 9, win, prize)        # noqa: E731
    m = SimpleNamespace(tried=[play(4, 0, 0.2), play(4, 0, 0.45), play(4, 1, 0.9), play(6, 0, 0.3, 0), play(5, 2, 0.9)])
    assert soldier_trace._weighed(m) == [(4, 0.45), (6, 0.3)]


def test_which_lands_an_army_could_attack_alone_next_door_and_beyond():
    play = lambda land, win, meet=3, party=(0,), prize=600: Play(land, meet, frozenset(party), 0, 1.0, 9, win, prize)        # noqa: E731
    options = [play(4, 0.9), play(5, 0.2), play(8, 0.8), play(9, 0.8), play(9, 0.9, party=(0, 1)), play(10, 0.9, meet=4), play(11, 0.9, prize=0)]
    assert soldier_trace._reach(SimpleNamespace(near=lambda n: [4, 5]), 3, 0, options) == [2, 1, 2, 2]


def test_another_army_for_somebody_changes_only_that():
    view = SimpleNamespace(home=7, orders=SimpleNamespace(turn=3, army=lambda who: ["real"]))
    seen, joe, ann = soldier_trace.eyes(view, {1: ["other"]}), SimpleNamespace(number=1), SimpleNamespace(number=2)
    assert (seen.home, seen.orders.turn, seen.orders.army(joe), seen.orders.army(ann)) == (7, 3, ["other"], ["real"])
    assert view.orders.army(joe) == ["real"]


def test_how_an_attack_ended():
    months = [month(1, group(1, 20, "attack", to=4), group(2, 20, "attack", to=5), group(3, 20, "attack", to=6), group(4, 20, "attack", to=7), group(5, 9, "meet"))]
    fight = lambda land, winner: SimpleNamespace(attacker=60, defender=0, winner=winner, province=land)      # noqa: E731
    raid = SimpleNamespace(attacker=70, defender=60, winner=70, province=1, lost=lambda side: {"defender": 5, "attacker": 2}[side])
    soldier_trace.settle(months, [fight(4, 60), fight(5, 0), raid], {60: SimpleNamespace(mine={4, 6})})
    assert [p.get("end") for p in months[0]["parties"]] == ["won", "lost", "walked in", "never arrived", None]
    assert months[0]["raids"] == [{"at": 1, "foe": 70, "held": False, "lost": 5, "slain": 2}]


def test_soldier_months_by_quarter():
    months = [month(1, group(1, 20, "attack")), month(4, group(1, 15, "meet"), loose=[(7, "busy")]), month(12, group(1, 5, "meet"))]
    assert soldier_trace.causes(months) == {"attack": [20, 0, 0, 0], "meet": [0, 15, 0, 5], "loose busy": [0, 7, 0, 0]}


def test_what_a_cause_costs():
    """40 soldiers won one land. So 80 soldiers on the march cost two at most, and at least the one that was offered twice and never taken."""
    miss = [5, 1.0, 0.8, 0, 1, 300]
    months = [month(1, group(1, 40, "attack", to=4, end="won"), group(2, 20, "meet", now=miss)), month(2, group(2, 20, "meet", now=miss)),
              month(3, group(2, 40, "meet", now=[4, 1.0, 0.9, 0, 1, 300]), loose=[(20, "nobody")])]
    assert soldier_trace.cost(months) == {"meet": (0.8, 2.0), "loose nobody": (0, 0.5)}


def test_what_became_of_a_march():
    months = [month(4, group(1, 20, "meet", goal=4), group(2, 20, "meet", goal=4), group(3, 20, "meet", goal=4)),
              month(5, group(1, 20, "attack", to=4), group(2, 20, "meet", goal=5)), month(6, group(2, 20, "attack", to=5))]
    assert soldier_trace.plans_kept(months) == {"attacked the land it was for": 1, "attacked another land": 1, "never attacked": 1, "months on the way": 3}


def test_the_best_place_for_everybody():
    m = month(1, group(1, 40, "wait"), loose=[(30, "nobody"), (99, "gift")], need={"4": 30, "5": 0, "6": 35, "7": 20})
    assert soldier_trace.ideal(m) == 2 and soldier_trace.ideal(m, leaders=True) == 1


def test_the_report_reads_well():
    game = {"map": "map", "seed": 1, "trace": [month(1, group(1, 40, "attack", to=4, end="won", half=0.2), group(2, 20, "meet", goal=4, months=1), loose=[(9, "busy")])]}
    text = soldier_trace.report([game], {"top": {60}})
    assert "WITH A LEADER" in text and soldier_trace.LOOSE["busy"] in text and "won: 1" in text
    assert "marches to meet others, for 4" in soldier_trace.diary([game], 60) and "Nothing" in soldier_trace.report([], {})


@pytest.mark.game
@pytest.mark.skipif(bool(ready()), reason="needs Dominions 6 and a saved pretender")
def test_a_watched_bot_gives_the_same_orders(tmp_path):
    from copy import deepcopy

    from claudeminions.map_maker.world.config import MapConfig
    from claudeminions.dominions import export
    from claudeminions.map_maker.make_map import forge_one
    from claudeminions.dominions.hosted_game import Match

    world = export(forge_one(MapConfig(seed=5, players=2, provinces_per_player=10, candidates=1, winter=False)), tmp_path / "maps", winter=False).folder
    match = Match.create(tmp_path / "game", world, [60, 63], seed=3, own_god=False)
    bots, watches = {n: Bot(STEWARD, n, {}) for n in (60, 63)}, {n: soldier_trace.Watch() for n in (60, 63)}
    for _ in range(6):
        for n, bot in bots.items():
            plain, view, same = Bot(STEWARD, n, deepcopy(bot.memory)), match.view(n), match.view(n)
            plain.turn(view)
            bot.turn(same)
            notes = watches[n].month(bot.month)
            assert bot.month.given == plain.month.given and bot.memory == plain.memory
            view.orders.write(tmp_path / "plain")
            same.orders.write(tmp_path / "watched")
            assert (tmp_path / "plain").read_bytes() == (tmp_path / "watched").read_bytes()
            assert sum(p["men"] for p in notes["parties"]) == sum(len(same.orders.army(c)) for c in same.orders.commanders)
            match.save(same)
        done = match.host(replays=False)
        for n, bot in bots.items():
            bot.learn(n, done.battles)
