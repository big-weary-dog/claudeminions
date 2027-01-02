"""Playing one game on twice from the same month (bot_lab/replay_decision.py, scripts/replay_decision.py), with a made-up game in place of the real one."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from claudeminions.bot_lab import measured_game, replay_decision

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import replay_decision as script  # noqa: E402

WORLD = Path(__file__).parents[2] / "out" / "mapnuke" / "nuke_a"


class Game:
    """A game whose state is one number for each nation: lands. Whoever gives the order "grow" gets one more next month."""

    def __init__(self, folder: Path):
        self.folder, self.turn, self.given = folder, 1, {}
        folder.mkdir(parents=True, exist_ok=True)
        if not (folder / "lands.json").exists():
            (folder / "lands.json").write_text(json.dumps({"turn": 1, "lands": {"5": 1, "6": 1}}))

    open = classmethod(lambda cls, folder: cls(folder))

    def state(self) -> dict:
        return json.loads((self.folder / "lands.json").read_text())

    def look(self, n, month):
        return SimpleNamespace(nation=n, lands=self.state()["lands"][str(n)]), ""

    def save(self, view):
        pass

    def host(self, replays):
        state = self.state()
        for n, orders in self.given.items():
            state["lands"][str(n)] += "grow" in orders
        state["turn"] += 1
        (self.folder / "lands.json").write_text(json.dumps(state))
        self.given = {}
        return SimpleNamespace(turn=state["turn"], ended="", gaps=[], battles=[])


@pytest.fixture
def made_up(monkeypatch):
    """Nation 5 grows only if `split` is `none`, nation 6 does the same either way."""
    games = {}

    class Mind:
        def __init__(self, temper, seed, memory):
            self.temper, self.seed, self.memory = temper, seed, memory

        def turn(self, view):
            grows = view.nation == 5 and self.temper.parts.get("split") == "none"
            games["playing"].given[view.nation] = ["grow"] if grows else []
            self.month = SimpleNamespace(given=games["playing"].given[view.nation], promised={"dealing": 7.0} if grows else {})

        def learn(self, n, battles):
            pass

    def look(line, usual=replay_decision.Line.orders, change=None):
        games["playing"] = line.match
        return usual(line, change)
    monkeypatch.setattr(replay_decision, "Bot", Mind)
    monkeypatch.setattr(replay_decision, "Match", Game)
    monkeypatch.setattr(replay_decision.Line, "orders", lambda line, change=None: look(line, change=change))
    monkeypatch.setattr(replay_decision, "owned", lambda view: {"lands": view.lands})
    monkeypatch.setattr(measured_game, "nations", lambda world, seed: [5, 6])
    monkeypatch.setattr(measured_game, "begin", lambda world, seed, folder: Game(folder))


def test_a_month_played_twice_shows_what_the_change_brought(made_up):
    rows = replay_decision.play(Path("some map"), 1, [2], 2, {"split": "none"})
    five, six = sorted(rows, key=lambda r: r["nation"])
    assert five["changed"] and five["promised"] == 7.0 and not six["changed"]
    assert [x["lands"] for x in five["with"]] == [2, 2] and [x["lands"] for x in five["without"]] == [1, 1]
    assert six["with"] == six["without"]


def test_a_month_in_which_nobody_would_do_otherwise_is_not_played_twice(made_up):
    assert replay_decision.play(Path("some map"), 1, [2], 2, {"split": "weighed"}) == []


def test_owned_counts_what_soldiers_and_leaders_cost(monkeypatch):
    monkeypatch.setattr(replay_decision.game_tables, "gold", lambda kind, commander=False: 30 if commander else 10)
    monkeypatch.setattr(replay_decision.game_tables, "kind", lambda k: SimpleNamespace(mage=k == 2))
    unit = lambda number, kind: SimpleNamespace(number=number, kind=kind, owner=5)                                   # noqa: E731
    heads, men = [SimpleNamespace(unit=unit(1, 2))], {1: unit(1, 2), 3: unit(3, 7), 4: unit(4, 7)}
    f = SimpleNamespace(commanders=heads, units=men, nation=5, gold=50, army=lambda c: [men[3]])
    assert replay_decision.owned(SimpleNamespace(orders=f, mine={1, 2})) == {"lands": 2, "gold": 50, "led": 1, "soldiers": 20, "heads": 30, "mages": 1}


def rows(changed, more, promised=0):
    return {"changed": changed, "promised": promised, "with": [{k: 1 + more for k in ("lands", "soldiers", "heads", "gold", "mages")}],
            "without": [{k: 1 for k in ("lands", "soldiers", "heads", "gold", "mages")}]}


def test_the_script_shows_the_change_beside_luck(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(script, "OUT", tmp_path)
    (tmp_path / "t.json").write_text(json.dumps({"rows": [rows(True, 2, 10), rows(True, 4, 20), rows(False, 0)]}))
    script.show(["t"])
    out = capsys.readouterr().out
    assert "other orders, 2: lands +3.00 ± 2.00" in out and "same orders, only luck, 1: lands too few" in out


def test_a_broken_game_does_not_take_the_others_down(monkeypatch):
    def fall(*a):
        raise RuntimeError("fell over")
    monkeypatch.setattr(script.replay_decision, "play", fall)
    assert script.one(("maps/x", 1, [2], 1, {}, {})) == {"rows": [], "failed": "x seed 1: RuntimeError: fell over"}


@pytest.mark.game
@pytest.mark.skipif(not WORLD.is_dir(), reason="no map")
def test_a_real_game_played_on_twice():
    got = replay_decision.play(WORLD, 1, [2], 1, {"plan": "together"})
    assert all(len(r["with"]) == len(r["without"]) == 1 for r in got)
