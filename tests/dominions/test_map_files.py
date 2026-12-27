"""Exporter, linter and game link. Tests marked ``game`` need Dominions 6 installed and are skipped otherwise."""
import json
import re
import shutil

import numpy as np
import pytest

from claudeminions.dominions import constants as K, export, install, lint, map_writer, run_game
from claudeminions.dominions.hosted_game import Ground
from claudeminions.dominions.map_reader import read_map, read_tga
from claudeminions.map_maker.make_map import forge_one
from claudeminions.map_maker.world.config import MapConfig
from claudeminions.map_maker.world.model import Border, Terrain


@pytest.fixture(scope="module")
def world():
    return forge_one(MapConfig(seed=3, players=4, candidates=1, province_px=90, underworld=True, name="Test World"))


@pytest.fixture(scope="module")
def exported(world, tmp_path_factory):
    return export(world, tmp_path_factory.mktemp("maps"))


@pytest.fixture
def copy(exported, tmp_path):
    """A private copy of the exported map that a test may damage."""
    def make(edit=None):
        d = tmp_path / exported.name
        shutil.copytree(exported.folder, d)
        if edit:
            f = d / f"{exported.name}.map"
            text = f.read_text()
            changed = edit(text)
            assert changed != text, "the edit did nothing"
            f.write_text(changed, newline="\n")
        return d
    return make


def codes(folder):
    return {p.code for p in lint(folder) if p.severity == "error"}


def test_clean_export_has_no_problems(exported):
    assert lint(exported.folder) == []
    assert {f.name for f in exported.files} == {
        "Test_World.map", "Test_World.tga", "Test_World_winter.tga", "Test_World_plane2.map", "Test_World_plane2.tga"}


@pytest.mark.parametrize("cfg", [
    dict(players=6, water_players=2, landform="archipelago"),
    dict(players=4, symmetry="twin", team_size=2),
    dict(players=5, cave_players=1, underworld=True, wrap="none"),
    dict(players=3, wrap="horizontal", landform="highlands"),
])
def test_varied_worlds_export_cleanly(cfg, tmp_path):
    r = export(forge_one(MapConfig(seed=11, candidates=1, province_px=90, winter=False, **cfg)), tmp_path)
    assert [p for p in lint(r.folder) if p.severity == "error"] == []


def test_numbers_run_bottom_up_then_left_to_right():
    # rows count from the top, so row 90 is the lowest
    assert map_writer.number_provinces([(10, 5), (90, 50), (90, 7), (40, 1)], 100) == [4, 2, 1, 3]


def test_tga_is_stored_bottom_row_first(tmp_path):
    img = np.zeros((4, 3, 3), np.uint8)
    img[0, 0] = (10, 20, 30)
    map_writer.write_tga(tmp_path / "a.tga", img)
    raw = (tmp_path / "a.tga").read_bytes()
    assert raw[18 + 3 * 3 * 3:][:3] == bytes((30, 20, 10))
    assert np.array_equal(read_tga(tmp_path / "a.tga"), img)


def test_runs_rebuild_the_picture():
    n = np.array([[1, 1, 2], [3, 3, 3], [2, 1, 1]])
    back = np.zeros_like(n)
    for x, y, length, p in map_writer.pixel_runs(n):
        back[2 - y, x:x + length] = p
    assert np.array_equal(back, n)


def test_painted_white_never_becomes_a_province(world, tmp_path):
    def snow(w, plane, winter, width, height):
        return np.full((height, width, 3), 255, np.uint8)
    r = export(world, tmp_path, render=snow)
    assert "province-count" not in codes(r.folder)
    assert (read_tga(r.folder / "Test_World.tga") == 255).all(-1).sum() == len(world.planes[0].provinces)


def test_terrain_and_borders_survive_the_trip(world, exported):
    plane, num = world.planes[0], exported.numbers[0]
    m = read_map(exported.map_path)
    masks = dict(m.rows("terrain"))
    for p in plane.provinces:
        assert bool(masks[num[p.index]] & K.SEA) == p.is_water
        assert bool(masks[num[p.index]] & K.GOOD_THRONE) == p.throne
    spec = {(a, b): s for a, b, s in m.rows("neighbourspec")}
    want = {Border.OPEN: 0, Border.PASS: 33, Border.RIVER: 2, Border.WALL: 36, Border.ROAD: 8, Border.BRIDGE: 16}
    for (a, b), kind in plane.borders.items():
        assert spec.get(tuple(sorted((num[a], num[b]))), 0) == want[kind]


