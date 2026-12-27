"""The army tester. No game is hosted here: the fights are written into the book beforehand, or a stage is put in the game's place."""
import json
from collections import Counter
from types import SimpleNamespace

import pytest

from pforge.lab import drill, trial
from pforge.lab.drill import Army, Bout, Garrison
from pforge.players import gamedata, match, staged

try:
    gamedata.kind(18)
except Exception:                                                                                   # noqa: BLE001
    pytest.skip("needs Dominions 6", allow_module_level=True)

FOES = [Garrison((34,), ((30, n),)) for n in range(10, 58)]


@pytest.fixture(autouse=True)
def world(tmp_path):
    """Just enough of a map for a stage to read. Nobody fights on it."""
    (tmp_path / "world").mkdir()
    (tmp_path / "world" / "world.map").write_text("#terrain 1 0\n#terrain 2 0\n#start 1\n")


def place(tmp_path, results=None):
    """A range whose stage answers from *results*: {type: [(won, share lost), ...]}, one for each foe."""
    (tmp_path / "book.world.places").write_text("[[1, 2], [3, 4]]")
    out = drill.Range(tmp_path / "world", tmp_path / "book.jsonl", FOES, tmp_path / "game")
    out.asked = 0

    def months(fights):
        for i, f in enumerate(fights):
            out.asked += 1
            answer = (results or {}).get(f.left[0].kind, [None] * len(FOES))[f.right[0].count - 10]
            if answer is None:
                yield [(i, None)]
                continue
            won, lost = answer
            name = gamedata.kind(f.left[0].kind).name
            fell = {(name, "attacker"): lost * f.left[0].count}
            battle = SimpleNamespace(winner=staged.LEFT if won else 0, fallen=lambda fell=fell: _Zero(fell))
            yield [(i, SimpleNamespace(battle=battle))]
    out.stage = SimpleNamespace(months=months)
    return out


class _Zero(dict):
    def __missing__(self, key):
        return 0


def army(kind, name="", n=10):
    return Army(name or str(kind), (staged.Squad(kind, n),))


def test_an_army_is_read_from_words():
    a = Army.read("test", "25 Spire Horn Warrior box 5 -9 fly and attack/commanders, 20 Spire Horn Archer line, 3 419", nation=71)
    first, second, third = a.squads
    assert (first.kind, first.count, first.x, first.y, first.order, first.target) == (131, 25, 5, -9, "fly and attack", "commanders")
    assert (second.kind, second.formation) == (128, "line") and (third.kind, third.count) == (419, 3)
    assert a.gold == sum(s.count * gamedata.gold(s.kind) for s in a.squads)
    for wrong in ("many Militia", "20 Unheard Of"):
        with pytest.raises(drill.DrillError):
            Army.read("wrong", wrong)


def test_fights_that_are_known_are_not_fought_again(tmp_path):
    good = {30: [(True, 0.2)] * 48}
    p = place(tmp_path, good)
    p.fight([army(30)], range(8))
    p.fight([army(30)], range(12))
    assert p.asked == 12
    again = place(tmp_path, good)
    again.fight([army(30)], range(12))
    assert not again.asked and again.bouts(army(30))[3] == Bout(True, 0.2)


def test_a_fight_that_could_not_be_staged_is_counted_and_left_out(tmp_path):
    p = place(tmp_path, {30: [None, (True, 0.0), (False, 1.0)] + [None] * 45})
    p.fight([army(30)], range(3))
    assert p.failed == 1 and drill.score(p, army(30)).fights == 2 and drill.score(p, army(30)).merit == 0.5


def test_two_armies_are_compared_foe_by_foe(tmp_path):
    p = place(tmp_path, {30: [(True, 0.1 + 0.01 * (i % 9)) for i in range(48)], 17: [(True, 0.3 + 0.01 * (i % 9)) for i in range(48)]})
    v = drill.versus(p, army(30, "spears"), army(17, "bows"), 24)
    assert v.clear and v.gain == pytest.approx(0.2) and "spears is better" in str(v)
    same = drill.versus(p, army(30, "spears"), army(30, "same"), 24)
    assert not same.clear


def test_a_race_spends_its_fights_on_the_best(tmp_path):
    kinds = [17, 18, 20, 30, 38, 39, 40, 44]
    p = place(tmp_path, {k: [(True, 0.1 * i)] * 48 for i, k in enumerate(kinds)})
    ranked = drill.race(p, [army(k) for k in kinds], 8, 32)
    assert [s.army.squads[0].kind for s in ranked] == kinds
    assert [s.fights for s in ranked] == [32, 32, 16, 16, 8, 8, 8, 8]


