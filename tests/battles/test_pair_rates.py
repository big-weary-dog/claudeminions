"""How fast a pair wears each other down: right in the directions that need no measuring."""
from __future__ import annotations

import numpy as np

from claudeminions.battles.fighter import fighter, stronger
from claudeminions.battles.pair_rates import CROWDS, FALLS, FIRST_TIRED, HEALTH, RESTED, ROUNDS, SECOND_TIRED, WOUNDS, pair_rates

HOPLITE, MILITIA, BARBARIAN = 40, 18, 139
EVEN = CROWDS.index((1, 1))


def test_every_crowd_and_round_is_counted_for_both():
    rates = pair_rates(fighter(HOPLITE), fighter(MILITIA))
    assert rates.shape == (3, len(CROWDS), ROUNDS, 2, 3)
    assert (rates[..., FALLS] <= rates[..., WOUNDS] + 1e-9).all()


def test_the_better_soldier_falls_less_and_the_crowded_more():
    falls = pair_rates(fighter(HOPLITE), fighter(MILITIA))[RESTED, ..., FALLS].sum(1)
    assert falls[EVEN, 0] < falls[EVEN, 1]
    assert falls[CROWDS.index((1, 3)), 0] > falls[EVEN, 0]


def test_the_tired_fall_faster():
    rates = pair_rates(fighter(HOPLITE), fighter(BARBARIAN))[:, EVEN, 5:, :, FALLS].sum(1)
    assert rates[FIRST_TIRED, 0] > rates[RESTED, 0]
    assert rates[SECOND_TIRED, 1] > rates[RESTED, 1]


def test_a_buff_goes_in():
    plain, buffed = (pair_rates(f, fighter(BARBARIAN))[RESTED, EVEN, :, 1, HEALTH].sum() for f in (fighter(HOPLITE), stronger(fighter(HOPLITE), 5)))
    assert buffed > plain


def test_nobody_leaves_a_gap():
    rates = pair_rates(fighter(HOPLITE), fighter(MILITIA))[RESTED, EVEN, :, 1, FALLS]
    assert np.ptp(rates[2:]) < rates.mean()                 # as many fall late as early, so the front stays full
