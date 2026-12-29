"""Every blow of a battle: read out of the game, and added up."""
import json
import struct
import sys
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace

import pytest

from claudeminions.battles import battle_ledger, battle_recorder
from claudeminions.battles.battle_ledger import ledger
from claudeminions.battles.battle_log import SCENERY, read_battles
from claudeminions.battles.battle_recorder import BUILD, DROPPED, FULL, LAST_ROW, ROUND, ROW, ROWS, BlowReader, Blows, watching
from claudeminions.battles.staged_battles import Fight, Squad, Stage
from claudeminions.dominions.install import find_install

LOG = """\
  60 vs 80 in lnr 9 (castlemode 2) lsatt0 lsdef0 xvcr-1
initbattle lnr9 speclnr9 castlemode2 fort0 landowner80 highfarkillrit -1 (check=1)
leftplayer teamhp 40 max 40 (batround 0)
rightplayer teamhp 40-0 max 40 (batround 0)
===== Mage cast spell (spellscast 0, ideal 1)
castspell: cnr286 spl221 (Flame Bolt) vis0 x47 y26 spldmg10
expirebattleenches Archer (unr 11, hp -5, lnr 9 [-1,-1])
shootforreal2: Archer at Beast, fired 3, delaypart 75
leftplayer teamhp 40 max 40 (batround 1)
rightplayer teamhp 30-0 max 40 (batround 1)
Rider trampling square with Archer (4,2)
realbatmelee Rider strikes Spearman with Lance (reach 1)
expirebattleenches Archer (unr 12, hp -9, lnr 9 [-1,-1])
realbatmelee Archer strikes Rider with Dagger (reach 1)
_____ the winner is 60 _____
"""
MAGE, RIDER, BEAST = 1, 2, 3
ROWS_SEEN = [
    [0, -1, -1, 3, "Battle starting in Noram"],
    [0, MAGE, -1, 1, "Mage casts Flame Bolt"],
    [0, MAGE, 11, 3, "Mage hit Archer with a fire attack (Flame Bolt) in the chest for 15 points of damage (target was killed)"],
    [0, MAGE, 12, 4, "Penetration roll 9 vs 14. Archer resisted the effect"],
    [0, 13, BEAST, 3, "Archer hit Beast with a ranged attack (Short Bow) in the leg for 4 points of damage"],
    [1, 13, BEAST, 3, "Archer hit Beast with a ranged attack (Short Bow) in the leg for 3 points of false damage"],
    [1, BEAST, 12, 3, "Beast trampled Archer for 19 points of damage"],
    [1, RIDER, 13, 3, "Rider missed Archer"],
    [1, 13, RIDER, 3, "Archer hit Rider in the arm with Dagger for 2 points of damage"],
    [1, -1, 13, 3, "Archer took 3 points of damage from burning"],
    [1, 13, 90, 3, "Archer hit Small Shrub in the arm with Dagger for 2 points of damage"]]


def battle(rows=ROWS_SEEN):
    b, = read_battles(LOG, {9: "Noram"})
    b.units = [SimpleNamespace(number=n, kind=kind, health=health, owner=owner, rider=rider) for n, kind, health, owner, rider in
               ((MAGE, 101, 10, 60, 0), (RIDER, 102, 10, 60, 0), (BEAST, 103, 60, 60, RIDER), (11, 104, 10, 80, 0), (12, 104, 10, 80, 0), (13, 104, 10, 80, 0))]
    b.owner = {u.number: u.owner for u in b.units}
    battle_ledger.attach([b], Blows([{"whole": True, "rows": rows}]) if rows else None)
    return b


@pytest.fixture(autouse=True)
def names(monkeypatch):
    monkeypatch.setattr(battle_ledger, "called", {101: "Mage", 102: "Rider", 103: "Beast", 104: "Archer"}.get)


def told(b):
    book = json.loads(json.dumps(ledger(b)))
    name = {t["id"]: t["name"] for t in book["types"]} | {None: None}
    return book, {(name[d["by"]], name[d["to"]], d["how"]): d for d in book["deeds"]}


def test_blows_add_up():
    book, deeds = told(battle())
    assert book["winner"] == 60 and book["rounds"] == 2 and all(book["sure"].values())
    types = {t["name"]: t for t in book["types"]}
    assert [types["Archer"][k] for k in ("side", "start", "died", "health")] == ["defender", 3, 2, 30]
    assert types["Beast"]["rider_of"] == types["Rider"]["id"] and types["Rider"]["rider_of"] is None

    def parts(*who):
        return [deeds[who][k] for k in ("means", "hits", "damage", "wasted", "kills")]
    assert parts("Mage", "Archer", "Flame Bolt") == ["spell", 1, 10, 5, 1]
    assert parts("Beast", "Archer", "Trampling") == ["trample", 1, 10, 9, 1]
    assert parts("Archer", "Beast", "Short Bow") == ["shot", 2, 4, 0, 0]          # false damage hits, but costs no health
    assert parts(None, "Archer", "burning") == ["other", 1, 3, 0, 0]
    assert deeds["Archer", "Beast", "Short Bow"]["blows"] == 3                    # arrows shot, from the hosting log
    assert deeds["Rider", "Archer", ""]["blows"] == 1 and not any("Shrub" in str(t["name"]) for t in book["types"])
    assert sum(d["damage"] for r in book["by_round"] for d in r["deeds"]) == sum(d["damage"] for d in book["deeds"]) == 29


