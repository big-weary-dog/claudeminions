"""The odds calculator: who may stand there, who wins, and which of the two leaves us in doubt."""
import math
import random
import subprocess
import sys
from pathlib import Path

import pytest

from claudeminions.battles.battle_forecast import BEATEN, FORECASTS, KNOWN, TAUGHT
from claudeminions.battles.learned_fight import LEARNED
from claudeminions.bot.questions import attack_odds, garrisons, scouting
from claudeminions.bot_lab import army_drills, learn_odds, odds_calculator

NAMES = ("Militia", "Archer")
OURS = odds_calculator.army("40 39, 1 34")


def width(k):
    lot = scouting.few(scouting.sizes(k), 21)
    return (lot[-2] - lot[1]) / lot[10]


def test_the_ranges_hold_what_they_say_however_many_reports_there_are():
    dice = random.Random(3)
    for looks in (1, 2, 5):
        inside = 0
        for _ in range(600):
            true = dice.lognormvariate(4.13, scouting.WITHIN)       # around the 62 of such garrisons
            k = scouting.told([(10 * round(true * dice.uniform(0.5, 1.5) / 10), 50) for _ in range(looks)], NAMES)
            inside += 0.05 <= sum(w for n, w in scouting.sizes(k) if n < true) <= 0.95
        assert 0.86 <= inside / 600 <= 0.94


def test_more_reports_narrow_it_down():
    one, two, four = (scouting.told([(60, 50)] * n, NAMES) for n in (1, 2, 4))
    assert width(one) > width(two) > width(four)
    assert width(scouting.told([(60, 10)], NAMES)) < width(four)
    assert sum(w for _, w in scouting.sizes(four)) == pytest.approx(1)


def test_a_count_leaves_no_doubt_about_who_is_there():
    k = scouting.Known(1, 1, 1, NAMES, counted=((18, 40), (17, 10), (34, 2)))
    lot = scouting.possible(k)
    assert len(lot) == 1 and lot[0].units == 52 and lot[0].chiefs == ((34, 2),)
    assert attack_odds.chance(OURS.line, lot, 40).scouting == 0
    assert {round(g.units) for g in scouting.possible(scouting.told([(47, 0)], NAMES))} == {47}


def test_the_two_doubts_add_up_to_all_of_it():
    c = attack_odds.chance(OURS.line, scouting.possible(scouting.told([(60, 50)], NAMES)), 40)
    assert c.scouting > 0 and c.battle > 0
    assert c.scouting + c.battle == pytest.approx(c.win * (1 - c.win))


def test_the_bot_s_odds_and_curve_say_what_the_learned_fights_say():
    lot = scouting.possible(scouting.told([(60, 50)], NAMES))
    at, curve = attack_odds.reckoned(OURS.line, lot, 40)
    fights = LEARNED.fights(OURS.line, [g.line() for g in lot])
    assert curve.chance(at, men=40) == pytest.approx(sum(f.win for f in fights) / len(fights))
    assert curve.losses(at, men=40) == pytest.approx(sum(f.win * min(BEATEN, f.dead) + (1 - f.win) * BEATEN for f in fights) / len(fights))
    assert TAUGHT.curve.chance(at, men=40) == pytest.approx(curve.chance(at, men=40))           # so the dials mean what they did
    assert curve.chance(at / 1.5) < curve.chance(at) and curve.losses(at / 1.5) > curve.losses(at) and curve.toll(at / 1.5) > curve.toll(at)


def test_lost_battles_make_a_garrison_suspect_and_the_more_so_the_surer_we_were():
    lot = scouting.possible(scouting.told([(60, 50)], NAMES))
    chance = lambda *defeats: (lambda at, curve: curve.chance(at, men=40))(*attack_odds.reckoned(OURS.line, lot, 40, defeats=defeats))        # noqa: E731
    assert chance() > chance(0.9) > chance(0.9, 0.9) > chance(0.9, 0.9, 0.9)
    assert chance() - chance(0.5) < 0.02 and chance(0.99) < chance(0.9)
    assert attack_odds.suspicion([0.9]) < 0.1


