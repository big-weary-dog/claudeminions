"""The search has to find what really helps through a lot of luck, and must not see what is not there."""
from __future__ import annotations

import random

from pforge.players import tuning
from pforge.players.bots import STEWARD
from pforge.players.brain.temper import setting, tuned
from pforge.players.dials import KNOBS


def _made_up(games: int, truth, seed: int = 1) -> list[tuning.Trial]:
    """Trials as the search would run them, from a world where we know what every setting is worth."""
    dice, found, model = random.Random(seed), [], None
    level = {n: dice.gauss(8, 2) for n in range(18)}
    for g in range(games):
        if g >= 10 and g % 10 == 0:
            model = tuning.Model(found, STEWARD)
        for n, s in tuning.plan([6 * (g % 3) + i for i in range(6)], model, dice).items():
            found.append(tuning.Trial(n, "abc"[g // 3 % 3], g, s, level[n] + truth(s) + dice.gauss(0, 2.5), 1, 0))
    return found


def _truth(s: dict) -> float:
    nerve, month = s.get("nerve", STEWARD.nerve), s.get("fort_month", STEWARD.dials.fort_month)
    return -4 * ((nerve - 1.6) ** 2 - 0.16) + 0.15 * (month - 7) - 1.5 * (s.get("stance") == "attack")


def test_settings_reach_the_temper_and_its_dials():
    changed = tuned(STEWARD, {"nerve": 1.5, "fort_month": 10})
    assert (changed.nerve, changed.dials.fort_month) == (1.5, 10) and STEWARD.dials.fort_month != 10
    assert tuned(STEWARD, {}) == STEWARD
    dice = random.Random(1)
    for k in KNOBS:                                             # every knob exists, and what we play now is within its range
        now = setting(STEWARD, k.name)
        assert now in k.words if k.words else k.low <= now <= k.high
        assert isinstance(k.draw(dice), type(now)) or isinstance(now, (int, float))


def test_the_search_finds_what_helps():
    gains = []
    for world in range(1, 5):                                   # one world alone can be a lucky or an unlucky draw
        found = _made_up(240, _truth, world)
        best = tuning.Model(found, STEWARD).best()
        assert 1.4 <= best["nerve"] <= 1.8 and best["fort_month"] >= 10 and "stance" not in best
        gains.append(_truth(best))
    assert sum(gains) / len(gains) > 0.75 * _truth({"nerve": 1.6, "fort_month": 14})
    page = "\n".join(tuning.knobs_page(found, STEWARD))
    assert "| nerve |" in page and "| stance |" in page and page.count("\n| ") <= 10


def test_the_search_makes_little_of_pure_luck():
    gains = [tuning.Model(found, STEWARD) for found in (_made_up(150, lambda s: 0, seed) for seed in (1, 2, 3))]
    assert all(m.gain(m.best())[0] < 2.5 for m in gains) and all(2.2 < m.luck < 2.8 for m in gains)


def test_games_are_compared_pair_by_pair():
    old = [tuning.Trial(n, "a", s, {}, n + s, 1, 0) for s in range(4) for n in range(6)]
    new = [tuning.Trial(n, "a", s, {}, n + s + 1 + 0.1 * s, 1, 0) for s in range(4) for n in range(6)]
    gain, err, count = tuning.compare(old, new, "lands")
    assert round(gain, 2) == 1.15 and 0 < err < 0.2 and count == 4
