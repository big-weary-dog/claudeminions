"""Comparisons that can be trusted: what is lost is counted, games with holes are left out, and the rule is judged. Nothing here plays."""
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace as N

import pytest

from claudeminions.bot_lab import measured_game
from claudeminions.bot_lab.part_scores import compare_versions, table
from claudeminions.dominions import hosted_game
from claudeminions.dominions.hosted_game import Match, write_whole
from claudeminions.dominions.order_file import OrderError

spec = importlib.util.spec_from_file_location("measure_expansion", Path(__file__).resolve().parents[2] / "scripts" / "measure_expansion.py")
measure_expansion = importlib.util.module_from_spec(spec)
spec.loader.exec_module(measure_expansion)


def match(views: dict) -> Match:
    """A game whose turns are made up: a view, or the error that reading it raises."""
    m = Match.__new__(Match)
    m.about = {"bots": {str(n): {"temper": "steward", "seed": 1, "memory": {}} for n in views}}

    def view(n):
        if isinstance(views[n], Exception):
            raise views[n]
        return views[n]
    m.view = view
    m.turn_file = lambda n: Path(__file__) if n in views else Path("no such file")
    return m


def test_a_turn_that_cannot_be_read_is_noted_and_a_dead_nation_is_not():
    dead = N(mine=set(), orders=N(turn=2))
    m = match({5: OrderError("torn"), 6: dead, 7: N(mine={1}, orders=N(turn=2))})
    assert m._bots(3) == {}
    assert [(g["nation"], g["month"]) for g in m.gaps] == [(5, 3), (7, 3)]
    assert "torn" in m.gaps[0]["why"] and "month 2" in m.gaps[1]["why"]


def test_a_nation_that_is_wiped_out_has_no_lands_and_the_game_goes_on(tmp_path, monkeypatch):
    """Dominions deletes the turn file of a player who is wiped out. Here that is the first seat, by which the month used to be told."""
    m = Match.__new__(Match)
    m.folder, m.save_folder, m.seats, m.ground, m.kinds = tmp_path, tmp_path / "saved", [5, 6], N(names={}), {}
    m.about = {"bots": {str(n): {"temper": "steward", "seed": 1, "memory": {}} for n in m.seats}}
    m.save_folder.mkdir(parents=True)
    state, turns = m.save_folder / "ftherlnd", {n: m.turn_file(n) for n in m.seats}
    for file in (state, *turns.values()):
        file.write_text("month 1")
    orders = N(turn=1, nation=6, commanders=[], write=lambda file: None)
    monkeypatch.setattr(hosted_game.OrderFile, "from_turn", lambda file: orders)
    monkeypatch.setattr(m, "_bots", lambda turn: {})
    monkeypatch.setattr(hosted_game, "read_battles", lambda *_: [])
    m.minds, m.gaps = {}, []

    def hosting(*_, **__):
        state.write_text(state.read_text() + " and on")
        turns[5].unlink(missing_ok=True)
        return N(log="", code=0, seconds=1)
    monkeypatch.setattr(hosted_game.run_game, "run_game", hosting)
    for _ in range(2):                                  # the month it goes, and one without it
        done = m.host(replays=False)
        assert not done.ended and not done.gaps and m.look(5) == (None, "")
    with pytest.raises(OrderError, match="wiped out"):              # what the text adventure takes as its end
        Match.view(m, 5)
    turns[6].unlink()
    with pytest.raises(hosted_game.MatchError, match="Nobody is left"):
        m.host(replays=False)


def test_a_file_is_replaced_whole(tmp_path):
    file = tmp_path / "match.json"
    file.write_text("old")
    write_whole(file, "new")
    assert file.read_text() == "new" and list(tmp_path.iterdir()) == [file]


def test_losses_are_counted_in_attack_and_defence():
    unit = lambda number, owner: N(number=number, owner=owner)                                          # noqa: E731
    dead = [("Captain", 1, "", ""), *[("Spear", n, "", "") for n in (2, 3, 4, 5)], ("Militia", 90, "", "")]
    units = [*[unit(n, 60) for n in range(1, 6)], unit(20, 61)]
    b = N(sides=(61, 60), attacker=61, defender=60, units=units, leaders=[N(unit=unit(1, 60))], rounds=[N(deaths=dead)],
          guards={"Militia": 10}, whose=lambda name, number: "defender")
    assert measured_game.lost([b], 60) == {"soldiers lost": 4, "commanders lost": 1, "armies lost": 1}
    assert measured_game.lost([b], 70) == {"soldiers lost": 0, "commanders lost": 0, "armies lost": 0}


