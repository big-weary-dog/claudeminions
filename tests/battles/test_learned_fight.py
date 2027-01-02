"""What the bot learned from staged fights. How right it is says scripts/learn_fights.py; here is only what must never break."""
import numpy as np
import pytest

from claudeminions.battles import fight_traits
from claudeminions.battles.learned_fight import LEARNED, LearnedFight, Outdated
from claudeminions.battles.quick_battle import Ground, chief, drawn, wild
from claudeminions.dominions import game_tables
from claudeminions.dominions.install import find_install

pytestmark = pytest.mark.skipif(find_install() is None, reason="reads the installed game")
CAPTAIN, HEAVY, MILITIA, ARCHER = 34, 38, 18, 17
STAG, WISDOM = 3692, 600       # the Great Stag, and the Titan of War and Wisdom in his armour
GARRISON = [wild(MILITIA, 25), wild(ARCHER, 20), chief(CAPTAIN, 3)]


def army(men, chiefs=1):
    return drawn({HEAVY: men}, {CAPTAIN: chiefs})


def test_more_soldiers_win_more_and_lose_less():
    few, some, many = (LEARNED.fight(army(n, max(1, n // 40)), GARRISON) for n in (6, 30, 120))
    assert few.win < 0.2 < some.win < many.win and many.win > 0.9
    assert many.dead < some.dead


def test_a_fight_says_the_same_alone_and_among_others():
    easy = [wild(MILITIA, 6), chief(CAPTAIN)]
    both = LEARNED.fights(army(25), [GARRISON, easy])
    assert both[0] == pytest.approx(LEARNED.fight(army(25), GARRISON), abs=1e-5) and both[1].win > both[0].win


def test_nobody_to_fight_and_nobody_to_send():
    assert LEARNED.fight(army(5), [chief(CAPTAIN)]).win > 0.99 and LEARNED.fight([chief(CAPTAIN)], GARRISON).win < 0.01


def test_every_number_has_a_name():
    row = fight_traits.numbers(army(20), GARRISON)
    assert len(row) == len(fight_traits.NAMES) == len(set(fight_traits.NAMES)) and np.isfinite(row).all()


def test_nets_taught_with_other_numbers_are_refused(tmp_path):
    with np.load(LEARNED.file) as d:
        np.savez(tmp_path / "old.npz", **{**d, "names": d["names"][::-1]})
    with pytest.raises(Outdated):
        LearnedFight(tmp_path / "old.npz").fight(army(5), GARRISON)


def test_a_land_without_our_dominion_is_harder_to_take():
    fight = army(30), [wild(286, 3), wild(287, 25)]
    here, there = (LEARNED.fight(*fight, Ground(dominion=d)).win for d in (1, -1))
    assert here > there


def test_mages_without_soldiers_still_fight():
    """An Illusionist conjures an army at the start of every fight."""
    assert LEARNED.fight(army(8), [chief(341)]).win < 0.9


def test_the_beasts_that_appear_beside_a_god_fight_too():
    """The Great Stag comes with 2d6 of them. Without them the forecast said 23% less than came."""
    beasts, n = game_tables.kind(STAG).appearing[0]
    assert n == 7 and fight_traits._soldiers(tuple(drawn({STAG: 1}, {}))) == {STAG: 1, beasts: 7}


def test_who_wears_much_tires_in_a_long_fight():
    tired = fight_traits.NAMES.index("ours: tired")
    few, many = (fight_traits.numbers(drawn({WISDOM: 1}, {}), [wild(MILITIA, n)])[tired] for n in (5, 60))
    assert few < many
    assert game_tables.kind(WISDOM).tires > game_tables.kind(STAG).tires
