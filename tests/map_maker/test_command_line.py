"""Command line and the example plugins."""
import json

import pytest

from claudeminions import cli
from claudeminions.map_maker.app import engine
from claudeminions.map_maker.startup import bootstrap
from claudeminions.map_maker.world.config import MapConfig

SMALL = ["--players", "2", "--provinces-per-player", "9", "--candidates", "1", "--province-px", "90"]


@pytest.fixture(autouse=True, scope="module")
def loaded():
    """The built-in themes and landforms, whichever test runs first."""
    bootstrap()



def test_evaluate_json(capsys):
    cli.main(["evaluate", "--json", *SMALL])
    data = json.loads(capsys.readouterr().out)
    assert 0 <= data["balance"] <= 100 and data["metrics"]


def test_batch_names_a_best(capsys, tmp_path):
    out = tmp_path / "scores.json"
    assert cli.main(["batch", "--count", "2", "--seed", "10", "--out", str(out), *SMALL]) == 0
    assert "Best: seed 1" in capsys.readouterr().out
    assert [r["seed"] for r in json.loads(out.read_text())] == [10, 11]


def test_bad_values_give_one_line(capsys):
    assert cli.main(["evaluate", "--players", "1"]) == 2
    err = capsys.readouterr().err
    assert err.startswith("Error: players") and err.count("\n") == 1


def test_config_file_and_flags_combine(tmp_path):
    engine.boot()
    f = tmp_path / "w.json"
    f.write_text(MapConfig(players=4, theme="savannah").to_json(), encoding="utf-8")
    args = cli.parser().parse_args(["evaluate", "--config", str(f), "--players", "5", "--no-winter"])
    c = cli.config_from(args)
    assert (c.players, c.theme, c.winter) == (5, "savannah", False)


def test_share_code_flag():
    from claudeminions.map_maker.app import sharing
    engine.boot()
    code = sharing.share_code(MapConfig(players=5, theme="savannah"))
    c = cli.config_from(cli.parser().parse_args(["evaluate", "--code", code, "--seed", "8"]))
    assert (c.players, c.theme, c.seed) == (5, "savannah", 8)


def test_broken_config_file(tmp_path, capsys):
    f = tmp_path / "w.json"
    f.write_text("{oops")
    assert cli.main(["evaluate", "--config", str(f)]) == 2
    assert "not valid JSON" in capsys.readouterr().err


def test_forge_writes_a_folder_that_lints(tmp_path, capsys):
    assert cli.main(["make-map", "--out", str(tmp_path), *SMALL]) in (0, 1)
    folder = next(p for p in tmp_path.iterdir() if p.is_dir())
    assert list(folder.glob("*.map"))
    assert MapConfig.from_dict(json.loads(next(tmp_path.glob("*.settings.json")).read_text(encoding="utf-8"))).players == 2
    assert cli.main(["lint", str(folder)]) == 0
    assert cli.main(["lint", str(tmp_path / "nowhere")]) == 2


def test_plugins_lists_examples(capsys):
    assert cli.main(["plugins"]) == 0
    text = capsys.readouterr().out
    assert all(w in text for w in ("kraken", "starfall", "fallen_stars", "last_stands"))


def forge(**kw):
    return engine.forge(MapConfig(candidates=1, **kw).validate())


@pytest.mark.parametrize("symmetry", ["none", "twin"])
def test_stars_fall_away_from_capitals(symmetry):
    w = forge(theme="starfall", players=6, symmetry=symmetry)
    plane = w.planes[0]
    hit = [p for p in plane.provinces if "meteor" in p.tags]
    assert hit and all(p.many_sites and p.terrain.value == "waste" and not p.throne for p in hit)
    caps = {p.index for p in plane.provinces if p.start is not None}
    assert not any(j in caps for p in hit for j in plane.neighbours(p.index))
    if symmetry == "twin":
        n = len(plane.provinces)
        assert {(p.index + n // 2) % n for p in hit} == {p.index for p in hit}


def test_meteors_are_opt_in_elsewhere():
    assert not any("meteor" in p.tags for _, p in forge(players=4).provinces())
    assert any("meteor" in p.tags for _, p in forge(players=4, options={"meteors": 2}).provinces())
    assert any("whole number" in n for n in forge(players=4, options={"meteors": "lots"}).notes)


def test_kraken_has_coast_for_most():
    w = forge(landform="kraken", players=6)
    share = sum(p.is_water for p in w.planes[0].provinces) / len(w.planes[0].provinces)
    assert 0.15 < share < 0.4
    assert any(m.key == "last_stands" for m in w.scores.metrics)