def test_cave_plane_uses_the_games_own_flags(world, exported):
    m = read_map(exported.folder / "Test_World_plane2.map")
    masks = dict(m.rows("terrain"))
    assert all(v >> 59 & 1 for v in masks.values())
    for p in world.planes[1].provinces:
        assert bool(masks[exported.numbers[1][p.index]] >> 36 & 1) == (p.terrain is Terrain.CAVE_WALL)
    assert set(s for *_, s in m.rows("neighbourspec")) <= {4}


def test_specstart_uses_global_numbers_for_the_underworld(tmp_path):
    cfg = MapConfig(seed=5, players=3, cave_players=1, underworld=True, nations=[60, 50, 59], candidates=1,
                    province_px=90, winter=False)
    w = forge_one(cfg)
    r = export(w, tmp_path)
    spec = dict(read_map(r.map_path).rows("specstart"))
    assert set(spec) == {60, 50, 59}
    pi, prov = w.starts()[2]
    assert pi == 1 and spec[59] == len(w.planes[0].provinces) + r.numbers[1][prov]
    assert Ground.read(r.folder).starts == 3        # each start stands in the file twice, as #start and as #specstart


@pytest.mark.parametrize("code,edit", [
    ("no-mapsize", lambda s: re.sub(r"#mapsize.*\n", "", s)),
    ("image-size", lambda s: re.sub(r"#mapsize.*", "#mapsize 300 300", s)),
    ("unknown-command", lambda s: s.replace("#nodeepchoice", "#flibber 3")),
    ("bad-arguments", lambda s: s.replace("#pb 0 0", "#pb zero 0", 1)),
    ("pb-overlap", lambda s: s + "#pb 0 0 5 1\n"),
    ("pb-bounds", lambda s: s + "#pb 5 -1 5 1\n"),
    ("lonely-gate", lambda s: re.sub(r"#gate (\d+) 1\n", r"#gate \1 77\n", s)),
    ("deep-land", lambda s: re.sub(r"#terrain 1 \d+", "#terrain 1 2048", s)),
    ("sea-river", lambda s: re.sub(r"#terrain 1 \d+", "#terrain 1 12", s)),
    ("start-range", lambda s: s + "#start 9999\n"),
    ("spec-without-link", lambda s: s + "#neighbourspec 1 1 2\n"),
    ("land-on-start", lambda s: s + "#land " + re.search(r"#start (\d+)", s)[1] + "\n"),
    ("open-quote", lambda s: s.replace('#description "', "#description ", 1)),
    ("title-first", lambda s: s.replace("#dom2title", "#domversion 600\n#dom2title", 1)),
    ("numbering", lambda s: re.sub(r"(#pb \d+ \d+ \d+) (1|2)\n", lambda m: f"{m[1]} {3 - int(m[2])}\n", s)),
])
def test_linter_catches(code, edit, copy):
    assert code in codes(copy(edit))


def test_linter_catches_broken_images(copy):
    d = copy()
    img = d / f"{d.name}.tga"
    img.write_bytes(img.read_bytes()[:5000])
    assert "bad-image" in codes(d)
    img.unlink()
    assert "image-missing" in codes(d)


def test_reexport_removes_our_old_planes_only(world, tmp_path):
    r = export(world, tmp_path)
    note = r.folder / "my notes.txt"
    note.write_text("keep me")
    flat = forge_one(MapConfig(seed=3, players=4, candidates=1, province_px=90, name="Test World", winter=False))
    again = export(flat, tmp_path)
    assert again.folder == r.folder and note.exists()
    assert not (r.folder / "Test_World_plane2.map").exists() and not (r.folder / "Test_World_winter.tga").exists()


def test_never_overwrites_somebody_elses_map(world, exported, tmp_path):
    other = tmp_path / "Test_World"
    other.mkdir()
    (other / "Test_World.map").write_text("#dom2title Handmade\n")
    with pytest.raises(map_writer.ExportError):
        export(world, tmp_path)
    with pytest.raises(install.InstallError):
        install.install_map(exported.folder, tmp_path)
    assert (other / "Test_World.map").read_text() == "#dom2title Handmade\n"


