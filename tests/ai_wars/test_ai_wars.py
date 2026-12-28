"""The arena: reading the game's reports, the statistics, and the replay. One test plays the real game."""
import json
import random
import re
import shutil
import struct
import sys

import numpy as np
import pytest
from PIL import Image

from claudeminions.ai_wars import GameLog, Turn, analyse, compare, latin_square, play, ready, play_war, war_replay
from claudeminions.ai_wars.game_log import Event, Tracker, read_scores
from claudeminions.ai_wars.save_file import ARENA_GAME, END, LINKS, MAGIC, OWNED, OWNER, POPULATION, SEARCHED, VERSION, SaveError, game_name, read_save
from claudeminions.dominions import export, run_game
from claudeminions.map_maker.make_map import forge_one
from claudeminions.map_maker.world.config import MapConfig

NAMES = {50: "Arcoscephale", 57: "Man"}


@pytest.fixture(scope="module")
def world():
    return forge_one(MapConfig(seed=5, players=4, provinces_per_player=8, candidates=1, province_px=90, winter=False,
                               underworld=True))


@pytest.fixture(scope="module")
def shipped(world, tmp_path_factory):
    return export(world, tmp_path_factory.mktemp("maps"), winter=False)


# -- the score page and the battle log -------------------------------------------
def page(turn=3, **rows):
    tables = ["Provinces", "Forts", "Income", "Gem Income", "Research", "Dominion", "Army Size", "Victory Points"]
    body = "".join(f"<h4>{t}</h4>\n<table>\n<tr>\n<td>Nation</td>\n<td>{t}</td>\n</tr>\n" + "".join(
        f"<tr>\n<td>{n}</td>\n<td>{v}</td>\n</tr>\n" for n, v in {"Independents": 0, "Na'Ba": 7, "Man": 4}.items())
        + "</table>\n" for t in tables if t not in rows.get("without", ()))
    return f"<h3>Dominions 6 Scores, g turn {turn}</h3>{body}"


def test_scores_are_read_by_nation():
    turn, stats = read_scores(page(12), {"Man": 57, "Na'Ba": 65, "Gone": 99})
    assert turn == 12 and stats[57]["income"] == 4 and stats[65]["throne_points"] == 7
    assert stats[99]["provinces"] == 0


def test_a_score_page_missing_a_table_is_refused():
    with pytest.raises(ValueError, match="income"):
        read_scores(page(without=("Income",)), {"Man": 57})


def stats(a, b, points=(0, 0)):
    return {n: dict(provinces=c, forts=1, income=c * 100, gems=1, research=1, dominion=1, army=10, throne_points=p)
            for n, c, p in zip(NAMES, (a, b), points)}


def fight(attacker, defender, land, owner, winner, mode=2, fort=0):
    return (f"  {attacker} vs {defender} in lnr {land} (castlemode {mode}) lsatt0 lsdef0 xvcr-1\n"
            f"initbattle lnr{land} speclnr{land} castlemode{mode} fort{fort} landowner{owner} highfarkillrit -1\n"
            f"_____ the winner is {winner} _____\n")


@pytest.fixture
def tracker():
    return Tracker({1: 50, 2: 57}, NAMES, {3: "Greyshrine", 4: "Blacklea"})


def test_battles_move_provinces(tracker):
    t = tracker.read(fight(50, 0, 3, 0, 50) + fight(57, 0, 4, 0, 57) + fight(57, 50, 3, 50, 50), 2, stats(2, 2))
    assert t.changes == [(3, 50), (4, 57)] and not t.mismatch
    assert [e.text for e in t.events] == ["Arcoscephale took Greyshrine from independents.", "Man took Blacklea from independents.",
                                          "Arcoscephale held Greyshrine against Man."]


def test_assassinations_and_monster_brawls_move_nothing(tracker):
    t = tracker.read(fight(57, 50, 0, 50, 57, mode=0) + fight(4, 0, 3, 0, 4), 2, stats(1, 1))
    assert t.changes == [] and t.events == [] and not t.mismatch


