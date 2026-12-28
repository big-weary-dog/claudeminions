import json

import pytest

from claudeminions.battles.battle_forecast import KNOWN, Curve, taught
from claudeminions.battles.unit_lessons import OURS, Trait
from claudeminions.bot_lab import learn_staged_fights

ARMY = "20 {} box 14 0 attack/closest led by 34 as our bot orders against 34"
SPEAR, HEAVY = 38, 40


def fights(path, drawn="garrison"):
    """One type of ours always wins and the other always loses, whatever the forecast says."""
    rows = [{"army": ARMY.format(kind), "foe": f"34: 22x{n}", "told": [[22, n * 1.2, False], [34, 2, True]], "won": kind == HEAVY, "lost": 0.1 if kind == HEAVY else 0.8,
             "drawn by": drawn} for n in range(10, 50) for kind in (SPEAR, HEAVY)]
    path.write_text(json.dumps(rows))
    return path


def test_new_fights_move_the_types_that_fought_and_leave_the_others_nearly_alone(tmp_path):
    lot = learn_staged_fights.read(fights(tmp_path / "x.json"))
    new = taught(learn_staged_fights.learn(lot, KNOWN))
    said = {kind: [new(f.ours, f.theirs).win for f in lot if f.ours[0].kind == kind] for kind in (SPEAR, HEAVY)}
    assert min(said[HEAVY]) > max(said[SPEAR])
    was, now = (x.lessons.table for x in (KNOWN, new))
    assert set(was) <= set(now) and now[Trait(OURS, HEAVY)].fights == was[Trait(OURS, HEAVY)].fights + 40


def test_reports_teach_only_from_fights_drawn_by_reports(tmp_path):
    assert not learn_staged_fights.read(fights(tmp_path / "x.json"), told=True)
    lot = learn_staged_fights.read(fights(tmp_path / "y.json", "report"), told=True)
    assert len(lot) == 80 and lot[0].theirs[0].count == pytest.approx(12)


def test_a_large_army_loses_a_larger_share_and_a_close_defeat_a_smaller_one():
    c = Curve(size=0.2, spared=0.5)
    assert c.toll(1, 10) < c.toll(1, 30) < c.toll(1, 90)
    assert c.wreck(1) < c.wreck(0.5) <= 1
    assert Curve().wreck(2) == Curve().beaten


def test_a_table_from_recorded_attacks_alone_says_what_it_drops(tmp_path):
    learned, plain = tmp_path / "learned.json", tmp_path / "plain.json"
    learned.write_text('{"made from": "9 attacks; then 5 staged fights", "lessons": []}')
    plain.write_text('{"made from": "9 attacks", "lessons": []}')
    assert "learn_staged_fights.py" in learn_staged_fights.left_out(learned) and not learn_staged_fights.left_out(plain)