def test_a_spell_has_its_targets():
    book, _ = told(battle())
    cast, = book["casts"]
    archer = next(t["id"] for t in book["types"] if t["name"] == "Archer")
    assert (cast["round"], cast["spell"], cast["at"]) == (0, "Flame Bolt", [47, 26])
    assert cast["targets"] == [{"to": archer, "count": 1, "resisted": 1, "damage": 10, "kills": 1}]


def test_without_blows_the_unknown_stays_unknown():
    book, deeds = told(battle(None))
    assert not any(book["sure"].values()) and book["casts"][0]["targets"] is None
    assert deeds["Beast", "Archer", "Trampling"]["kills"] == 1                    # though the last blow was the rider's, at somebody else
    assert deeds["Mage", "Archer", "Flame Bolt"]["kills"] == 1
    assert all(d["hits"] is None and d["damage"] is None and d["wasted"] is None for d in book["deeds"])


def test_deaths_that_the_blows_do_not_explain_make_them_unsure():
    book, _ = told(battle([r for r in ROWS_SEEN if "Flame Bolt)" not in r[4] and "trampled" not in r[4]]))
    assert sum(d["kills"] for d in book["deeds"]) == 2 and not book["sure"]["damage"]


def test_mindless_troops_dissolve():
    book, deeds = told(battle([r if "trampled" not in r[4] else [1, 12, -1, 3, "Archer dissolved due to mindless unit breaking"] for r in ROWS_SEEN]))
    assert deeds[None, "Archer", "dissolved"]["kills"] == 1 and all(book["sure"].values())


def test_each_battle_gets_its_own_blows():
    first, second = battle(None), battle(None)
    second.owner, second.rounds = {500: 60}, []
    blows = Blows([{"whole": True, "rows": ROWS_SEEN}, {"whole": True, "rows": [[0, 500, -1, 1, "Mage casts Smite"]]}])
    battle_ledger.attach([second, first], blows)
    assert first.blows is blows.battles[0] and second.blows is blows.battles[1]