def game(seed: int, lands: int, **more) -> dict:
    row = {"nation": 70, "month": 1, "left": 10, "forts": 1, "scholars": 2}
    return {"map": "m", "seed": seed, "curves": {"70": [1, lands]}, "rows": [row], "fights": [], "stopped": "", "seconds": 1, **more}


def test_spoiled_games_are_left_out_on_both_sides(tmp_path, monkeypatch):
    monkeypatch.setattr(measure_expansion, "OUT", tmp_path)
    gap = [{"nation": 70, "month": 1, "why": "OrderError: torn"}]
    (tmp_path / "a.json").write_text(json.dumps({"dials": {}, "games": [game(1, 5), game(2, 5), game(3, 5)]}))
    (tmp_path / "b.json").write_text(json.dumps({"dials": {}, "games": [game(1, 6), game(2, 6, gaps=gap)],
                                                 "lost": [{"map": "m", "seed": 3, "why": "MatchError: no room"}]}))
    _, lots, notes = measure_expansion.counted(["a", "b"])
    assert [[g["seed"] for g in lot] for lot in lots] == [[1], [1]]
    text = "\n".join(notes)
    assert "2 of 3" in text and "torn" in text and "no room" in text and "unreadable turns 1" in text


def test_games_that_began_from_other_homes_are_not_paired(tmp_path, monkeypatch):
    monkeypatch.setattr(measure_expansion, "OUT", tmp_path)
    (tmp_path / "a.json").write_text(json.dumps({"dials": {}, "games": [game(1, 5, start="x"), game(2, 5, start="y"), game(3, 5)]}))
    (tmp_path / "b.json").write_text(json.dumps({"dials": {}, "games": [game(1, 6, start="x"), game(2, 6, start="z"), game(3, 6, start="w")]}))
    _, lots, notes = measure_expansion.counted(["a", "b"])
    assert [[g["seed"] for g in lot] for lot in lots] == [[1, 3], [1, 3]]
    text = "\n".join(notes)
    assert "1 of 3" in text and "other homes 1" in text and "NOT CHECKED" in text and "1 games" in text


def test_the_table_pairs_games_and_shows_a_dash_for_what_old_records_lack():
    pairs = table.paired([game(1, 5), game(2, 8)], [game(1, 7), game(2, 9)])
    lands = pairs["lands"]
    assert (lands.a, lands.b, lands.gap) == (6.5, 8, 1.5) and lands.margin == pytest.approx(1.0)       # two standard errors of 2 and 1
    assert pairs["research"] is None and pairs["mages"].gap == 0
    assert any(line.startswith("research levels") and " - " in line for line in table.side_by_side(pairs, "a", "b"))


def pair(*gaps: float) -> table.Pair:
    return table.Pair(0, 0, list(gaps))


@pytest.mark.parametrize("top, mages, result", [
    ([2, 2.2, 1.8, 2, 2], [0, 0, 0, 0, 0], "MET"),
    ([0, 0.1, -0.1, 0, 0], [0, 0, 0, 0, 0], "NOT MET"),
    ([2, 2, 2, 2, 2], [-2, -2, -2, -2, -2], "NOT MET"),
    ([4, -2, 3, 0, 1], [0, 0, 0, 0, 0], "CANNOT BE TOLD YET"),
    ([2, 2], [0, 0], "CANNOT BE TOLD YET"),
])
def test_the_rule(top, mages, result):
    said = table.verdict({"win": {"top": 1.0}, "keep": {"mages": 0.5}}, {"top": pair(*top), "mages": pair(*mages)})
    assert said[0].startswith(f"THE RULE IS {result}")
    if result.startswith("CANNOT"):
        assert "games would settle it" in said[0]


