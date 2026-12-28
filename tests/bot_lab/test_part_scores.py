"""The scoreboard, on made-up fights and games. Nothing here plays anything."""
from __future__ import annotations

import json
import math
from dataclasses import asdict

import numpy as np
import pytest

from claudeminions.battles.staged_battles import StageError, mark
from claudeminions.bot_lab import army_drills
from claudeminions.bot_lab.part_scores import games, odds, table
from claudeminions.bot_lab.part_scores.table import Cases, Row, average, bands, compare, gap, held_out, skill
from claudeminions.dominions import game_tables


def _report(*rows: Row) -> dict:
    return {"rows": [asdict(r) for r in rows], "staged": [], "real": [], "stated": [], "rivals": [], "bot": "", "before": "",
            "whole": {}, "files": {}, "missing": [list(x) for x in table.NOT_MEASURED]}


def test_skill_is_one_for_a_prophet_nothing_for_the_average_and_negative_for_bluster():
    y, w = np.array([1, 1, 1, 0.0]), np.ones(4)
    mean = np.full(4, 0.75)
    assert skill(y, y, mean)(w) == 1
    assert skill(mean, y, mean)(w) == 0
    assert skill(1 - y, y, mean)(w) < 0


def test_two_in_three_is_honest_only_if_two_in_three_are_won():
    p, won, all_won = np.full(300, 0.66), np.array([1, 1, 0.0] * 100), np.ones(300)
    assert gap(p, won)(np.ones(300)) < 0.01 < 0.3 < gap(p, all_won)(np.ones(300))
    middle, third = bands(p, won)
    assert (middle["from"], middle["to"], middle["fights"]) == (0.3, 0.7, 300)
    assert (third["from"], third["to"]) == table.TWO_THIRDS and third["won"] == pytest.approx(2 / 3)


def test_every_chance_falls_into_one_band():
    p = np.array([0, 0.05, 0.1, 0.3, 0.7, 0.9, 1])
    assert sum(b["fights"] for b in bands(p, np.ones(7)) if (b["from"], b["to"]) != table.TWO_THIRDS) == 7