def test_garrisons_keep_their_commanders_apart_from_their_troops(tmp_path):
    fight = {"foe": 0, "month": 3, "theirs": {"34": 3, "30": 20, "17": 7}, "chiefs": [34, 34]}
    file = tmp_path / "games.json"
    file.write_text(json.dumps({"games": [{"fights": [fight, fight, {**fight, "foe": 5}, {**fight, "month": 11}]}]}))
    assert drill.collect([file]) == [Garrison((34, 34), ((17, 7), (30, 20), (34, 1)))]
    assert all(g.chiefs and g.troops for g in drill.garrisons())


def test_the_commanders_of_a_battle_come_from_the_turn_file():
    unit = lambda kind, owner: SimpleNamespace(unit=SimpleNamespace(kind=kind, owner=owner))        # noqa: E731
    assert trial._chiefs(SimpleNamespace(attacker=71, leaders=[unit(418, 71), unit(141, 0), unit(34, 0)])) == [34, 141]


def test_independents_are_staged_with_their_own_commanders(tmp_path):
    stage = staged.Stage(tmp_path / "world", tmp_path, pairs=[(1, 2)])
    lines = stage._army(2, None, [staged.Squad(30, 12)], None, 0, [141, 34])
    assert [line for line in lines if line.startswith("#commander")] == [f'#commander "{gamedata.kind(k).name}"' for k in (141, 34)]
    assert "#units 12 30" in lines


def test_purchases_stay_within_the_scarcest_means():
    k = gamedata.kind(39)
    b = drill.Budget(5, 1000, SimpleNamespace(arms=100, points=1000, holy=5), {39: 12})
    assert drill.afford(b, 39, months=2) == 200 // k.arms
    assert drill.afford(b, 39, share=0.5, months=2) == 100 // k.arms
    giants = drill.Budget(80, 1000, SimpleNamespace(arms=1000, points=1000, holy=9), {845: 100})
    assert drill.afford(giants, 845) > 0                        # their monthly limit is written as -2


def test_only_flyers_are_told_to_fly():
    count = lambda kind: sum("fly" in s.order for a in drill.tactics(army(kind)) for s in a.squads)  # noqa: E731
    assert count(131) == 2 and count(39) == 0


def test_a_bare_copy_keeps_every_plane_with_its_picture(tmp_path):
    """A cave whose picture was not found lost its lands, and its rock walls stood in the lands above: orders to go there were refused."""
    old = tmp_path / "Two_Floors"
    old.mkdir()
    for name in ("Two_Floors", "Two_Floors_plane2"):
        (old / f"{name}.tga").write_bytes(b"")
    (old / "Two_Floors.map").write_text("#imagefile Two_Floors.tga\n#terrain 1 32\n#terrain 2 4\n#neighbour 1 2\n#gate 1 1\n#start 1\n")
    (old / "Two_Floors_plane2.map").write_text(
        "#imagefile Two_Floors_plane2.tga\n#terrain 1 4096\n#terrain 2 68719480832\n#gate 1 1\n#land 1\n#units 5 30\n")
    new = staged.bare(old, tmp_path / "Staged")
    assert match.lost_pictures(old) == match.lost_pictures(new) == []
    top, cave = ((new / f"{name}.map").read_text() for name in ("Staged", "Staged_plane2"))
    assert "#terrain 1 0\n#terrain 2 4\n#neighbour 1 2" in top and "#terrain 2 68719480832" in cave
    assert not any(word in top + cave for word in ("Two_Floors", "#gate", "#land", "#units"))


def test_a_map_without_one_of_its_pictures_is_not_played(tmp_path, monkeypatch):
    world = tmp_path / "Lost"
    world.mkdir()
    (world / "Lost.tga").write_bytes(b"")
    (world / "Lost.map").write_text("#imagefile Lost.tga\n#terrain 1 0\n#start 1\n")
    (world / "Lost_plane2.map").write_text("#imagefile Other_plane2.tga\n#terrain 1 4096\n")
    monkeypatch.setattr(match, "_seat", lambda: (world / "Lost.map", 0, 0, 60))
    with pytest.raises(match.MatchError, match="Other_plane2.tga"):
        match.Match.create(tmp_path / "game", world)


def test_strangers_in_place_of_the_staged_garrison_are_noticed():
    fight = staged.Fight([staged.Squad(131, 5)], [staged.Squad(139, 20)], wild=True)
    battle = lambda name, n: type("B", (), {"start": {"defender": Counter({name: n, "Commander": 1})}})()
    assert staged._expected(battle(gamedata.kind(139).name, 20), fight)
    assert not staged._expected(battle(gamedata.kind(139).name, 12), fight) and not staged._expected(battle("Wolf", 20), fight)
