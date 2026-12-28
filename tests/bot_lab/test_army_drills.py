"""The army tester. No game is hosted here: the fights are written into the book beforehand, or a stage is put in the game's place."""
import json
import random
import sys
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest

from claudeminions.battles import staged_battles
from claudeminions.bot_lab import army_drills, measured_game
from claudeminions.bot_lab.army_drills import Army, Bout, Garrison
from claudeminions.dominions import game_tables, hosted_game

try:
    game_tables.kind(18)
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
    out = army_drills.Range(tmp_path / "world", tmp_path / "book.jsonl", FOES, tmp_path / "game")
    out.asked = 0

    def months(fights):
        for i, f in enumerate(fights):
            out.asked += 1
            answer = (results or {}).get(f.left[0].kind, [None] * len(FOES))[f.right[0].count - 10]
            if answer is None:
                yield [(i, None)]
                continue
            won, lost = answer
            name = game_tables.kind(f.left[0].kind).name
            fell = {(name, "attacker"): lost * f.left[0].count}
            battle = SimpleNamespace(winner=staged_battles.LEFT if won else 0, fallen=lambda fell=fell: _Zero(fell))
            yield [(i, SimpleNamespace(battle=battle, missing={}))]
    out.stage = SimpleNamespace(months=months, dominion=True)
    return out


class _Zero(dict):
    def __missing__(self, key):
        return 0


def army(kind, name="", n=10):
    return Army(name or str(kind), (staged_battles.Squad(kind, n),))


def test_an_army_is_read_from_words():
    a = Army.read("test", "25 Spire Horn Warrior box 5 -9 fly and attack/commanders, 20 Spire Horn Archer line, 3 419", nation=71)
    first, second, third = a.squads
    assert (first.kind, first.count, first.x, first.y, first.order, first.target) == (131, 25, 5, -9, "fly and attack", "commanders")
    assert (second.kind, second.formation) == (128, "line") and (third.kind, third.count) == (419, 3)
    assert a.gold == sum(s.count * game_tables.gold(s.kind) for s in a.squads)
    for wrong in ("many Militia", "20 Unheard Of"):
        with pytest.raises(army_drills.DrillError):
            Army.read("wrong", wrong)


def test_an_army_and_a_garrison_are_read_back_from_the_book():
    a = Army.read("", "12 39 line 5 0 hold and attack/closest, 3 419 led by 35+437")
    assert a.leaders == (35, 437) and Army.read("", a.key) == a
    assert a.against(FOES[0]).captains == [35, 437]
    assert all(Garrison.read(g.key) == g for g in army_drills.garrisons())
    with pytest.raises(army_drills.DrillError):
        Army.read("", "12 39 led by somebody")


def test_a_fight_of_others_than_those_ordered_stops_an_exact_range():
    a, foe = Army.read("", "12 39 led by 35"), Garrison((34,), ((30, 5),))
    fought = {"left": Counter({39: 12, 35: 1}), "right": Counter({30: 5, 34: 1})}
    army_drills._same(fought, a.against(foe))
    for side, kind in (("left", 39), ("right", 34)):
        with pytest.raises(army_drills.DrillError):
            army_drills._same(fought | {side: fought[side] - Counter({kind: 1})}, a.against(foe))
    plain = Army.read("", "12 39")                                      # a plain commander leads those who have nobody else
    army_drills._same(fought | {"left": Counter({39: 12, 34: 1})}, plain.against(foe))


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
    assert p.failed == 1 and army_drills.score(p, army(30)).fights == 2 and army_drills.score(p, army(30)).merit == 0.5


def test_two_armies_are_compared_foe_by_foe(tmp_path):
    p = place(tmp_path, {30: [(True, 0.1 + 0.01 * (i % 9)) for i in range(48)], 17: [(True, 0.3 + 0.01 * (i % 9)) for i in range(48)]})
    v = army_drills.versus(p, army(30, "spears"), army(17, "bows"), 24)
    assert v.clear and v.gain == pytest.approx(0.2) and "spears is better" in str(v)
    same = army_drills.versus(p, army(30, "spears"), army(30, "same"), 24)
    assert not same.clear


def test_a_race_spends_its_fights_on_the_best(tmp_path):
    kinds = [17, 18, 20, 30, 38, 39, 40, 44]
    p = place(tmp_path, {k: [(True, 0.1 * i)] * 48 for i, k in enumerate(kinds)})
    ranked = army_drills.race(p, [army(k) for k in kinds], 8, 32)
    assert [s.army.squads[0].kind for s in ranked] == kinds
    assert [s.fights for s in ranked] == [32, 32, 16, 16, 8, 8, 8, 8]