def test_fights_of_one_group_are_held_out_together():
    c = Cases(i // 5 for i in range(200))
    assert all(len(set(c.folds()[c.group == g])) == 1 for g in range(40))
    assert len(set(c.folds())) == table.FOLDS


def test_odds_held_out_do_not_know_their_own_result():
    y = np.array([1.0] * 10 + [0.0] * 10)
    p = held_out([], y, np.arange(20) // 10)
    assert p[:10].max() < 0.05 and p[10:].min() > 0.95         # each half only knows the other


def test_related_fights_make_a_score_less_sure():
    won = np.repeat([0, 1.0] * 20, 10)
    alone, together = Cases(range(400)).row("a", "b", average(won)), Cases(np.arange(400) // 10).row("a", "b", average(won))
    assert alone.score == together.score == 0.5
    assert together.unsure > 2 * alone.unsure


def test_a_handful_of_games_is_trusted_less_and_two_not_at_all():
    assert table._wide(3) > table._wide(10) > table._wide(1000) > 1.9
    assert math.isnan(table._wide(2))


def test_only_a_clear_miss_is_marked_as_short():
    assert Row("a", "b", 0.5, target=0.9, unsure=0.1).short
    assert not Row("a", "b", 0.5, target=0.9, unsure=0.5).short
    assert Row("a", "b", 0.5, target=0.1, unsure=0.1, up=False).short
    assert not Row("a", "b", 0.5, target=0.9, unsure=math.nan).short


def test_a_change_on_the_same_cases_is_seen_through_their_luck():
    luck, c = np.random.default_rng(0).random(60), Cases(range(60))
    old, new = c.row("a", "b", average(luck)), c.row("a", "b", average(luck + 0.02))
    assert new.unsure > 0.02                                    # by itself the score could not tell
    assert compare(_report(new), _report(old))[0].endswith("better")
    assert compare(_report(old), _report(new))[0].endswith("worse")
    assert compare(_report(old), _report(old)) == []


def test_other_cases_are_compared_with_care():
    a, b = Cases(range(30)), Cases(range(100, 130))
    x = np.arange(30.0)
    line, = compare(_report(a.row("a", "b", average(x))), _report(b.row("a", "b", average(x + 1))))
    assert "other cases" in line and line.endswith("no clear difference")


def test_same_soldiers_under_other_orders_show_what_could_go_either_way(monkeypatch):
    monkeypatch.setattr(odds, "squads", lambda text: [army_drills.Squad(5, 5, order=text)])
    fights = [{"army": str(i), "foe": foe, "won": won} for foe, results in (("x", [1, 1, 1, 1, 0]), ("y", [1] * 5), ("z", [1, 0])) for i, won in enumerate(results)]
    assert list(table.same_soldiers(fights)) == [2] * 5 + [1] * 5 + [0] * 2


def test_groups_of_nations_are_fixed_and_apart():
    from claudeminions.bot_lab import measured_game
    everyone = {n for game in measured_game.NATIONS for n in game}
    assert not set(measured_game.LEADERS) & set(measured_game.HARD) and set(measured_game.LEADERS) | set(measured_game.HARD) <= everyone
    assert [table.group(n) for n in (measured_game.LEADERS[0], measured_game.HARD[0], 68)] == ["top half", "hard to play", "middle"]


def test_half_written_records_are_passed_over(tmp_path):
    (tmp_path / "drills").mkdir()
    (tmp_path / "expansion").mkdir()
    (tmp_path / "drills" / "a.jsonl").write_text('{"won": 1}\n{"wo', "utf-8")
    (tmp_path / "expansion" / "g.json").write_text(json.dumps({"dials": {"land": 1}, "games": [{"seed": 1}]}), "utf-8")
    (tmp_path / "expansion" / "h.json").write_text('{"games": [', "utf-8")
    r = table.read(tmp_path)
    assert r.files == {"a": 1, "g": 1} and r.drills == [{"won": 1, "book": "a"}] and r.games == [{"seed": 1, "tag": "g", "dials": {"land": 1}}]


def test_books_of_unlike_stages_are_not_scored_together(tmp_path):
    (tmp_path / "drills").mkdir()
    for name, stage in (("a", {}), ("b", mark())):
        (tmp_path / "drills" / f"{name}.jsonl").write_text(json.dumps({"won": 1, **stage}), "utf-8")
    with pytest.raises(StageError, match="unlike stages"):
        table.read(tmp_path)


def test_the_page_marks_what_is_fitted_proposed_or_missing():
    text = table.page(_report(Row("Odds", "skill", 0.1, 0.0, 0.5, 9, 0.1, fitted=True), Row("Whole bot", "lands", 9.0, None, 12, 3, math.nan, "{:.1f}", ours=False)))
    assert "skill *" in text and "50%? !" in text and "Not measured" in text and "Losses in real attacks" in text
    assert "?" in next(x for x in text.splitlines() if x.startswith("Whole bot"))


def _game(lands: dict[int, int], seed: int = 1) -> dict:
    fight = {"foe": 0, "won": True}
    rows = [{"nation": n, "month": m, "attacks": 1, "idle": "", "soldiers": 100, "gold": 200, "left": 20} for n in lands for m in range(1, 13)]
    return {"map": "m", "seed": seed, "curves": {str(n): [1] * 12 + [x] for n, x in lands.items()}, "rows": rows, "fights": [fight]}


def test_the_headline_counts_only_the_top_half_of_nations(monkeypatch):
    monkeypatch.setattr(games, "_name", str)
    played = [{**_game({70: 14, 61: 4, 68: 9}, seed), "tag": "now", "dials": {}} for seed in range(3)]
    rows, more = table.bot(played, "now")
    lands = {r.measure: r.score for r in rows if r and r.part == "Whole bot"}
    assert lands["LANDS AFTER 12 MONTHS, TOP HALF OF NATIONS"] == 14 and lands["lands after 12 months, hard to play"] == 4
    assert lands["lands after 12 months, all"] == 9
    assert [n for n, *_ in more["nations"]] == ["61", "68", "70"]


def test_a_real_attack_is_judged_by_what_the_bot_acts_on():
    try:
        game_tables.kind(18)
    except Exception:                                                                               # noqa: BLE001
        pytest.skip("needs Dominions 6")
    foe = army_drills.garrisons()[0]
    kinds = [game_tables.kind(k).name for k, _ in foe.troops]
    fight = {"foe": 0, "ours": {"18": 60}, "theirs": {str(k): n for k, n in foe.troops}, "chiefs": {}, "seen": 20, "kinds": kinds, "won": True}
    many, few = table.attack(fight), table.attack({**fight, "ours": {"18": 6}})
    assert many["men"] == 60 and many["there"] == sum(n for _, n in foe.troops)
    assert 0 < table.stated(few) < table.stated(many) < 1
    assert table.stated(many, nation=True) < table.stated(many)       # a nation is a harder enemy


def test_today_s_settings_are_the_steward_s_own_versions_too():
    def run(tag, talk):
        return {"tag": tag, "dials": {"talk": talk}, "curves": {"5": [1] * (table.YEAR + 1)}}
    assert table.current([run("quiet", "silent"), run("chatty", "moody")]) == "quiet"