def test_a_garrison_that_breaks_out_retakes_the_land(tracker):
    tracker.read(fight(50, 57, 2, 57, 50, fort=3), 2, stats(2, 0))
    t = tracker.read(fight(57, 50, 2, 50, 57, mode=0, fort=3), 3, stats(1, 1))
    assert t.changes == [(2, 57)] and not t.mismatch


def test_surviving_a_siege_does_not_win_back_the_land(tracker):
    tracker.read(fight(50, 57, 2, 57, 50, fort=3), 2, stats(2, 0))
    assert tracker.read(fight(50, 57, 2, 50, 57, mode=1, fort=3), 3, stats(2, 0)).changes == []


def test_a_quiet_conquest_is_reported_then_corrected(tracker):
    t = tracker.read("", 2, stats(2, 1))
    assert t.mismatch == {50: -1}
    t = tracker.read(fight(57, 50, 3, 50, 50), 3, stats(2, 1))       # the next battle there names the owner
    assert not t.mismatch and t.changes == [(3, 50)]


def test_ownership_from_the_save_settles_it(tracker):
    t = tracker.read("", 2, stats(2, 1), {1: 50, 2: 57, 3: 50, 4: 0})
    assert t.from_save and not t.mismatch and t.changes == [(3, 50)]


def test_a_throne_claim_finds_its_nation_and_place(tracker):
    tracker.read(fight(57, 0, 3, 0, 57) + "  friendly move: Ada the Bishop (unr 5, hp 9, lnr 2) moving from 2 to 3\n", 2, stats(1, 2))
    claim = "Ada the Bishop claiming a throne\nmsg to -2: 'Ada the Bishop has claimed The White Throne in the name of X.'\n"
    e, = tracker.read(claim, 3, stats(1, 2, (0, 1))).events
    assert (e.kind, e.province, e.nations) == ("throne", 3, [57])
    assert e.text == "Man claimed The White Throne at Greyshrine."


def test_a_claim_from_an_unknown_place_does_not_guess_one(tracker):
    tracker.read("", 2, stats(1, 1))
    e, = tracker.read("msg to -2: 'Bo the Monk has claimed The Dark Throne in the name of Y.'\n", 3, stats(1, 1, (1, 0))).events
    assert e.province is None and e.nations == [50]


def test_losing_everything_is_said_once(tracker):
    tracker.read("", 2, stats(1, 1))
    gone = stats(2, 0)
    gone[57]["forts"] = 0
    assert [e.text for e in tracker.read(fight(50, 57, 2, 57, 50), 3, gone).events][-1] == "Man lost their last province."
    assert tracker.read("", 4, gone).events == []


# -- the save reader ---------------------------------------------------------------
LINKED = {1: [2, 3], 2: [1, 3], 3: [1, 2, 4], 4: [3]}


def make_save(owners, *, queue=None, searches=None, name=game_name(ARENA_GAME), version=VERSION):
    """A made-up file with the same skeleton as a save; not one the game would load."""
    out = bytearray(MAGIC + bytes(4) + struct.pack("<II", version, 7)).ljust(38, b"\0") + name + bytes(200)
    for n, row in LINKED.items():
        site = struct.pack("<hhh", 0, 1, 0).ljust(OWNER, b"\0") + OWNED + SEARCHED.pack(50, 0, 1) + END     # a magic site that looks almost like it
        body = struct.pack("<hhh", owners[n], owners[n], -1).ljust(OWNER, b"\0") + OWNED
        body += b"".join(SEARCHED.pack(*s) for s in (searches or {}).get(n, ())) + END
        body += (queue or {}).get(n, b"") + bytes(12) + struct.pack("<i", 100 * n) + bytes(-POPULATION - 4)
        out += bytes(60) + body + bytes(LINKS) + struct.pack(f"<{len(row)}h", *row) + bytes(80)
    return bytes(out)


def put(tmp_path, data, name="ftherlnd"):
    (tmp_path / name).write_bytes(data)
    return tmp_path / name


