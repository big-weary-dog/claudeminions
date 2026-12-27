"""The report of a recorded game: bot_lab/game_report.py."""
from types import SimpleNamespace

import pytest

from claudeminions.bot_lab import game_report


def army(who, men, why, at=1, to=0, goal=0, end=None, half=0.0, now=None):
    return {"who": who, "name": f"n{who}", "at": at, "men": men, "health": 1.0, "why": why, "to": to, "goal": goal, "now": now, "best": None, "passed": [], "half": half, "end": end}


def month(number, lands, parties, **more):
    return {"nation": 60, "month": number, "home": 1, "lands": lands, "beside": [2, 3], "parties": parties, "loose": [], "hired": [], "need": {"2": 20}, **more}


def fight(number, won, ours, odds=0.9, **more):
    return {"nation": 60, "foe": 0, "won": won, "month": number, "ours": ours, "theirs": {"18": 30}, "chiefs": [], "fell": {}, "odds": odds, "seen": 30, "likely": 28.0, "kinds": [], **more}


def game(months, fights, curve):
    row = {"nation": 60, "gold": 400, "left": 300, "soldiers": 100, "forts done": 1, "forts building": 0, "scholars": 1, "research": 0, "army": 30}
    return {"map": "m", "seed": 1, "settings": {}, "curves": {"60": curve}, "rows": [{**row, "month": m["month"]} for m in months], "fights": fights, "trace": months}


def test_armies_who_attack_together_are_one():
    found = game_report.armies(month(1, 1, [army(1, 10, "attack", to=2, goal=2, now=[2, 9, .8, 1, 2, 5]), army(2, 5, "attack", to=2, goal=2), army(3, 40, "shuffle", to=3), army(4, 3, "shuffle", to=3)]))
    assert [(a["men"], len(a["who"]), a["chance"]) for a in found] == [(15, 2, .8), (40, 1, None), (3, 1, None)]


def test_an_old_record_gets_its_lands_from_the_attacks_that_were_won():
    first = month(1, 1, [army(1, 10, "attack", to=2, goal=2, end="won"), army(2, 25, "attack", to=3, goal=3, end="lost")])
    told = game_report.chapters(game([first, month(2, 2, [])], [fight(1, False, {"18": 25}), fight(1, True, {"18": 10})], [1, 2, 2]), 60, {})
    assert [m["mine"] for m in told] == [[1], [1, 2]] and all(m["sure"] for m in told)
    assert [(f["land"], f["won"]) for f in told[0]["fights"]] == [(3, False), (2, True)]


def test_a_new_record_says_where_the_fight_was_and_what_was_scouted():
    sight = {"mine": {"1": {"fort": True}}, "near": {"2": {"holder": 0, "seen": 30, "kinds": ["Militia"], "guess": 28, "throne": True, "fort": False}}, "rivals": {}, "income": 250}
    told = game_report.chapters(game([month(1, 1, [army(1, 10, "attack", to=2, goal=2, end="won")], sight=sight)], [fight(1, True, {"18": 10}, land=2, rounds=9, slain=4)], [1, 2]), 60, {})[0]
    assert (told["fights"][0]["land"], told["fights"][0]["rounds"], told["income"], told["after"]) == (2, 9, 250, 2)
    assert (told["near"][0]["seen"], told["near"][0]["throne"], told["near"][0]["need"], told["near"][0]["taken"]) == (30, True, 20, True)


def test_every_land_that_was_weighed_shows_its_chance():
    """Also those that nobody would attack; an older record only knows the attacks worth making."""
    lands = lambda **more: {x["land"]: x["chance"] for x in game_report.chapters(game([month(1, 1, [], **more)], [], [1, 1]), 60, {})[0]["near"]}       # noqa: E731
    worth_making = {"as is": [[2, .8]]}
    assert lands(more=worth_making, weighed=[[2, .8], [3, .1]]) == {2: .8, 3: .1}
    assert lands(more=worth_making) == {2: .8, 3: None}


def test_what_is_worth_a_look():
    lot = month(1, 1, [army(1, 40, "shuffle", to=3), army(2, 30, "attack", to=2, half=.95), army(3, 5, "weak")])
    said = game_report.notes(lot, {"gold": 400, "left": 300}, game_report.armies(lot))
    assert [s.split()[0] for s in said] == ["40", "1", "300"]
    assert not game_report.notes(month(1, 1, []), {"gold": 400, "left": 20}, [])


@pytest.mark.parametrize("far, goes", [(95, [True, False]), (30, [False, False])])
def test_a_map_that_goes_round(far, goes):
    assert game_report.round_world(SimpleNamespace(size=(100, 100), middles={1: (5, 50), 2: (far, 50)}), {1: [2], 2: [1]}) == goes
