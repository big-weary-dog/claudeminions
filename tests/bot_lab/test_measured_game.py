"""Two versions of the bot are compared from one and the same first turn."""
from pathlib import Path

import pytest

from claudeminions.bot_lab import measured_game
from claudeminions.dominions.hosted_game import Match


@pytest.fixture
def world(tmp_path, monkeypatch):
    here = tmp_path / "maps" / "isle"
    here.mkdir(parents=True)
    (here / "isle.map").write_text("#start 1\n#start 2\n")
    made = []

    def create(folder, world, who, **_):
        made.append(folder)
        (folder / "savedgames" / "g").mkdir(parents=True)
        (folder / "savedgames" / "g" / "ftherlnd").write_text(f"draw {len(made)}")
        (folder / "match.json").write_text('{"seats": [60], "map": "isle"}')
        return Match(folder, {"seats": [60], "map": "isle"})

    ground = type("G", (), {"read": staticmethod(lambda _: type("One", (), {"starts": 2})())})
    monkeypatch.setattr("claudeminions.dominions.hosted_game.Ground", ground)
    monkeypatch.setattr(measured_game, "Ground", ground)
    monkeypatch.setattr(measured_game.Match, "create", create)
    return here, made


def drawn(folder: Path) -> str:
    return (folder / "savedgames" / "g" / "ftherlnd").read_text()


def test_a_first_turn_is_drawn_once_for_each_map_and_seed(world, tmp_path):
    here, made = world
    for name, seed in (("a", 1), ("b", 1), ("c", 2)):
        assert measured_game.begin(here, seed, tmp_path / name).folder == (tmp_path / name).resolve()
        assert (tmp_path / name / "maps" / "isle" / "isle.map").exists()
    assert [drawn(tmp_path / n) for n in "abc"] == ["draw 1", "draw 1", "draw 2"]
    assert len(list((tmp_path / "starts").iterdir())) == 2


def test_a_changed_map_gives_a_new_first_turn(world, tmp_path):
    here, made = world
    measured_game.begin(here, 1, tmp_path / "a")
    (here / "isle.map").write_text("#start 2\n#start 1\n")
    measured_game.begin(here, 1, tmp_path / "b")
    assert drawn(tmp_path / "b") == "draw 2"


def test_a_map_can_say_who_plays_on_it(world):
    here, _ = world
    assert measured_game.nations(here, 1) != measured_game.nations(here, 2)
    (here / "isle.map").write_text("#specstart 60 4\n#specstart 80 9\n")
    assert measured_game.nations(here, 1) == measured_game.nations(here, 2) == [60, 80]


def test_nations_fill_the_starts_that_a_map_leaves_open(world, monkeypatch):
    here, _ = world
    monkeypatch.setattr(measured_game.Ground, "read", lambda _: type("Six", (), {"starts": 6})())
    (here / "isle.map").write_text("".join(f"#start {n}\n" for n in range(1, 7)) + "#specstart 60 4\n#specstart 80 2\n")
    for seed in range(1, 4):
        who = measured_game.nations(here, seed)
        assert who[:2] == [60, 80] and len(who) == len(set(who)) == 6
