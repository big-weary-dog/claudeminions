"""One square against another: right at the ends, where no luck helps, and every buff in its right direction."""
from __future__ import annotations

import pytest

from claudeminions.battles import fighter as f
from claudeminions.battles.square_matchup import matchup

INFANTRY, MILITIA = f.fighter(40), f.fighter(18)
TIRELESS = f.each(INFANTRY, lambda b: b._replace(tiring=0))


def test_who_cannot_be_hit_loses_only_to_a_crowd():
    nimble = f.nimbler(TIRELESS, 16)
    alone, crowded = matchup(nimble, MILITIA, (1, 1)), matchup(f.nimbler(TIRELESS, 9), MILITIA, (1, 12))
    assert alone.win > 0.98 and alone.left > 0.95
    assert crowded.lose > 0.5 and crowded.why == "crowding"


def test_who_cannot_be_wounded_does_not_lose():
    assert matchup(f.tougher(TIRELESS, 40), MILITIA, (1, 6)).lose < 0.05


def test_tiredness_brings_him_down():
    slow = f.each(f.nimbler(INFANTRY, 8), lambda b: b._replace(tiring=20, weapons=()))
    fight = matchup(slow, MILITIA, (1, 1))
    assert fight.lose > 0.9 and fight.why == "tiredness"


def test_nobody_wins_if_nobody_can_hurt():
    harmless = f.each(INFANTRY, lambda b: b._replace(weapons=()))
    fight = matchup(harmless, harmless)
    assert fight.neither == 1 and fight.why == "time" and fight.left == 1


def test_even_sides_win_as_often_as_they_lose():
    fight = matchup(INFANTRY, INFANTRY, games=2000)
    assert fight.win == pytest.approx(fight.lose, abs=0.06)
    assert fight.win + fight.lose + fight.neither == pytest.approx(1)


@pytest.mark.parametrize("buff", [lambda x: f.nimbler(x, 4), lambda x: f.better_at_arms(x, 4), lambda x: f.stronger(x, 4), lambda x: f.tougher(x, 6),
                                  lambda x: f.larger(x, 0.5), lambda x: f.regenerating(x, 0.2), lambda x: f.living_again(x), f.ethereal, f.quickened,
                                  lambda x: f.awesome(x, 4)])
def test_every_buff_helps(buff):
    assert matchup(buff(INFANTRY), INFANTRY).share > matchup(INFANTRY, INFANTRY).share + 0.1


def test_the_timid_run_from_the_fearsome_and_the_fearless_do_not():
    dreadful = f.each(f.fighter(40), lambda b: b._replace(health=400, weapons=()))._replace(fear=20)
    timid, fearless = (f.each(TIRELESS, lambda b: b._replace(morale=m)) for m in (8, 30))
    fight = matchup(dreadful, timid, (1, 6))
    assert fight.win > 0.95 and fight.why == "fear" and fight.rounds < 10
    assert matchup(dreadful, fearless, (1, 6)).win == 0


def test_rage_protects():
    calm = f.each(TIRELESS, lambda b: b._replace(health=60, defence=0, parry=0, weapons=()))
    raging = f.each(calm, lambda b: b._replace(rage=5, morale=29))
    assert matchup(raging, MILITIA, (1, 3)).rounds > 1.5 * matchup(calm, MILITIA, (1, 3)).rounds


def test_nobody_charges_at_a_flier():
    giant = f.each(TIRELESS, lambda b: b._replace(health=60, defence=0, parry=0, weapons=()))
    knight = f.fighter(22)
    assert matchup(giant._replace(flies=True), knight, (1, 2)).rounds > matchup(giant, knight, (1, 2)).rounds