def test_install_copies_and_replaces_our_own(exported, tmp_path):
    dest = install.install_map(exported.folder, tmp_path / "maps")
    assert lint(dest) == []
    assert install.install_map(exported.folder, tmp_path / "maps") == dest


def test_install_needs_the_game_to_have_run_once(exported, tmp_path, monkeypatch):
    monkeypatch.setenv("DOM6_CONF", str(tmp_path / "never"))
    monkeypatch.delenv("DOM6_LOCALMAPS", raising=False)
    with pytest.raises(install.InstallError, match="Start the game once"):
        install.install_map(exported.folder)


def test_finds_game_in_a_second_steam_library(tmp_path, monkeypatch):
    monkeypatch.delenv("DOM6_EXE", raising=False)
    steam, lib = tmp_path / "steam", tmp_path / "games"
    (steam / "steamapps").mkdir(parents=True)
    escaped = str(lib).replace("\\", "\\\\")
    (steam / "steamapps/libraryfolders.vdf").write_text(f'"1" {{ "path"  "{escaped}" }}')
    folder = lib / "steamapps/common/Dominions6"
    folder.mkdir(parents=True)
    for n in ("Dominions6.exe", "dom6_amd64"):
        (folder / n).write_text("")
    (lib / "steamapps/appmanifest_2511500.acf").write_text('"installdir" "Dominions6"\n"buildid" "42"')
    found = install.find_install([steam])
    assert found and found.folder == folder and found.build == "42"
    assert install.find_install([tmp_path / "nothing"]) is None


@pytest.mark.parametrize("name,expect", [
    ("The Bleak Isles!", "The_Bleak_Isles"), ("Pyr\u00e8ne's Rest", "Pyrenes_Rest"), ("   ", "Forged_World"),
    ("x_plane2", "x_realm2")])
def test_file_names_suit_the_game(name, expect):
    assert map_writer.file_name(name) == expect


@pytest.mark.parametrize("text,created,stage", [
    ("check cd-key\nCD-key missing", False, "licence"),
    ("Map specified by --mapfile was not found", False, "map_not_found"),
    ("bad #pb run", False, "parse"),
    ("N\u00e5got gick fel!\nmyloadmalloc: can't open 'x.tga'", False, "parse"),
    ("N\u00e5got gick fel!\nsomething new", False, "setup"),
    ("*** PSTT: no borders for plane 0", True, "created"),
    ("", False, "setup"),
])
def test_diagnosis(text, created, stage):
    assert run_game.diagnose(text, created)[0] == stage


def test_pretender_names():
    assert run_game.split_pretender("mid_ulm_0.2h") == (2, "mid_ulm.2h")
    assert run_game.split_pretender("late_man_12.2h") == (3, "late_man.2h")


def test_nation_table_is_sound():
    path = install.Path(map_writer.__file__).parents[1] / "map_maker/data/nations.json"
    table = json.loads(path.read_text("utf-8"))
    assert len({n["id"] for n in table}) == len(table) > 90
    for n in table:
        assert n["era"] in (1, 2, 3) and n["home"] in ("land", "water", "cave", "coast")
        for t in [n["cap"], *n["ring"]]:
            Terrain(t)


# -- with the real game ----------------------------------------------------------------------
needs_game = pytest.mark.skipif(install.find_install() is None, reason="Dominions 6 is not installed")
needs_god = pytest.mark.skipif(not run_game.pretender_files(), reason="no saved pretender to play with")


@pytest.mark.game
@needs_game
def test_nations_match_the_installed_game():
    ours = {n["id"]: (n["era"], n["name"]) for n in
            json.loads((install.Path(map_writer.__file__).parents[1] / "map_maker/data/nations.json").read_text("utf-8"))}
    assert ours == run_game.list_nations()


@pytest.mark.game
@needs_game
@needs_god
def test_real_game_plays_our_map(exported):
    check = run_game.check_in_game(exported.folder, turns=1, players=3)
    assert check.ok and check.stage_reached == "hosted", check.reason


@pytest.mark.game
@needs_game
@needs_god
def test_real_game_rejects_a_broken_map(copy):
    check = run_game.check_in_game(copy(lambda s: s.replace("#pb 0 0", "#pb zero 0", 1)))
    assert not check.ok and check.stage_reached == "parse" and "#pb" in check.reason