def test_doubt_that_a_promise_already_held_is_not_counted_twice():
    """One garrison, a chance of 90% as we reckon it: what we promise falls with every defeat, and the doubt still grows as for three defeats at 90%."""
    k, so, no, promised = math.exp(attack_odds.FAR), attack_odds.STRONGER, 1 - attack_odds.STRONGER, []
    stronger = 0.9 / (0.9 + 0.1 * k)
    for _ in range(3):
        fear = so / (so + no)
        promised.append((1 - fear) * 0.9 + fear * stronger if promised else 0.9)
        so, no = so * (1 - stronger), no * 0.1
    assert promised[0] > promised[1] > promised[2]
    assert attack_odds.suspicion(promised) == pytest.approx(so / (so + no)) and attack_odds.suspicion(promised) > 0.7


@pytest.mark.parametrize("reports", [[(60, 50)], [(60, 50)] * 3, [(60, 10)], [(47, 0)]])
def test_another_look_takes_doubt_away_and_never_adds_any(reports):
    more = attack_odds.another(OURS.line, scouting.told(reports, NAMES), 40)
    assert 0 <= more.scouting <= more.now.scouting + 1e-9
    assert more.swing >= 0


def test_the_first_look_is_worth_the_most():
    assert attack_odds.first(OURS.line, 40).swing > attack_odds.another(OURS.line, scouting.told([(60, 50)], NAMES), 40).swing


def test_the_battle_alone_is_surer_of_itself_and_not_among_the_forecasts_for_scouted_armies():
    assert KNOWN.curve.steep > TAUGHT.curve.steep
    assert KNOWN not in FORECASTS.values()


def test_what_the_bot_was_told_is_found_again_from_a_record():
    low, high = garrisons.bounds(80, 50)[0], garrisons.bounds(50, 50)[1]
    middle, doubt = garrisons.between(low, high, 3)
    k = learn_odds.knew({"kinds": list(NAMES), "likely": round(middle, 1), "unsure": round(doubt, 3), "seen": 60})
    assert (k.low, k.high, k.looks, k.margin) == (low, high, 3, 50)


def test_a_grid_has_a_line_for_every_condition():
    foes = [odds_calculator.enemy(t) for t in ("40 30, 10 17", "about 50, 60: Militia, Archer", "nobody looked")]
    lines = odds_calculator.grid([OURS], foes, sizes=(10, 40), leaders=(1, 3), orders=("attack/closest", "hold and attack/closest"))
    assert len(lines) == 24
    few, many = (next(x for x in lines if x.ours.men == n).chance for n in (10, 40))
    assert few.win < many.win and few.scouting == 0
    assert odds_calculator.look(OURS, foes[0]) is None and odds_calculator.look(OURS, foes[1]).scouting > 0


def test_a_report_names_somebody():
    with pytest.raises(army_drills.DrillError):
        odds_calculator.enemy("about 50")


def test_the_command_prints_a_table():
    root = Path(__file__).resolve().parents[2]
    out = subprocess.run([sys.executable, str(root / "scripts/battle_odds.py"), "25 39", "about 50 +-10: Militia", "--sizes", "20", "40"],
                         capture_output=True, text=True, encoding="utf-8", check=True).stdout
    assert "about 50 +-10: Militia" in out and out.count("chance moves by") == 2
    assert "39 Heavy Infantry: Scale Mail Hauberk" in out and "34 Commander" in out


def test_a_name_that_fits_several_types_is_refused_and_they_are_listed():
    with pytest.raises(army_drills.DrillError) as e:
        odds_calculator.army("25 Heavy Infantry")
    assert "38 Heavy Infantry: Ring Mail Hauberk, Iron Cap, Shield; Spear" in str(e.value) and "39 Heavy Infantry" in str(e.value)
    assert odds_calculator.army("25 Warden of Avalon").types[0] == 65