def test_owners_are_read_past_a_build_queue(tmp_path):
    owners = {1: 50, 2: 57, 3: 0, 4: 2}
    got = read_save(put(tmp_path, make_save(owners, queue={1: b"\x0f\0" * 40})), LINKED, {50, 57})
    assert got.turn == 7 and got.owners == {1: 50, 2: 57, 3: 0, 4: 0} and got.population[2] == 2000


def test_owners_are_read_where_somebody_searched_for_magic_sites(tmp_path):
    owners = {1: 50, 2: 57, 3: 57, 4: 0}
    looked = {2: [(57, 4, 9)], 3: [(50, 0, 2), (50, 9, 1), (57, 4, 9)]}
    assert read_save(put(tmp_path, make_save(owners, searches=looked)), LINKED, {50, 57}).owners == owners
    with pytest.raises(SaveError, match="province 2 is unclear"):               # no path has the number 12
        read_save(put(tmp_path, make_save(owners, searches={2: [(57, 12, 9)]})), LINKED, {50, 57})


@pytest.mark.parametrize("change, why", [
    ({"name": bytes(12)}, "not made by the arena"),
    ({"version": 700}, "version 700"),
])
def test_other_peoples_games_and_other_versions_stay_closed(tmp_path, change, why):
    with pytest.raises(SaveError, match=why):
        read_save(put(tmp_path, make_save(dict.fromkeys(LINKED, 50), **change)), LINKED, {50})


def test_a_province_full_of_sites_is_still_read_but_a_wild_gap_is_not(tmp_path):
    owners = {1: 50, 2: 57, 3: 57, 4: 50}
    assert read_save(put(tmp_path, make_save(owners, queue={3: bytes(6400)})), LINKED, {50, 57}).owners == owners
    with pytest.raises(SaveError, match="too large"):
        read_save(put(tmp_path, make_save(owners, queue={3: bytes(12000)})), LINKED, {50, 57})


def test_turn_files_are_refused_unread(tmp_path):
    with pytest.raises(SaveError, match="host's own save"):
        read_save(tmp_path / "mid_ulm.trn", LINKED, {50})


def test_a_save_that_does_not_fit_the_map_is_refused(tmp_path):
    file = put(tmp_path, make_save(dict.fromkeys(LINKED, 50)))
    with pytest.raises(SaveError, match="could not be recognised"):
        read_save(file, LINKED | {4: [3, 9]}, {50})
    with pytest.raises(SaveError, match="unclear"):
        read_save(file, LINKED, {57})                               # 50 is not in this game


# -- maps for the arena --------------------------------------------------------------
def test_a_map_with_only_fixed_starts_can_be_played(shipped, tmp_path):
    source = tmp_path / shipped.name
    shutil.copytree(shipped.folder, source)
    file = source / f"{shipped.name}.map"
    text = file.read_text("latin-1")
    lands = run_game.start_lands(text)
    file.write_text(re.sub(r"^#start (\d+)", r"#specstart 80 \1", text, flags=re.M), "latin-1")
    assert play.prepare_map(source, tmp_path / "copy", [57, 50, 61, 51], 60)[0] == lands


