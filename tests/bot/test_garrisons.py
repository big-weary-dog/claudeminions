"""What we know about who stands in a land."""
import random
from collections import Counter
from types import SimpleNamespace

import pytest

from claudeminions.bot.decisions import learn_from_battles
from claudeminions.bot.decisions.temperament import STEWARD
from claudeminions.bot.questions import garrisons
from claudeminions.dominions import game_tables
from claudeminions.dominions.install import find_install


def _knows(*said, holder=0, first=1):
    row = None
    for turn, (units, margin) in enumerate(said, first):
        row = garrisons.report(row, holder, units, margin, turn)
    return row


def test_every_report_narrows_it_down():
    once, more = _knows((60, 50)), _knows((60, 50), (40, 50), (70, 50), (50, 50))
    assert more["high"] - more["low"] < once["high"] - once["low"]
    assert garrisons.estimate(more)[1] < garrisons.estimate(once)[1]
    assert garrisons.estimate(_knows((60, 30)))[1] < garrisons.estimate(once)[1]                # a scout inside sees better


def test_right_on_average_and_better_than_an_average():
    dice, new, old = random.Random(4), [], []
    for _ in range(400):
        true, said = dice.lognormvariate(4.06, 0.5), []
        for _ in range(4):
            said.append((round(true * dice.uniform(0.5, 1.5), -1), 50))
        new.append(garrisons.estimate(_knows(*said))[0] / true)
        old.append(sum(units for units, _ in said) / 4 / true)
    miss = lambda x: sum(abs(r - 1) for r in x) / len(x)                                                                    # noqa: E731
    assert abs(sum(new) / len(new) - 1) < 0.05 and miss(new) < 0.85 * miss(old)


def test_a_report_that_cannot_be_true_means_things_have_changed():
    assert _knows((40, 50), (40, 50), (150, 50))["looks"] == 1
    assert _knows((40, 50), (40, 50), (50, 50))["looks"] == 3
    assert garrisons.report(_knows((40, 50)), 60, 40, 50, 2)["looks"] == 1                      # another nation took it


def test_one_month_counts_once_and_armies_of_nations_are_averaged():
    row = _knows((40, 50))
    assert garrisons.report(row, 0, 60, 50, 1) == row
    assert garrisons.estimate(_knows((40, 50), (200, 50), holder=60)) == (120, 0.5)


@pytest.mark.skipif(find_install() is None, reason="reads the installed game")
def test_who_beat_us_is_counted_less_the_dead_and_those_who_ran():
    man, archer = 40, 17
    units = [SimpleNamespace(kind=man, number=n, owner=0) for n in range(10)] + [SimpleNamespace(kind=archer, number=n, owner=0) for n in range(10, 15)] \
        + [SimpleNamespace(kind=man, number=99, owner=60)]
    fight = SimpleNamespace(winner=0, attacker=60, defender=0, certain=True, units=units, rounds=[SimpleNamespace(deaths=[("x", 0, "", ""), ("x", 99, "", "")])],
                            leaders=[], ran=Counter({(game_tables.kind(archer).name, "defender"): 2, (game_tables.kind(man).name, "attacker"): 1}))
    row = garrisons.met(fight)
    assert row["kinds"] == {str(man): 9, str(archer): 3} and garrisons.estimate(row) == (12, 0.0)
    assert garrisons.report(row, 0, 10, 50, 5)["kinds"] and "kinds" not in garrisons.report(row, 0, 80, 50, 5)      # until reports say otherwise
    fight.winner = 60
    assert garrisons.met(fight) is None


@pytest.mark.skipif(find_install() is None, reason="reads the installed game")
def test_a_garrison_we_counted_is_not_guessed_from_our_defeat():
    """The strength of our lost army says something only about those whom the battle did not show."""
    units = [SimpleNamespace(kind=40, number=n, owner=0) for n in range(10)]
    fight = SimpleNamespace(province=7, sides=(60, 0), winner=0, attacker=60, defender=0, certain=True, units=units, leaders=[], rounds=[], ran=Counter())
    memory = {"sent": {"7": 9000}, "guard": {"7": 5000}}
    learn_from_battles.learn(memory, STEWARD, 60, [fight])
    assert "7" not in memory["guard"] and memory["seen"]["7"]["kinds"] == {"40": 10}
    fight.certain = False
    learn_from_battles.learn(memory, STEWARD, 60, [fight])
    assert memory["guard"]["7"] > 1000 and "7" not in memory["seen"]


def test_the_chance_we_gave_ourselves_is_kept_for_each_defeat_until_we_win_there():
    fight = SimpleNamespace(province=7, sides=(60, 0), winner=0, attacker=60, defender=0, certain=False, rounds=[])
    memory = {"promised": {"7": 0.9}}
    learn_from_battles.learn(memory, STEWARD, 60, [fight])
    memory["promised"] = {"7": 0.8}
    learn_from_battles.learn(memory, STEWARD, 60, [fight])
    assert memory["defeats"] == {"7": [0.9, 0.8]}
    fight.attacker, fight.defender = 0, 60                                                      # they came to us: that says nothing about our forecast
    learn_from_battles.learn(memory, STEWARD, 60, [fight])
    assert memory["defeats"] == {"7": [0.9, 0.8]}
    fight.attacker, fight.defender, fight.winner = 60, 0, 60
    learn_from_battles.learn(memory, STEWARD, 60, [fight])
    assert not memory["defeats"]


@pytest.mark.skipif(find_install() is None, reason="reads the installed game")
def test_a_garrison_is_leaderless_when_all_its_leaders_fell_or_ran():
    man, head = 40, 34
    who = lambda n, name, owner=0: SimpleNamespace(name=name, unit=SimpleNamespace(kind=head, number=n, owner=owner))                       # noqa: E731
    units = [SimpleNamespace(kind=man, number=n, owner=0) for n in range(10)] + [SimpleNamespace(kind=head, number=n, owner=0) for n in (20, 21)]
    fight = SimpleNamespace(winner=0, attacker=60, defender=0, certain=True, units=units, leaders=[who(20, "Odo"), who(21, "Bern"), who(30, "Ours", 60)],
                            rounds=[SimpleNamespace(deaths=[("x", 20, "", ""), ("x", 30, "", "")])], ran=Counter())
    assert garrisons.met(fight)["leaders"] == 1 and not garrisons.leaderless(garrisons.met(fight))
    fight.ran = Counter({("Bern the Commander", "attacker"): 1})
    assert garrisons.met(fight)["leaders"] == 1                                                 # a namesake of ours
    fight.ran = Counter({("Bern the Commander", "defender"): 1})
    row = garrisons.met(fight)
    assert row["leaders"] == 0 and garrisons.leaderless(row) and not garrisons.leaderless(row | {"holder": 60})
    assert garrisons.leaderless(garrisons.report(row, 0, 10, 50, 5)) and not garrisons.leaderless(garrisons.report(row, 0, 90, 50, 5))
    memory = {"seen": {"7": dict(row)}}
    fight.province = 7
    learn_from_battles.sighted(memory, fight)
    assert not garrisons.leaderless(memory["seen"]["7"])                                        # they held although nobody led them
    learn_from_battles.sighted(memory, fight)
    fight.leaders = []
    assert garrisons.leaders(fight) is None
