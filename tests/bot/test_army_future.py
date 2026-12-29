"""What one more soldier is worth to the army that he joins."""
from collections import Counter
from types import SimpleNamespace

import pytest

from claudeminions.battles import quick_battle
from claudeminions.bot.questions import army_future, situation
from claudeminions.dominions import game_tables
from claudeminions.dominions.install import find_install

pytestmark = pytest.mark.skipif(find_install() is None, reason="reads the installed game")

ARCHER, WARRIOR, ICECLAD, MAMMOTH = 128, 131, 132, 419          # of Caelum
GLADIATOR, TRIARIUS = 12, 666                                   # of Pythium
CHIEF, SPEAR = 34, 28


@pytest.fixture(scope="module")
def lines():
    """One garrison of thirty spearmen."""
    return (tuple(quick_battle.drawn({SPEAR: 30}, {CHIEF: 1})),)


def per_gold(men, kinds, lines):
    adds = army_future.each(men, kinds, CHIEF, lines, {k: game_tables.gold(k) for k in kinds})
    return {k: x / game_tables.gold(k) for k, x in adds.items()}


def test_armour_is_worth_the_fights_that_its_bearer_lives_to_see(lines):
    """The buyer before this one counted every soldier as if he lasted equally long, and bought unarmoured Spire Horn Warriors all year."""
    win, (warriors, iceclads) = army_future._fight(((WARRIOR, 20.0), (ICECLAD, 10.0)), CHIEF, lines[0])
    assert win > 0.9 and iceclads > warriors + 0.1
    worth = per_gold({WARRIOR: 40}, (WARRIOR, ICECLAD, ARCHER), lines)
    assert worth[ICECLAD] > worth[WARRIOR] > worth[ARCHER]


def test_a_mammoth_is_no_match_for_iceclads_at_the_same_price(lines):
    worth = per_gold({ICECLAD: 20}, (ICECLAD, MAMMOTH), lines)
    assert worth[ICECLAD] > 2 * worth[MAMMOTH]


def test_who_goes_home_after_one_battle_is_worth_one_battle(lines):
    """The mark of the Gladiators was lost once in a rewrite: see "one-battle" in docs/bot/findings.md."""
    win, (gladiators, triarii) = army_future._fight(((GLADIATOR, 20.0), (TRIARIUS, 10.0)), CHIEF, lines[0])
    assert win > 0.9 and gladiators == 0 and triarii > 0.9


def test_a_big_force_goes_out_as_several_armies(lines):
    few, many = {WARRIOR: 40}, {WARRIOR: 200}
    assert army_future.armies(few, CHIEF, lines) == 1 < army_future.armies(many, CHIEF, lines)
    assert army_future.lands(many, CHIEF, lines) > army_future.lands(few, CHIEF, lines) > 0 == army_future.lands({}, CHIEF, lines)


def test_everybody_counts_who_can_march(monkeypatch):
    """Those with a commander, those without and those in the queues."""
    led, idle = [SimpleNamespace(kind=WARRIOR)] * 3, [SimpleNamespace(kind=ICECLAD)] * 2
    monkeypatch.setattr(situation, "led", lambda view, c: led)
    monkeypatch.setattr(situation, "idle_troops", lambda view, n: idle)
    view = SimpleNamespace(mine={1}, orders=SimpleNamespace(commanders=["c"], provinces={1: SimpleNamespace(troops=[(ICECLAD, 0), (ARCHER, 0)])}))
    assert army_future.force(view) == Counter({WARRIOR: 3, ICECLAD: 3, ARCHER: 1})