def test_the_copy_fixes_starts_and_parks_the_human(shipped, world, tmp_path):
    before = {f.name: f.read_bytes() for f in shipped.folder.iterdir()}
    starts, places, links = play.prepare_map(shipped.folder, tmp_path, [57, 50, 61, 51], 60)
    assert {f.name: f.read_bytes() for f in shipped.folder.iterdir()} == before
    assert starts == [shipped.numbers[p][i] for p, i in world.starts()]
    total = sum(len(p.provinces) for p in world.planes)
    text = (tmp_path / shipped.name / f"{shipped.name}.map").read_text("latin-1")
    assert text.count("#specstart") == 5 and f"#specstart 60 {total + 1}" in text
    g = world.gates[0]
    number = war_replay.game_numbers(shipped.numbers)
    a, b = number[g.plane_a, g.prov_a], number[g.plane_b, g.prov_b]
    assert len(set(number.values())) == total == max(number.values())
    assert b in links[a] and a in links[b] and total + 1 not in links
    # One province is not enough: an event can wipe out its dominion, and then the seat's god dies and ends the game.
    planes = sorted((tmp_path / shipped.name).glob("*_plane*.map"), key=lambda f: int(f.stem.rsplit("plane", 1)[1]))
    room = planes[-1].read_text("latin-1")
    assert [f"#neighbour 1 {n}" in room for n in range(2, play.ROOMS + 1)] == [True] * (play.ROOMS - 1)
    painted = {}
    for x, y, w, n in re.findall(r"^#pb (\d+) (\d+) (\d+) (\d+)$", room, re.M):
        painted.setdefault(int(y), []).append((int(x), int(w), int(n)))
    for runs in painted.values():
        assert sum(w for _, w, _ in runs) == play.PARK and {n for *_, n in runs} == set(range(1, play.ROOMS + 1))


def test_bad_nation_lists_are_refused(shipped, tmp_path):
    for k, nations in enumerate(([57, 50], [57, 57, 50, 51], [60, 57, 50, 51])):
        with pytest.raises(ValueError):
            play.prepare_map(shipped.folder, tmp_path / str(k), nations, 60)


# -- statistics ----------------------------------------------------------------------
def fake_games(starts, nations, squares, noise, seed=0):
    """Games whose truth we know: income is start strength times nation strength times luck."""
    rng, dice, n, logs = random.Random(seed), np.random.default_rng(seed), len(starts), []
    for s in range(squares):
        for row in latin_square(n, rng):
            pay = {k: 1000 * (1 + starts[i] + nations[k] + dice.normal(0, noise)) for i, k in enumerate(row)}
            turn = Turn(25, {k: {"income": int(v), "provinces": 1} for k, v in pay.items()})
            logs.append(GameLog("m", list(row), list(range(n)), {}, [turn], s))
    return logs


def test_latin_square_gives_every_nation_every_start():
    square = latin_square(5, random.Random(3))
    assert all(sorted(row) == [0, 1, 2, 3, 4] for row in square + [list(c) for c in zip(*square)])


def test_start_strength_is_separated_from_nation_strength():
    r = analyse(fake_games([0.3, -0.3, 0, 0], [0.5, 0, 0, -0.5], 3, 0.05))
    assert r.effects[0] == pytest.approx(30, abs=6) and r.effects[1] == pytest.approx(-30, abs=6)
    assert r.nations[0] == pytest.approx(50, abs=6)
    assert "start 1 is stronger" in r.verdict and "start 2 is weaker" in r.verdict


def test_it_admits_when_it_cannot_tell():
    r = analyse(fake_games([0.05, -0.05, 0, 0], [0, 0, 0, 0], 2, 0.5, seed=1))
    assert r.verdict == "Not enough games to tell the starts apart." and r.games_needed > r.games
    assert analyse(fake_games([0, 0], [0, 0], 1, 0.1)).verdict == "Not enough games to tell."


def test_equal_starts_are_called_fair_and_rarely_accused():
    assert analyse(fake_games([0] * 4, [0.2, 0, 0, -0.2], 6, 0.05)).verdict.startswith("Fair")
    accused = sum("not equal" in analyse(fake_games([0] * 4, [0.3, 0, 0, -0.3], 3, 0.4, s)).verdict for s in range(300))
    assert 5 <= accused <= 28                                       # 5% promised: 15 of 300 expected


def test_the_interval_holds_as_often_as_promised():
    truth = np.array([10, -10, 5, -5])
    hits = 0
    for s in range(300):
        r = analyse(fake_games(truth / 100, [0.2, 0, 0, -0.2], 3, 0.3, s))
        hits += bool((np.abs(np.array(r.effects) - truth) <= r.margin + 0.1).all())
    assert hits >= 275                                              # 95% promised: 285 expected


