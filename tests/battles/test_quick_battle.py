"""Fights played through on paper. The units come from the game's own tables, so the game has to be there."""
import pytest

from claudeminions.battles import quick_battle
from claudeminions.battles.quick_battle import TUNING, chief, landing, outlook, troops
from claudeminions.dominions import game_tables

try:
    game_tables.kind(18)
except Exception:                                                                                   # noqa: BLE001
    pytest.skip("needs Dominions 6", allow_module_level=True)

ARCHER, LIGHT, HEAVY, LEADER = 17, 28, 38, 34              # LIGHT and HEAVY differ only in their mail and how fast it lets them walk


def army(kind, count, **more):
    return [troops(kind, count, **more), chief(LEADER)]


def test_fewer_arrows_land_from_afar_and_more_from_a_steady_hand():
    assert landing(10, 5, 25) > landing(10, 20, 25) > landing(10, 35, 25) > 0
    assert 1 > landing(13, 20, 25) > landing(10, 20, 25) > landing(8, 20, 25)
    assert landing(10, 20, 50) > landing(10, 20, 25)                        # a crowd is easier to hit


def test_archers_walk_up_until_they_are_in_range_and_then_shoot():
    archers, foes = (quick_battle._Squad(g, TUNING) for g in (troops(ARCHER, 20, order="fire"), troops(HEAVY, 20)))
    reach, hits, rounds = quick_battle._bow(ARCHER)[1], {}, 0
    while not hits:
        before, rounds = archers.at, rounds + 1
        assert rounds < 20
        quick_battle._round(rounds, [archers], [foes], TUNING, TUNING.gap, hits)
    assert rounds > 1 and TUNING.gap - archers.at == pytest.approx(reach)
    assert archers.at == before                                             # nobody shoots while walking


def test_the_bigger_of_two_equal_armies_is_favoured():
    small, big = army(HEAVY, 20), army(HEAVY, 30)
    assert outlook(big, small).edge > 0 > outlook(small, big).edge
    assert outlook(big, small).win > outlook(small, small).win > outlook(small, big).win
    assert outlook(big, small).lost < outlook(small, big).lost


def test_mail_helps_the_same_men_against_arrows():
    archers = army(ARCHER, 40, order="fire")
    heavy, light = outlook(army(HEAVY, 20), archers), outlook(army(LIGHT, 20), archers)
    assert heavy.edge > light.edge and heavy.lost < light.lost


def test_odds_are_corrected_as_far_as_we_ask():
    assert quick_battle.blended(1.3, 2.0, 0) == 1.3
    assert quick_battle.blended(1.3, -1) < quick_battle.blended(1.3, 0) < quick_battle.blended(1.3, 1)
    assert abs(quick_battle.blended(1.3, 1, 0.5) - 1.3) < abs(quick_battle.blended(1.3, 1, 1) - 1.3)
    assert quick_battle.blended(0, 1) == 0


def test_berserkers_hold_longer():
    wild = next(k for k in map(game_tables.kind, range(1, 3000)) if k.abilities.get("berserk", 0) > 0 and not k.rides)
    assert quick_battle._facts(wild.number).courage == wild.morale + quick_battle.FURY


def test_the_archers_on_a_mammoth_count_and_shoot_on_the_way(monkeypatch):
    MAMMOTH, ours = 419, [troops(419, 6), chief(LEADER)]
    assert quick_battle.men([troops(MAMMOTH, 6), troops(HEAVY, 10), chief(LEADER)]) == 28
    full, bare = [], []
    quick_battle.play(ours, army(HEAVY, 60), tale=full)
    cached = quick_battle._facts, quick_battle._strikes
    try:
        monkeypatch.setattr(quick_battle, "_crew", lambda kind: ())
        for f in cached:
            f.cache_clear()
        quick_battle.play(ours, army(HEAVY, 60), tale=bare)
    finally:
        for f in cached:
            f.cache_clear()
    assert len(full) < len(bare)                    # over sooner, and further on in every round until then
    assert all(a[0] >= b[0] and a[1] <= b[1] for a, b in zip(full, bare)) and full[1][1] < bare[1][1]
