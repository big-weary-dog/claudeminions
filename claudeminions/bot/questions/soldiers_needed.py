"""How many soldiers we have a use for: enough to beat everybody whom our armies can get at, all at once, and no more.

Everything is on the scale of `unit_strength.worth`, where two of the same count double, so strengths can be added up.
"""
from __future__ import annotations

from . import army_future, fight_outcome, unit_strength

ODDS = 2.0                      # so much stronger than they are we want to be: `fight_outcome.odds_words` calls that a sure thing


def foes(view, dials) -> dict[int, float]:
    """Who stands in the lands beside ours that armies can walk into, and in the forts of others on our own land: {land: strength}."""
    near = {n for x in view.mine for n in view.near(x)} - set(view.mine)
    held = {n for n in view.mine if view.reports[n].fort and view.reports[n].fort_holder != view.orders.nation}
    return {n: fight_outcome.Foe.of(view, n, dials.unknown, dials.glance, dials.mage_fear).might for n in sorted(near | held)}


def lacking(view, dials) -> float:
    """The gold for the soldiers that we lack against all of them."""
    ours = sum(unit_strength.worth(k) * n for k, n in army_future.force(view).items())
    return max(0.0, ODDS * sum(foes(view, dials).values()) - ours) / unit_strength.WORTH_OF_GOLD