def test_a_drop_in_losses_is_a_gain():
    assert table.verdict({"win": {"soldiers": 5}}, {"soldiers": pair(-9, -10, -11, -10, -10)})[0] == "THE RULE IS MET"


@pytest.mark.parametrize("gains, left, over", [
    ([0] * 5, 1, False),                        # too few to say
    ([0] * 6, 6, True),
    ([0] * 6, 42, False),                       # so many to come may still turn it
    ([1] * 6, 6, False),
    ([-9] * 12, 0, False),                      # all are played: the usual verdict holds
    ([4, -4, 4, -4, 4, -4], 6, False),          # they differ so much that the average says little
])
def test_a_comparison_is_hopeless_when_the_gain_is_out_of_reach(gains, left, over):
    assert compare_versions.hopeless(gains, 1.0, left) is over


def test_a_stopped_comparison_is_never_met():
    said = table.verdict({"win": {"top": 1.0}}, {"top": pair(2, 2, 2, 2, 2)}, {"after": 7, "of": 24})[0]
    assert said.startswith("THE RULE IS NOT MET: stopped after 7 of 24 starts, by the rule.")


class Eager:
    """A pool that plays in this process, the last start of each lot first. With *cut*, one game of the 7th start is played before all others."""
    cut = False

    def __init__(self, workers, listen, given):
        listen(*given)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        measure_expansion.ENOUGH = None

    def imap_unordered(self, play, jobs):
        if self.cut:
            yield play(jobs.pop(12))
        for i in range(0, len(jobs), 4):
            yield from map(play, reversed(jobs[i:i + 4]))


@pytest.mark.parametrize("gain, more, after, played", [
    (0, [], 6, 6), (2, [], None, 12), (0, ["--play-all"], None, 12), (0, ["broken"], 7, 8),
    (0, ["wiped out"], None, 12),                       # one nation loses all it had with today's bot: 0 lands, not the last number it was seen with
    (0, ["cut"], 6, 7),                                 # the first game of the 7th start was running when the rule stopped the rest
])
def test_ab_begins_no_games_once_it_is_hopeless(tmp_path, monkeypatch, capsys, gain, more, after, played):
    def one_game(world, seed, months, sides, traced, god):
        if "broken" in more and seed == 2:
            raise OSError("no room")
        curves = {n: [1, 5 + (gain if settings else 0)] if settings or "wiped out" not in more or n != measured_game.LEADERS[0] else [5] for n, settings in sides.items()}
        return game(seed, 0, curves={str(n): c for n, c in curves.items()}, rows=[], settings={str(n): s for n, s in sides.items()}, map=world.name)
    monkeypatch.setattr(measure_expansion, "OUT", tmp_path)
    monkeypatch.setattr(measure_expansion, "Pool", Eager)
    monkeypatch.setattr(Eager, "cut", "cut" in more)
    monkeypatch.setattr(measure_expansion, "versus", lambda tags: None)
    monkeypatch.setattr(measured_game, "nations", lambda world, seed: list(measured_game.LEADERS[:2]))
    monkeypatch.setattr(measured_game, "play", one_game)
    args = N(a=[], b=[("plan", "careful")], tag="t", win=("top", 1.0), keep=[], maps=[tmp_path], seeds=range(1, 13), months=1, trace=False, god="imprisoned",
             workers=1, play_all="--play-all" in more)
    measure_expansion.ab(args)
    kept = json.loads((tmp_path / "t_b.json").read_text())
    assert kept["stopped"] == (after and {"after": after, "of": 12}) and len(kept["games"]) + len(kept["lost"]) == played
    assert [x["why"] for x in kept["lost"]] == {"broken": ["OSError: no room; OSError: no room"], "cut": ["stopped before its second game"]}.get("".join(more), [])


def test_a_run_says_that_nobody_hired_mercenaries(tmp_path, monkeypatch):
    monkeypatch.setattr(measure_expansion, "OUT", tmp_path)
    measure_expansion.keep("t", {"nerve": 1.0}, [], [])
    now = json.loads((tmp_path / "t.json").read_text())["dials"]
    assert now == {"mercenaries": "none", "nerve": 1.0}
    assert measure_expansion.differ({"nerve": 1.0}, now) == {"mercenaries"}         # a run from before says nothing: it hired
