"""The check of the bot's chance on its own armies. Nobody fights here, and nothing is read from recorded games."""
import random
from collections import Counter

import pytest

from claudeminions.battles.staged_battles import HEAD
from claudeminions.bot_lab import real_armies
from claudeminions.bot_lab.real_armies import MADE, REFUSED, Attack, Fought
from claudeminions.dominions import game_tables

try:
    game_tables.kind(18)
except Exception:                                                                                   # noqa: BLE001
    pytest.skip("needs Dominions 6", allow_module_level=True)


def attack(i, side=MADE, bot=0.9, true=0.5):
    return Attack("20 39 box 5 0 attack/closest led by 34", f"35: 18x{i + 1}", bot, true, side, "", True, 0, f"game {i % 12}", 61, 3, i, None)


def test_everybody_is_there_and_has_a_leader_with_room():
    men = {18: 41, 33: 30, 35: 2, 39: 17, 17: 9}
    army = real_armies.laid_out(men, [34, 35])
    assert Counter({k: sum(s.count for s in army.squads if s.kind == k) for k in men}) == men
    for i, leader in enumerate(army.leaders):
        under = army.squads[i::len(army.leaders)]
        assert len(under) <= HEAD and sum(s.count for s in under) <= game_tables.kind(leader).leads


def test_too_many_types_or_men_cannot_be_led():
    assert real_armies.laid_out(dict.fromkeys((17, 18, 19, 33, 39), 3), [34]) is None
    assert real_armies.laid_out({18: 1000}, [34]) is None


def test_half_is_refused_and_a_poor_tenth_is_made_up_for_by_the_others():
    lot = [attack(i, side, bot) for i in range(100) for side in (MADE, REFUSED) for bot in (0.55, 0.95)] + [attack(1, REFUSED, 0.05)]
    some = real_armies.draw(random.Random(1), lot, 101 * 2)
    assert Counter(a.side for a in some) == {MADE: 101, REFUSED: 101}
    assert Counter(a.bot for a in some if a.side == REFUSED)[0.05] == 1


def test_the_two_chances_are_judged_apart():
    lot = [Fought(attack(i), i // 12 % 2 == 0) for i in range(120)]
    [bot], [true] = (real_armies.table(lot, chance, "Tenths of the stated chance") for chance in ("bot", "true"))
    assert (bot.group, bot.verdict) == ("90 to 100%", "OFF") and (true.group, true.verdict) == ("50 to 60%", "not proven off")
