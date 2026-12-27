"""The check of the bot's chance on its own armies. Nobody fights here, and nothing is read from recorded games."""
import json
import random
from collections import Counter
from dataclasses import replace
from types import SimpleNamespace

import pytest

from claudeminions.battles.staged_battles import HEAD, StageError
from claudeminions.bot_lab import real_armies
from claudeminions.bot_lab.army_drills import Army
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


def test_an_army_that_the_bot_draws_up_keeps_its_men_and_what_the_scout_said():
    types = dict.fromkeys((17, 18, 19, 33, 39), 3)
    first = real_armies.laid_out(types, [34, 34])
    a = real_armies.by_the_bot(replace(attack(1), army=first.key, helpers=1), [18, 20])
    army = Army.read("", a.army)
    assert army.key == a.army and army.scouted == (18, 20) and army.leaders == (34,) and a.helpers == 0
    assert Counter(s.kind for s in army.squads for _ in range(s.count)) == types


def test_the_gap_is_taken_attack_by_attack():
    lot = [Fought(replace(attack(i), won_then=True), i % 4 != 0) for i in range(48)]
    better = [replace(x, won=True) for x in lot]
    assert real_armies.gap(lot)[:2] == (48, -0.25) and real_armies.gap(better)[:2] == (48, 0) and real_armies.gap(better, lot)[1] == 0.25


def test_each_attack_counts_as_often_with_dominion_as_such_lands_had_it():
    lands = [{"turn": f"map_{i}_3", "nation": 61, "side": side, "hops": 1, "month": 3, "own": i < had} for side, had in ((MADE, 8), (REFUSED, 5)) for i in range(10)]
    lot = [(replace(attack(i, side, 0.5), month=3), 1, 1.0, 0.0) for i in range(48) for side in (MADE, REFUSED)]
    made, refused = (real_armies.weighed(lot, lands, lambda a, s=side: a.side == s) for side in (MADE, REFUSED))
    assert (made.attacks, round(made.share, 6), round(made.won, 6)) == (48, 0.8, 0.8) and (refused.share, refused.won) == (0.5, 0.5)
    assert (made.with_, made.without, made.worth) == (1.0, 0.0, 0.0) and made.margin > 0
    with pytest.raises(ValueError, match="No saved turn"):
        real_armies.weighed([(attack(1), 3, 1.0, 0.0)], lands)


def test_the_distance_from_home_goes_by_the_roads(tmp_path, monkeypatch):
    roads = {1: [2, 5], 2: [1, 3], 3: [2, 4], 4: [3, 5], 5: [1, 4]}
    monkeypatch.setattr(real_armies.Ground, "read", lambda _: SimpleNamespace(links=roads))
    file = tmp_path / "games.json"
    file.write_text(json.dumps({"games": [{"map": "m", "seed": 1, "trace": [{"nation": 61, "home": 1}, {"nation": 61, "home": 4}]}]}))
    lot = [replace(attack(1), game="games m 1", land=n) for n in (3, 4, 1)]
    assert real_armies.distances([file], tmp_path / "maps", lot) == [2, 2, 0]


def test_a_book_of_another_stage_is_refused(tmp_path):
    a, book = attack(1), tmp_path / "book.jsonl"
    row = {"army": a.army, "foe": a.foe, "won": True}
    book.write_text(json.dumps(row) + "\n")
    for dominion in (True, False):
        with pytest.raises(StageError):
            real_armies.results([a], book, dominion)
    book.write_text(json.dumps(row | {"dominion": False}) + "\n")
    assert real_armies.results([a], book, False) == [Fought(a, True)]
    with pytest.raises(StageError):
        real_armies.results([a], book)


def test_the_fights_to_repeat_are_a_list_that_repeat_fights_reads(tmp_path, monkeypatch):
    from scripts import check_real_armies
    monkeypatch.setattr(real_armies, "pool", lambda *_: ([attack(i, side) for i in range(30) for side in (MADE, REFUSED)], Counter()))
    monkeypatch.setattr("sys.argv", ["", "draw", "games.json", "--fights", "50", "--list", str(tmp_path / "list.jsonl")])
    check_real_armies.main()
    rows = json.loads((tmp_path / "repeat_40.json").read_text())
    assert len(rows) == 40 and all(Army.read("", r["army"]).key == r["army"] and r["foe"] for r in rows)
