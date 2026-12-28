"""The table of said against won, on made-up attacks. Nothing here plays anything."""
import math

import numpy as np
import pytest

from claudeminions.battles.battle_forecast import Outcome
from claudeminions.battles.quick_battle import chief, troops, wild
from claudeminions.bot_lab.part_scores import said_against_won
from claudeminions.bot_lab.part_scores.said_against_won import Fight, chances, health, lines, page

INFANTRY, ARCHER, MAMMOTH = 39, 17, 419


def attacks(kind: int, many: int, won: int, starts: int = 7) -> list[Fight]:
    """So many alike, the wins spread evenly over the starts."""
    return [Fight([troops(kind, 20), chief(34)], [wild(INFANTRY, 20), chief(34)], i * won // many != (i + 1) * won // many, f"map {i % starts}", 80)
            for i in range(many)]


def of(found, cut: str) -> list:
    return [x for x in found if x.cut == cut]


def test_the_type_that_is_furthest_off_beyond_its_margin_comes_first():
    lot = attacks(INFANTRY, 200, 180) + attacks(ARCHER, 200, 120)
    first, second = of(lines(lot, np.full(400, 0.9)), "our main type")
    assert first.name == f"Archer #{ARCHER}" and first.gap == pytest.approx(-0.3) and first.beyond > 0
    assert second.gap == pytest.approx(0) and second.beyond < 0


def test_few_attacks_or_few_starts_are_named_and_not_judged():
    lot = attacks(INFANTRY, 60, 50) + attacks(ARCHER, 10, 1) + attacks(MAMMOTH, 60, 10, starts=2)
    found = lines(lot, np.full(130, 0.9))
    assert [math.isnan(x.unsure) for x in of(found, "our main type")] == [False, True, True]
    said = page(found)
    assert "Too few to say" in said and f"Archer #{ARCHER} (10)" in said


def test_a_type_that_never_lost_still_has_a_margin():
    line, = of(lines(attacks(INFANTRY, 40, 40), np.full(40, 0.95)), "our main type")
    assert line.unsure >= 2 * (0.95 * 0.05 / 40) ** 0.5


def test_health_counts_the_beast_and_its_whole_crew_but_no_leader():
    mammoth = health([troops(MAMMOTH, 2), chief(34)])
    assert mammoth == 2 * health([troops(MAMMOTH, 1)]) > 40 * 2


def test_any_forecaster_is_judged_by_its_name(monkeypatch):
    monkeypatch.setitem(said_against_won.FORECASTERS, "coin", lambda ours, theirs, ground: Outcome(0.5, 0.0, 1.0))
    assert set(chances("coin", attacks(INFANTRY, 4, 2))) == {0.5}
