"""The scoreboard of how well the bot plays, on made-up games. Nothing here plays anything."""
from __future__ import annotations

import math
from types import SimpleNamespace

import pytest

from claudeminions.bot_lab import measured_game
from claudeminions.bot_lab.scoreboard import board, breakdowns, observations as obs, page as board_page, text
from claudeminions.bot_lab.scoreboard.certainty import Ob, change, found


def _game(seed: int, end: int = 14, tag: str = "now") -> dict:
    """Two nations of the top half and one of the hard ones, thirteen months of lands."""
    curves = {"70": [1] * 6 + [6] + [8] * 5 + [end], "80": [1] * 6 + [4] + [9] * 5 + [22], "61": [1, 1, 1]}
    rows = [{"nation": int(n), "month": m, "attacks": int(m in (3, 5)), "gold": 100, "left": 20, "forts done": 2, "forts building": 0, "scholars": 4,
             "research": 6, "commanders lost": int(m == 4), "circle": 4, "circle owned": 2, **({"end circle owned": 4} if m == 12 else {})}
            for n, c in curves.items() for m in range(1, len(c))]
    return {"map": "m", "seed": seed, "tag": tag, "curves": curves, "rows": rows, "fights": [], "stopped": "", "gaps": []}


@pytest.fixture(autouse=True)
def _no_game_needed(monkeypatch):
    monkeypatch.setattr(breakdowns, "_name", str)


def _number(report: dict, key: str) -> dict:
    return next(n for t in report["topics"] for n in t["numbers"] if n["key"] == key)


def test_a_start_is_one_case_however_many_nations_it_has():
    same = [Ob(str(s), s % 2, nation=n) for s in range(6) for n in range(10)]
    alone = [Ob(str(i), i // 10 % 2) for i in range(60)]
    assert found(same).value == found(alone).value == 0.5
    assert found(same).margin > 2 * found(alone).margin
    assert found(same[:40]).margin is None                      # four starts are too few to say


def test_a_change_is_paired_by_start():
    then = [Ob(str(s), 10 * s) for s in range(6)]
    now = [Ob(str(s), 10 * s + 1) for s in range(6)] + [Ob("new", 500)]
    gap, unsure = change(now, then)
    assert gap == 1 and unsure == pytest.approx(0) and found(then).margin > 10


def test_lands_count_the_top_half_and_nothing_for_who_was_wiped_out():
    report = board.board([_game(s) for s in range(6)] + [_game(s, 12, "old") for s in range(6)], "now", "old")
    assert _number(report, "top12")["value"] == 18 and _number(report, "all12")["value"] == 12
    assert _number(report, "top12")["change"] == 1 and _number(report, "top12")["verdict"] == "better"
    assert _number(report, "s_all")["value"] == pytest.approx(1 / 3)
    assert _number(report, "pace")["value"] == pytest.approx((5 + 3 - 1) / 15)      # the third lost its only land
    assert _number(report, "second")["value"] == pytest.approx((5 + 5 + obs.NEVER) / 3)    # the third nation was gone before month 5


def test_the_circle_is_taken_from_the_rows_and_from_the_end_of_the_year():
    game = _game(1)
    assert {o.nation: o.top for o in obs.circle(game, 6, None)} == {70: 2, 80: 2}     # who is gone has no rows, and here no map
    assert {o.nation: o.top for o in obs.circle(game, 12, None)} == {70: 4, 80: 4}


def test_gold_of_soldiers_that_attack_nobody_and_of_those_without_a_commander():
    trace = [{"nation": 70, "month": m, "parties": [{"why": "attack", "men": 30, "gold": 300}, {"why": "guard", "men": 2, "gold": 100}],
              "loose": [{"why": "nobody", "men": 40, "gold": 100}]} for m in (2, 3)]
    report = board.board([_game(s) | {"trace": trace} for s in range(6)], "now")
    assert _number(report, "idle")["value"] == 0.4 and _number(report, "leaderless")["value"] == 0.2
    assert "guards a fort" in text.text(report, deep=True)
    for t in (trace[0]["parties"], trace[0]["loose"], trace[1]["parties"], trace[1]["loose"]):
        for x in t:
            del x["gold"]                                       # recorded before the gold was noted
    assert _number(board.board([_game(1) | {"trace": trace}], "now"), "idle")["shown"] == "-"


def test_what_a_record_does_not_hold_is_a_dash():
    report = board.board([_game(s) for s in range(6)], "now")
    assert _number(report, "arms")["value"] is None and _number(report, "arms")["shown"] == "-"
    assert _number(report, "gold_land")["shown"] == "-" and _number(report, "gold")["shown"] == "20%"


def test_both_outputs_tell_which_way_is_better_and_lead_to_modules():
    report = board.board([_game(s) for s in range(6)], "now")
    short, long = text.text(report), text.text(report, deep=True)
    assert "decisions/choose_attacks.py" in short and "higher" in short and "lower" in short and "Lands by month" not in short and "Lands by month" in long
    page = board_page.html(report)
    assert page.count("<details") == len(report["topics"]) == 10
    assert "prefers-color-scheme:dark" in page and 'data-theme="dark"' in page and "<script" not in page and "http" not in page
    assert not math.isnan(_number(report, "top12")["margin"])


def test_a_game_notes_the_capital_s_circle_without_the_lands_no_army_can_enter():
    view = SimpleNamespace(home=1, links={1: [2, 3, 4]}, blocked={4}, mine={2})
    assert measured_game._home(view) == {"circle": 2, "circle owned": 1}     # a lost capital raises nothing