def test_garrisons_keep_their_commanders_apart_from_their_troops(tmp_path):
    fight = {"foe": 0, "month": 3, "theirs": {"34": 3, "30": 20, "17": 7}, "chiefs": [34, 34]}
    file = tmp_path / "games.json"
    file.write_text(json.dumps({"games": [{"fights": [fight, fight, {**fight, "foe": 5}, {**fight, "month": 11}]}]}))
    assert army_drills.collect([file]) == [Garrison((34, 34), ((17, 7), (30, 20), (34, 1)))]
    assert all(g.chiefs and g.troops for g in army_drills.garrisons())


def test_the_commanders_of_a_battle_come_from_the_turn_file():
    unit = lambda kind, owner: SimpleNamespace(unit=SimpleNamespace(kind=kind, owner=owner))        # noqa: E731
    assert measured_game._chiefs(SimpleNamespace(attacker=71, leaders=[unit(418, 71), unit(141, 0), unit(34, 0)])) == [34, 141]


def test_independents_are_staged_with_their_own_commanders(tmp_path):
    stage = staged_battles.Stage(tmp_path / "world", tmp_path, pairs=[(1, 2)])
    lines = stage._army(2, None, [staged_battles.Squad(30, 12)], None, 0, [141, 34])
    assert [line for line in lines if line.startswith("#commander")] == ["#commander 141", "#commander 34"]
    assert sum(int(line.split()[1]) for line in lines if line.startswith("#units")) == 12 and sum(line.startswith("#units") for line in lines) == 2
    many = stage._army(2, None, [staged_battles.Squad(k, 5) for k in (30, 17, 39, 18, 33)], None, 0, [141, 34])
    second = many.index("#commander 34")                                   # squads are shared out: several under one cost them morale
    assert many[2:second] == ["#units 5 30", "#units 5 39", "#units 5 33"] and many[second + 1:] == ["#units 5 17", "#units 5 18"]
    ours = stage._army(1, 61, [staged_battles.Squad(30, 12)] * 5, None, chiefs=[35])
    assert [line for line in ours if line.startswith("#commander")] == ["#commander 35", "#commander 34"]


def test_soldiers_who_stayed_out_of_a_fight_are_missed():
    unit = lambda number, kind, owner: SimpleNamespace(number=number, kind=kind, owner=owner)      # noqa: E731
    units = [unit(1, 34, 61), *(unit(n, 39, 61) for n in range(2, 52)), unit(60, 35, 0), unit(61, 30, 0)]
    battle = SimpleNamespace(certain=True, attacker=61, units=units, leaders=[SimpleNamespace(unit=units[0]), SimpleNamespace(unit=units[-2])])
    fight = staged_battles.Fight([staged_battles.Squad(39, 60)], [staged_battles.Squad(30, 1)], wild=True, chiefs=[35])
    fought, missing, strangers = staged_battles._took_part(battle, fight)
    assert missing == {"left": Counter({39: 10}), "right": Counter()} and not any(strangers.values())
    assert fought == {"left": Counter({39: 50, 34: 1}), "right": Counter({30: 1, 35: 1})}


def test_purchases_stay_within_the_scarcest_means():
    k = game_tables.kind(39)
    b = army_drills.Budget(5, 1000, SimpleNamespace(arms=100, points=1000, holy=5), {39: 12})
    assert army_drills.afford(b, 39, months=2) == 200 // k.arms
    assert army_drills.afford(b, 39, share=0.5, months=2) == 100 // k.arms
    giants = army_drills.Budget(80, 1000, SimpleNamespace(arms=1000, points=1000, holy=9), {845: 100})
    assert army_drills.afford(giants, 845) > 0                        # their monthly limit is written as -2


def test_only_flyers_are_told_to_fly():
    count = lambda kind: sum("fly" in s.order for a in army_drills.tactics(army(kind)) for s in a.squads)  # noqa: E731
    assert count(131) == 2 and count(39) == 0


