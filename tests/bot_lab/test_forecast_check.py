"""The check of the stated chance. Nobody fights here: results are thrown with dice."""
import json
import random
import sys
from collections import Counter
from types import SimpleNamespace

import pytest

from claudeminions.battles.staged_battles import Result
from claudeminions.bot_lab import forecast_check
from claudeminions.bot_lab.army_drills import Garrison
from claudeminions.dominions import game_tables

try:
    game_tables.kind(18)
except Exception:                                                                                   # noqa: BLE001
    pytest.skip("needs Dominions 6", allow_module_level=True)

PAIRS = forecast_check.draw(random.Random(3), 100)


def fought(wins, lot=PAIRS, times=40):
    """Every pair so many times, won with the chance that *wins* makes of the one said."""
    dice = random.Random(5)
    return [forecast_check.Judged(a, g, p, dice.random() < wins(p)) for a, g in lot for p in (forecast_check.said(a, g),) for _ in range(times)]


def test_the_pairs_are_spread_evenly_over_chances_and_sorts_of_troops():
    assert len({(a.key, g.key) for a, g in PAIRS}) == 100
    assert set(Counter(int(10 * forecast_check.said(a, g)) for a, g in PAIRS).values()) == {10}
    assert Counter(forecast_check.sort(s.kind) for a, _ in PAIRS for s in a.squads[:1]) == dict.fromkeys(forecast_check.SORTS, 20)
    kinds = Counter(forecast_check.main_soldier(g) for _, g in PAIRS)
    assert len(kinds) >= 20 and max(kinds.values()) <= 10


def test_everybody_can_be_led_and_no_caster_leads_on_either_side():
    for a, g in PAIRS:
        for i, leader in enumerate(a.leaders):
            assert sum(s.count for s in a.squads[i::len(a.leaders)]) <= game_tables.kind(leader).leads
        assert all(s.count for s in a.squads)
        assert not any(game_tables.kind(k).mage or game_tables.kind(k).priest for k in (*a.leaders, *g.chiefs))


def test_an_honest_forecast_passes_and_one_that_is_far_off_fails():
    assert forecast_check.judge(fought(lambda p: p)).right
    v = forecast_check.judge(fought(lambda p: min(1, p + 0.4) if p < 0.3 else p))
    assert v.right is False and {"0 to 10%", "10 to 20%", "20 to 30%", "typical error by type"} <= set(v.off)
    assert [x.group.strip() for x in v.tenths if x.verdict == "OFF"] == ["0 to 10%", "10 to 20%", "20 to 30%"]


def test_errors_that_cancel_in_every_tenth_fail_all_the_same():
    dice, some = random.Random(5), set(sorted({forecast_check.soldier(j) for j in fought(lambda p: p, times=1)})[::2])
    lot = [forecast_check.Judged(j.army, j.foe, 0.5, dice.random() < (0.8 if forecast_check.soldier(j) in some else 0.2)) for j in fought(lambda p: p)]
    v = forecast_check.judge(lot)
    assert abs(sum(j.won - j.said for j in lot)) / len(lot) < 0.1 and v.by_type > 0.25 and any("typical error by type" == x for x in v.off)


def test_a_group_is_off_only_beyond_ten_points_and_its_margin():
    def verdict(won, fights=400):
        return forecast_check.Line("", fights, 0.5, won, 0.05).verdict
    assert verdict(0.64) == verdict(0.36) == "not proven off" and verdict(0.66) == verdict(0.34) == "OFF" and verdict(0.9, 20) == "too few"


def test_garrisons_with_casters_have_no_say_and_too_few_fights_are_no_pass():
    priest = Garrison((240,), ((30, 10),))
    lot = fought(lambda p: p)
    wrong = [forecast_check.Judged(PAIRS[0][0], priest, 0.05, True)] * 500
    assert forecast_check.casters(priest) and forecast_check.judge(lot + wrong) == forecast_check.judge(lot)
    assert forecast_check.judge(lot[:90]).right is None and forecast_check.judge(wrong).right is None


def test_refused_fights_are_counted_by_cause_over_all_runs(tmp_path, capsys):
    import check_forecast
    men, none = Counter({39: 5}), Counter()
    fights = [Result(SimpleNamespace(winner=61, province=13, defender=d), fought=f, missing={"left": none, "right": m}, strangers={"left": none, "right": none})
              for d, f, m in ((50, {}, none), (0, {"left": men}, men))]
    place = SimpleNamespace(book=tmp_path / "book.jsonl", stage=SimpleNamespace(refused=fights))
    check_forecast.tell_refused(place)
    check_forecast.tell_refused(place)
    out = capsys.readouterr().out
    assert "4 tries refused so far" in out and "a nation held the land: 2, won 2" in out and "men missing on the right: 2, won 2" in out


def test_a_book_is_read_back_by_number_and_judged_with_today_s_forecast(tmp_path, monkeypatch, capsys):
    import check_forecast
    a, g = PAIRS[0]
    book = tmp_path / "book.jsonl"
    book.write_text(json.dumps({"army": a.key, "foe": g.key, "won": True, "lost": 0.1, "dominion": True}) + "\n")
    j, = forecast_check.read(book)
    assert (j.army, j.foe, j.won) == (a, g, True) and j.said == forecast_check.said(a, g)
    monkeypatch.setattr(sys, "argv", ["check_forecast.py", "judge", "--book", str(book)])
    with pytest.raises(SystemExit) as e:
        check_forecast.main()
    assert e.value.code == 2 and "Too few fights" in capsys.readouterr().out