def test_unfinished_squares_are_left_out():
    logs = fake_games([0.1, -0.1, 0, 0], [0] * 4, 3, 0.1)
    r = analyse(logs[:-1])
    assert (r.games, r.dropped) == (8, 3)


def test_a_failed_game_is_reported_and_a_rerun_fills_the_gap(world, tmp_path, monkeypatch):
    T = sys.modules["claudeminions.ai_wars.tournament"]                       # the package exports a function of that name
    calls, broken = [], [True]

    def pretend(folder, row, turns, seed, progress):
        calls.append(row)
        if broken and len(calls) == 2:
            raise RuntimeError("The game fell over.")
        done = Turn(turns, {n: {"income": 100 + n + len(calls)} for n in row})
        return GameLog("m", row, [1, 2, 3, 4], {}, [done], seed, settings={"turns": turns, "map": play.map_mark(folder)})
    monkeypatch.setattr(T, "play_war", pretend)
    monkeypatch.setattr(T, "home_kinds", lambda w: ["land"] * 4)
    go = dict(nations=[50, 51, 57, 61], workers=1, out=tmp_path)
    result, logs = T.tournament(world, 8, 5, **go)
    assert len(logs) == 7 and (result.games, result.dropped) == (4, 4) and result.problems == ["Game 2: The game fell over."]
    broken.clear()
    result, logs = T.tournament(world, 8, 5, **go)
    assert len(calls) == 9 and (result.games, result.dropped, result.problems) == (8, 0, [])
    monkeypatch.setattr(T, "map_mark", lambda folder: "another map")
    with pytest.raises(ValueError, match="another map"):
        T.tournament(world, 8, 5, **go)


def test_games_from_different_maps_are_never_pooled():
    logs = fake_games([0, 0], [0, 0], 2, 0.1)
    logs[0].settings["map"] = "elsewhere"
    with pytest.raises(ValueError, match="different maps"):
        analyse(logs)


def test_compare_centres_each_map_and_admits_doubt():
    good = compare([[1, 2, 3, 4], [11, 12, 13, 14]], [[10, 20, 30, 41], [1, 2, 3, 5]])
    assert good["r"] > 0.7 and good["low"] < good["r"] < good["high"]
    assert "Not enough" in compare([[1, 2, 1, 2]] * 2, [[1, 1, 2, 2]] * 2)["text"]
    assert compare([[1, 2]], [[1, 2]])["r"] is None


# -- the replay ------------------------------------------------------------------------
@pytest.fixture
def war_log(world, shipped):
    nations = [57, 50, 61, 51]
    names = {57: "Man", 50: "Arcoscephale", 61: "Marignon", 51: "Phlegra"}
    starts = [shipped.numbers[p][i] for p, i in world.starts()]
    number = war_replay.game_numbers(shipped.numbers)
    open_land = [[number[pi, p.index] for p in plane.provinces if p.passable and p.start is None]
                 for pi, plane in enumerate(world.planes)]
    free = [open_land[0][0], open_land[1][0], open_land[1][-1]]            # one above ground, two below

    def turn(number, counts, changes, events):
        keys = ("forts", "income", "gems", "research", "dominion", "army", "throne_points")
        return Turn(number, {n: {"provinces": c, **dict.fromkeys(keys, 1)} for n, c in zip(nations, counts)}, changes, events,
                    from_save=True)
    return GameLog("m", nations, starts, names, [
        turn(2, (2, 1, 1, 1), [(free[0], 57)], [Event("battle", free[0], [57], "Man took A from independents.", 57, 0, True, "A")]),
        turn(3, (1, 2, 1, 1), [(free[0], 50)], [Event("battle", free[0], [50, 57], "Arcoscephale took A from Man.", 50, 57, True, "A")]),
        turn(4, (2, 3, 1, 1), [(free[0], 57), (free[1], 50), (free[2], 50)],
             [Event("battle", free[0], [57, 50], "Man took A from Arcoscephale.", 57, 50, True, "A")])])