def test_a_bare_copy_keeps_every_plane_with_its_picture(tmp_path):
    """A cave whose picture was not found lost its lands, and its rock walls stood in the lands above: orders to go there were refused."""
    old = tmp_path / "Two_Floors"
    old.mkdir()
    for name in ("Two_Floors", "Two_Floors_plane2"):
        (old / f"{name}.tga").write_bytes(b"")
    (old / "Two_Floors.map").write_text("#imagefile Two_Floors.tga\n#terrain 1 32\n#terrain 2 4\n#neighbour 2 1\n#gate 1 1\n#start 1\n")
    (old / "Two_Floors_plane2.map").write_text(
        "#imagefile Two_Floors_plane2.tga\n#terrain 1 4096\n#terrain 2 68719480832\n#gate 1 1\n#land 1\n#units 5 30\n")
    new = staged_battles.bare(old, tmp_path / "Staged", [(1, 2)])
    assert hosted_game.lost_pictures(old) == hosted_game.lost_pictures(new) == []
    top, cave = ((new / f"{name}.map").read_text() for name in ("Staged", "Staged_plane2"))
    assert "#terrain 1 0\n#terrain 2 4\n#neighbour 1 2" in top and "#terrain 2 68719480832" in cave
    assert not any(word in top + cave for word in ("Two_Floors", "#gate", "#land", "#units", "#start", "#neighbour 2 1"))
    assert "#neighbour" not in (staged_battles.bare(old, tmp_path / "Alone") / "Alone.map").read_text()


def test_a_map_without_one_of_its_pictures_is_not_played(tmp_path, monkeypatch):
    world = tmp_path / "Lost"
    world.mkdir()
    (world / "Lost.tga").write_bytes(b"")
    (world / "Lost.map").write_text("#imagefile Lost.tga\n#terrain 1 0\n#start 1\n")
    (world / "Lost_plane2.map").write_text("#imagefile Other_plane2.tga\n#terrain 1 4096\n")
    monkeypatch.setattr(hosted_game, "_seat", lambda: (world / "Lost.map", 0, 0, 60))
    with pytest.raises(hosted_game.MatchError, match="Other_plane2.tga"):
        hosted_game.Match.create(tmp_path / "game", world)


def test_a_fight_with_strangers_or_without_some_of_those_ordered_is_refused(tmp_path):
    stage = staged_battles.Stage(tmp_path / "world", tmp_path, exact=False, pairs=[(1, 2)])
    fight = staged_battles.Fight([staged_battles.Squad(39, 20)], [staged_battles.Squad(30, 5)])         # against a nation as well

    def fine(left, right, of=fight, attacker=61):
        units = [SimpleNamespace(number=0, kind=k, owner=o) for o, army in ((61, left), (57, right)) for k, n in army.items() for _ in range(n)]
        battle = SimpleNamespace(certain=True, attacker=attacker, units=units, leaders=[])
        return stage._as_ordered(staged_battles.Result(battle, [], [], *staged_battles._took_part(battle, of)), of)
    ours, theirs = {39: 20, 34: 1}, {30: 5, 34: 1}
    assert fine(ours, theirs)
    assert not fine(ours | {17: 1}, theirs) and not fine(ours, theirs | {17: 1})
    assert not fine(ours | {39: 19}, theirs) and not fine(ours, theirs | {30: 4}) and not fine({39: 20}, theirs)
    riders = staged_battles.Fight([staged_battles.Squad(1085, 3)], fight.right)
    assert fine({1085: 6, 3551: 3, 34: 1}, theirs, riders) and not fine({1085: 4, 3551: 2, 34: 1}, theirs, riders)
    carried = staged_battles.Fight([staged_battles.Squad(39, 20)], fight.right, captains=[2660])
    assert fine({39: 20, 2660: 1, 3586: 4}, theirs, carried) and not fine({39: 20, 2660: 1, 3586: 5}, theirs, carried)
    many = staged_battles.Fight([staged_battles.Squad(39, 60)], [staged_battles.Squad(30, 5)])
    assert fine({39: 50, 34: 1}, theirs, many) and not fine({39: 49, 34: 1}, theirs, many)
    stage.exact = True
    assert not fine({39: 50, 34: 1}, theirs, many)


def test_a_beast_trainer_and_a_mallqui_lead_fewer_than_their_flags_say():
    assert game_tables.kind(214).leads == 25 and game_tables.kind(2660).leads == 20 and game_tables.kind(34).leads == 50