class Memory:
    """The game's table of blows, as the reader sees it."""

    def __init__(self):
        self.rows, self.round, self.left = [], 0, {}

    def write(self, *texts, round=0, level=3):
        self.round = round
        for text in texts:
            if len(self.rows) == FULL:
                del self.rows[:DROPPED]
            self.rows.append((1, 2, level, text))

    def reset(self):
        self.left = dict(enumerate(self.rows))                  # the old rows stay until they are written over
        self.rows = []

    def __call__(self, at, size):
        if at == LAST_ROW:
            return struct.pack("<i", len(self.rows) - 1)
        if at == ROUND:
            return struct.pack("<i", self.round)
        first = (at - ROWS) // ROW
        have = (self.rows[i] if i < len(self.rows) else self.left.get(i, (0, 0, 0, "")) for i in range(first, first + size // ROW))
        return b"".join(struct.pack("<iibx", a, b, level) + text.encode().ljust(ROW - 10, b"\0") for a, b, level, text in have)


def texts(reader):
    return [[r[4] for r in b["rows"]] for b in reader.blows.battles]


def test_the_reader_takes_every_row_once():
    memory, reader = Memory(), BlowReader(0, "")
    memory.write("Battle starting in A", "one")
    reader.look(memory)
    memory.write("dice", level=4)
    reader.look(memory)
    memory.rows.insert(2, (1, 2, 3, "two"))                     # a blow goes above its dice, which were there before
    memory.write("three", round=1)
    reader.look(memory)
    memory.write("Penetration roll 9 vs 14. X resisted the effect", level=4, round=1)
    memory.write("seen by nobody before the next battle", round=2)
    memory.reset()
    memory.write("Battle starting in B")
    reader.look(memory)
    reader._next()
    assert texts(reader) == [["Battle starting in A", "one", "two", "three"], ["Battle starting in B"]]
    assert [r[0] for r in reader.blows.battles[0]["rows"]][::3] == [0, 1]
    assert all(b["whole"] for b in reader.blows.battles)
    assert not reader.look(lambda at, size: b"")                # the game is gone


def test_the_reader_sees_a_longer_battle_begin():
    memory, reader = Memory(), BlowReader(0, "")
    memory.write("Battle starting in A", "one")
    reader.look(memory)
    memory.reset()
    memory.write("Battle starting in B", "two", "three", "four")
    reader.look(memory)
    reader._next()
    assert texts(reader) == [["Battle starting in A", "one"], ["Battle starting in B", "two", "three", "four"]]


def test_two_battles_in_one_province_stay_apart():
    memory, reader = Memory(), BlowReader(0, "")
    memory.write("Battle starting in A", "one", "two")
    reader.look(memory)
    memory.reset()
    memory.write("Battle starting in A", "three", "four", "five", "six")
    reader.look(memory)
    reader._next()
    assert texts(reader) == [["Battle starting in A", "one", "two"], ["Battle starting in A", "three", "four", "five", "six"]]


def test_a_reader_that_fails_says_so(monkeypatch, tmp_path):
    memory, reader = Memory(), BlowReader(0, "")
    memory.write("Battle starting in A", "one")
    monkeypatch.setattr(reader, "_base", lambda: 0)
    monkeypatch.setattr(battle_recorder.os, "open", lambda *_: 0)
    monkeypatch.setattr(battle_recorder.os, "close", lambda _: None)
    monkeypatch.setattr(battle_recorder.os, "pread", lambda file, size, at: memory(at, size) if reader.blows.looks < 2 else 1 / 0)
    reader._run()
    reader.blows.save(tmp_path / "blows")
    kept = Blows.load(tmp_path / "blows")
    assert "zero" in kept.error and [b["whole"] for b in kept.battles] == [False]


def test_a_name_that_several_monsters_share_is_left_open(monkeypatch):
    kinds = [SimpleNamespace(number=n, name=name, health=health) for n, name, health in
             ((1, "Soulless", 15), (2, "Soulless", 45), (3, "Guard", 10), (4, "Guard", 10), (5, "Archer", 9), (104, "Archer", 10), (6, "Wolf", 7))]
    monkeypatch.setattr(battle_ledger.game_tables, "kinds", lambda: kinds)
    battle_ledger._alike.cache_clear()
    t = battle_ledger._Types(battle(), [])
    assert [(t.kind(n), battle_ledger._health(n, t.kind(n))) for n in ("Soulless", "Guard", "Archer", "Wolf")] == [(None, None), (None, 10), (104, 10), (6, 7)]
    battle_ledger._alike.cache_clear()


def test_the_reader_follows_a_full_table():
    memory, reader, n = Memory(), BlowReader(0, ""), 0
    memory.write("Battle starting in A", *(f"blow {k}" for k in range(FULL - 60)))
    reader.look(memory)
    for n in range(40):                                         # it moves up under the reader several times
        memory.write(*(f"late {n}.{k}" for k in range(7)))
        reader.look(memory)
    memory.reset()
    memory.write("Battle starting in B")
    reader.look(memory)
    reader._next()
    seen, after = texts(reader)
    assert after == ["Battle starting in B"]
    assert seen == ["Battle starting in A", *(f"blow {k}" for k in range(FULL - 60)), *(f"late {n}.{k}" for n in range(40) for k in range(7))]
    assert reader.blows.battles[0]["whole"]


def test_blows_are_kept_in_a_file(tmp_path):
    Blows([{"whole": True, "rows": ROWS_SEEN}]).save(tmp_path / "blows")
    assert Blows.load(tmp_path / "blows").battles == [{"whole": True, "rows": ROWS_SEEN}]
    Blows().save(tmp_path / "none")
    assert not (tmp_path / "none").exists()


@pytest.mark.parametrize("system, build", [("win32", BUILD), ("linux", "another"), ("darwin", BUILD)])
def test_elsewhere_there_is_no_reader(monkeypatch, system, build):
    monkeypatch.setattr(battle_recorder, "find_install", lambda: SimpleNamespace(build=build, exe=Path("game")))
    monkeypatch.setattr(battle_recorder.sys, "platform", system)
    blows = []
    assert isinstance(watching([], blows, films=False)(0), nullcontext) and blows == []


def test_a_process_that_cannot_be_read_stops_nothing():
    with BlowReader(2 ** 30, "game") as reader:                 # there is no such process
        reader._thread.join(5)
    assert reader.blows.error and reader.blows.battles == []


@pytest.mark.game
@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="blows are recorded on Linux only")
@pytest.mark.skipif(not (find_install() and find_install().build == BUILD and Path("out/Forge_Test").is_dir()), reason="records the real game")
def test_the_blows_of_a_real_fight_explain_every_death(tmp_path, monkeypatch):
    monkeypatch.undo()                                          # with the names of the game
    fight = Fight([Squad(65, 20, "line"), Squad(150, 3)], [Squad(17, 25, "line"), Squad(30, 20, "line")])
    result, = Stage(Path("out/Forge_Test"), tmp_path, exact=False).fight([fight])
    b = result.battle
    file, = tmp_path.rglob("blows_*.json.gz")                   # beside the hosting log, as others find it
    battle_ledger.attach([b], Blows.load(file))
    book = ledger(b)
    dead = {n for r in b.rounds for name, n, *_ in r.deaths if not SCENERY.search(name)}
    assert all(book["sure"].values()) and book["winner"] == b.winner
    assert sum(d["kills"] for d in book["deeds"]) == sum(t["died"] for t in book["types"]) == len(dead) > 5
    assert sum(d["kills"] for d in book["deeds"] if d["by"] is None) <= 2
    for t in book["types"]:
        assert t["health"] is None or sum(d["damage"] for d in book["deeds"] if d["to"] == t["id"]) <= t["health"]