def test_replay_adds_up_and_the_app_accepts_it(war_log, world, shipped):
    from claudeminions.map_maker.app.war_replay import prepare
    r = json.loads(json.dumps(war_replay.build(war_log, world, shipped.numbers)))
    held = {}
    for t in r["turns"]:
        for plane, prov, who in t["owners"]:
            held[plane, prov] = who
        for k, s in t["stats"].items():
            assert sum(v == int(k) for v in held.values()) == s["provinces"]
    assert r["exact"] is True and prepare(r, world)["turns"][-1]["counts"] == [2, 3, 1, 1]
    assert r["turns"][0]["season"] == "Early Spring" and r["turns"][2]["summary"].endswith("Arcoscephale took the lead from Man.")


def test_caves_and_capitals_land_where_they_belong(war_log, world, shipped):
    r = war_replay.build(war_log, world, shipped.numbers)
    assert [tuple(p["start"]) for p in r["players"]] == world.starts()
    assert [tuple(o[:2]) for o in r["turns"][0]["owners"]] == world.starts()
    assert {o[0] for o in r["turns"][3]["owners"]} == {0, 1}
    assert all(world.planes[a].provinces[b].passable for t in r["turns"] for a, b, _ in t["owners"])


def test_a_log_from_another_world_is_refused(war_log, world, shipped):
    war_log.starts[0] += 1
    with pytest.raises(ValueError, match="capitals"):
        war_replay.build(war_log, world, shipped.numbers)


def test_one_rebuilt_turn_means_the_replay_is_not_exact(war_log, world, shipped):
    war_log.turns[1].from_save = False
    r = war_replay.build(war_log, world, shipped.numbers)
    assert r["exact"] is False and "pieced together" in r["note"]


def test_the_story_only_says_what_happened(war_log):
    text = " ".join(war_replay.story(war_log))
    assert "A changed hands 3 times." in text and "Man against Arcoscephale" in text.replace("Arcoscephale against Man", "Man against Arcoscephale")
    assert "Arcoscephale held the most land, 3 provinces, ahead since turn 3" in text
    assert "Throne" not in text and "last province" not in text


def test_seasons_go_round():
    assert [war_replay.season(t) for t in (1, 3, 12, 13)] == ["Early Spring", "Late Spring", "Late Winter", "Early Spring"]


def test_gif_has_a_frame_per_turn(war_log, world, shipped, tmp_path):
    r = war_replay.build(war_log, world, shipped.numbers)
    art = [np.full((90, 160, 3), 120, np.uint8) for _ in world.planes]
    im = Image.open(war_replay.save_gif(r, world, tmp_path / "a" / "war.gif", art, width=360))
    assert im.n_frames == 4 and im.width == 360


def test_the_games_last_words_are_passed_on():
    from claudeminions.dominions.run_game import RunResult
    assert play.last_words(RunResult(1, "Något gick fel!\n  bad thing 7\n", "")) == "bad thing 7"
    assert play.last_words(RunResult(None, "", "")) == "it took too long."
    assert "0xc0000005" in play.last_words(RunResult(-1073741819, "a\nb\n", ""))


def test_an_early_end_keeps_the_lines_before_it():
    assert play.before_the_end("a\n\nb\nc\nd\nGame Over!\nlater") == "b / c / d"
    assert play.before_the_end("Game Over!") == "it gave no reason."


# -- the real thing ----------------------------------------------------------------------
@pytest.mark.game
@pytest.mark.skipif(bool(ready()), reason=ready() or "ready")
def test_a_real_war_with_a_stop_button(shipped, world, tmp_path):
    log = play_war(shipped.folder, None, 4, 1, keep=tmp_path)
    assert len(log.turns) == 4 and not log.stopped and log.exact
    number = war_replay.game_numbers(shipped.numbers)
    assert log.starts == [number[at] for at in world.starts()]
    assert GameLog.from_dict(json.loads(json.dumps(log.to_dict()))) == log

    def stop(part, text=""):
        if part > 0:
            raise KeyError("stop")
    with pytest.raises(KeyError):
        play_war(shipped.folder, log.nations, 4, progress=stop)