def test_only_the_commanders_who_were_ordered_lead_a_staged_fight(tmp_path):
    stage, done = staged_battles.Stage(tmp_path / "world", tmp_path, pairs=[(1, 2)]), []
    head = lambda number, kind: SimpleNamespace(unit=SimpleNamespace(number=number, kind=kind, province=1))      # noqa: E731
    men = {n: SimpleNamespace(number=n, kind=39, province=1, owner=61) for n in range(10, 15)}
    fight = staged_battles.Fight([staged_battles.Squad(39, 5)], [staged_battles.Squad(30, 5)])
    note = lambda what: lambda c, *_: done.append((what, c.unit.number))                                         # noqa: E731
    orders = SimpleNamespace(commanders=[head(1, 4), head(2, 34)], units=men, **{w: note(w) for w in ("join", "deploy", "stand", "script", "order")})
    view = SimpleNamespace(orders=orders)
    assert len(stage._line_up(view, fight, "left", 1, 2)) == 5 and {number for _, number in done} == {2}
    orders.commanders.pop()
    with pytest.raises(staged_battles.Upset):
        stage._line_up(view, fight, "left", 1, 2)


def test_of_repeated_fights_only_what_is_missing_is_fought(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(Path(__file__).parents[2] / "scripts")
    import repeat_fights
    chosen = [{"army": army(kind).key, "foe": FOES[0].key} for kind in (30, 39)]
    asked, book = [], tmp_path / "results.jsonl"
    book.write_text(json.dumps({"fight": 0, **staged_battles.mark()}) + "\n")
    with book.open("a") as more:
        more.write(book.read_text())
    battle = SimpleNamespace(winner=61, province=15, lines=["createvcr to60 lnr9 (own 80/80) def80 att60 cstlmode2 seed77"], fallen=Counter)

    def months(fights):
        asked.extend(fights)
        yield [(i, SimpleNamespace(battle=battle) if i else None) for i in range(len(fights))]
    assert repeat_fights.fight(chosen, 3, SimpleNamespace(months=months), book, random.Random(1)) == 1 and len(asked) == 4
    rows = [json.loads(line) for line in book.read_text().splitlines()]
    assert len(rows) == 5 and rows[-1] | {"fight": 1} == {"fight": 1, "won": True, **staged_battles.mark(), "lost": 0, "their_lost": 0, "place": 15, "seed": 77}


def test_an_empty_book_of_repeated_fights_is_told_and_not_judged(tmp_path, monkeypatch, capsys):
    monkeypatch.syspath_prepend(Path(__file__).parents[2] / "scripts")
    import repeat_fights
    (tmp_path / "list.json").write_text(json.dumps([{"army": army(39).key, "foe": FOES[0].key}]))
    stage = SimpleNamespace(refused=[], months=lambda fights: [[(i, None) for i in range(len(fights))]])
    monkeypatch.setattr(repeat_fights.staged_battles, "Stage", lambda *_, **__: stage)
    monkeypatch.setattr(sys, "argv", ["", str(tmp_path / "list.json"), "--out", str(tmp_path / "out" / "results.jsonl"), "--times", "3"])
    repeat_fights.main()
    assert "0 results, 0 tries refused, 3 fights never staged" in capsys.readouterr().out


def test_more_men_than_a_commander_leads_still_fight_and_the_rest_is_told(tmp_path, monkeypatch, capsys):
    monkeypatch.syspath_prepend(Path(__file__).parents[2] / "scripts")
    import stage_battle

    class Stage(staged_battles.Stage):
        def __init__(self, *a, **how):
            super().__init__(*a, **how, pairs=[(1, 2)])

        def _host(self, fights, strict=True):
            units = [SimpleNamespace(kind=k, owner=o) for o, k, n in ((61, 30, 50), (61, 34, 1), (57, 39, 15), (57, 34, 1)) for _ in range(n)]
            battle = SimpleNamespace(certain=True, attacker=61, winner=61, units=units)
            r = staged_battles.Result(battle, [], [], *staged_battles._took_part(battle, fights[0]))
            if not self._as_ordered(r, fights[0]):
                raise staged_battles.StageError("refused")
            return [r]
    monkeypatch.setattr(stage_battle, "Stage", Stage)
    monkeypatch.setattr(sys, "argv", ["", "60 30", "15 39", "--world", str(tmp_path / "world")])
    stage_battle.main()
    out = capsys.readouterr().out
    assert "The left wins 1" in out and "fewer fought on the left" in out and "10 " in out


def test_independents_with_too_many_types_for_their_leaders_are_refused_at_once():
    five = [staged_battles.Squad(k, 5) for k in (30, 17, 39, 18, 33)]
    with pytest.raises(staged_battles.StageError, match="room for 4"):
        staged_battles.Fight([], five, wild=True, chiefs=[34])
    assert staged_battles.Fight([], five, wild=True, chiefs=[34, 35]) and staged_battles.Fight([], five)


def test_a_book_keeps_to_fights_with_our_dominion_or_without(tmp_path):
    (tmp_path / "book.world.places").write_text("[[1, 2]]")
    row = {"army": army(30).key, "foe": FOES[0].key, "won": True, "lost": 0.1}
    for said, dominion, fits in ((staged_battles.mark(), True, True), (staged_battles.mark(False), True, False), ({"dominion": True}, True, False), ({"dominion": True, "stage": 1}, True, False),
                                 (staged_battles.mark(False), False, True)):
        (tmp_path / "book.jsonl").write_text(json.dumps(row | said) + "\n")
        if fits:
            assert len(army_drills.Range(tmp_path / "world", tmp_path / "book.jsonl", FOES, dominion=dominion).known) == 1
        else:
            with pytest.raises(staged_battles.StageError, match="take a new book"):
                army_drills.Range(tmp_path / "world", tmp_path / "book.jsonl", FOES, dominion=dominion)


def test_a_garrison_that_was_not_wholly_put_in_its_place_is_refused(tmp_path, monkeypatch):
    stage = staged_battles.Stage(tmp_path / "world", tmp_path, pairs=[(1, 2), (3, 4)])
    fight = staged_battles.Fight([staged_battles.Squad(39, 5)], [staged_battles.Squad(30, 9), staged_battles.Squad(33, 9)], wild=True, chiefs=[34, 34])
    view = SimpleNamespace(reports={p: SimpleNamespace(seen={"dominion"}) for p in (2, 4)})
    turn = tmp_path / "turn"
    turn.write_bytes(b"")
    match = SimpleNamespace(host=lambda **_: SimpleNamespace(log="", everywhere=[]), view=lambda _: view, save=lambda _: None, save_folder=tmp_path,
                            turn_file=lambda _: turn)
    monkeypatch.setattr(stage, "_game", lambda lines: match)
    monkeypatch.setattr(stage, "_line_up", lambda *_: {})
    monkeypatch.setattr(stage, "_as_ordered", lambda *_: True)
    monkeypatch.setattr(staged_battles, "read_battles", lambda *_: [SimpleNamespace(province=p) for p in (2, 4)])
    monkeypatch.setattr(staged_battles, "_read", lambda battle, *_: battle.province)
    monkeypatch.setattr(staged_battles.garrison_lines, "line_up", lambda *_: Counter({2: 2, 4: 1}))
    assert stage._host([fight, fight], strict=False) == [2, None]
    with pytest.raises(staged_battles.StageError, match=r"in its place in \[4\]"):
        stage._host([fight, fight])


def test_only_armies_against_independents_wait_for_dominion(tmp_path, monkeypatch):
    class Told(Exception):
        pass

    def lines_of(dominion, *fights):
        stage, hosted = staged_battles.Stage(tmp_path / "world", tmp_path, pairs=[(1, 2), (3, 4)], dominion=dominion), []

        def game(lines):
            def view(_):
                raise Told
            return SimpleNamespace(host=lambda **_: hosted.append(1), view=view, lines=lines, folder=tmp_path)
        seen = []
        monkeypatch.setattr(stage, "_game", lambda lines: seen.append(lines) or game(lines))
        with pytest.raises(Told):
            stage._host(list(fights))
        return "\n".join(seen[0]), len(hosted)
    wild = staged_battles.Fight([staged_battles.Squad(39, 5)], [staged_battles.Squad(30, 5)], wild=True)
    nations = staged_battles.Fight([staged_battles.Squad(39, 5)], [staged_battles.Squad(30, 5)])
    ours, months = lines_of(True, wild)
    assert "#temple" in ours and "#dominionstr" in ours and months == staged_battles.WAIT
    nobodys, months = lines_of(False, wild)
    assert "#temple" not in nobodys and "#dominionstr" not in nobodys and months == staged_battles.WAIT
    plain, months = lines_of(True, nations)
    assert "#temple" not in plain and months == 0
    with pytest.raises(staged_battles.StageError, match="a stage each"):
        staged_battles.Stage(tmp_path / "world", tmp_path, pairs=[(1, 2), (3, 4)])._host([wild, nations])
