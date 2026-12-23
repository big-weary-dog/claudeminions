"""Games played a month at a time, the data and text formats, scripted rivals and the text adventure."""
import http.client
import json
import threading

import pytest

from pforge.adventure.server import AdventureServer
from pforge.adventure.tale import Tale, _clean
from pforge.arena.play import ready
from pforge.players import brief, codes
from pforge.players.bots import TEMPERS, Bot, cast
from pforge.players.match import Match, MatchError

hosted = pytest.mark.skipif(bool(ready()), reason="needs Dominions 6 and a saved pretender")


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    from pforge.core.config import MapConfig
    from pforge.dominions import export
    from pforge.pipeline import forge_one

    made = forge_one(MapConfig(seed=5, players=4, provinces_per_player=8, candidates=1, winter=False))
    return export(made, tmp_path_factory.mktemp("maps"), winter=False).folder


def test_every_action_is_described_once_and_completely():
    each = {a["properties"]["do"]["const"]: a for a in brief.schema()["items"]["anyOf"]}
    assert set(each) == set(brief.ACTIONS)
    for name, action in brief.ACTIONS.items():
        assert action.help and all(k in brief.FIELDS for k in action.needs + action.may), name
        assert f"**{name}**" in brief.handbook()
        assert action.code is None or action.code in vars(codes).values()
    json.dumps(brief.tool())


@pytest.mark.parametrize("field, value, fine", [
    ("level", 5, True), ("level", "5", False), ("level", True, False), ("who", "Götvid", True), ("squad", 5, False),
    ("schools", ["Blood"], True), ("schools", ["Cooking"], False), ("schools", [], False), ("yes", 1, False)])
def test_wrong_values_are_named(field, value, fine):
    assert (brief._wrong(brief.FIELDS[field], value) == "") is fine


def test_the_other_seats_are_always_mixed():
    for rivals in range(2, 9):
        for seed in range(12):
            seats = cast(rivals, seed)
            named = [s for s in seats if s]
            assert len(seats) == rivals and None in seats and named
            assert len(set(named)) == min(len(named), len(TEMPERS))


def test_two_bots_of_one_temper_differ_and_can_be_kept():
    one, other = Bot("raider", 1), Bot("raider", 2)
    assert (one.nerve, one.army) != (other.nerve, other.army)
    kept = json.loads(json.dumps(one.save()))
    again = Bot(kept["temper"], kept["seed"], kept["memory"])
    assert (again.nerve, again.army, again.elite) == (one.nerve, one.army, one.elite)


def test_messages_are_made_readable():
    assert _clean("A martyr has died.##EFFDominion +2") == "A martyr has died. (Dominion +2)"
    assert _clean("One. Two is long.", 9) == "One. ..."


@hosted
def test_orders_as_data_reach_the_game(world, tmp_path):
    match = Match.create(tmp_path / "game", world, seats=[73])
    view = match.view()
    state, can = json.loads(json.dumps(brief.state(view))), json.loads(json.dumps(brief.options(view)))
    home = state["you"]["capital"]
    assert home in view.mine and state["you"]["name"] == "Mictlan" and "Mictlan" in brief.text(view)
    chief = next(c for c in can["commanders"] if any(r["do"] == "move" for r in c["can"]))
    hire = next(p for p in can["provinces"] if p["at"] == home)["hire"]["troops"][0]
    gold = view.orders.gold
    results = brief.apply(view, [
        {"do": "hire", "at": home, "troops": {str(hire["id"]): 3}},
        {"do": "hire", "at": home, "troops": {str(hire["id"]): 400}},           # too dear: it must change nothing
        {"do": "hire", "at": home, "troops": {"845": 1}},                       # another nation's giant
        {"do": "move", "who": chief["who"], "to": 9999}, {"do": "dance"}, {"do": "patrol"}, {"do": "patrol", "who": chief["who"], "to": 1},
        {"do": "study", "schools": ["Evocation"]}])
    assert [r["ok"] for r in results] == [True, False, False, False, False, False, False, True]
    assert view.orders.gold == gold - 3 * hire["gold"]
    match.save(view)
    again = Match.open(tmp_path / "game")                                       # as another program would, later
    assert again.view().orders.gold == view.orders.gold and again.view().orders.studying == "Evocation"
    done = again.host()
    assert done.turn == 2 and not done.cheat and not done.refused[73]
    with pytest.raises(MatchError):
        Match.create(tmp_path / "game", world)                                  # never over an old one


@hosted
def test_two_players_make_peace(world, tmp_path):
    match = Match.create(tmp_path / "game", world, seats=[60, 61])
    ulm = match.view(60)
    assert brief.apply(ulm, [{"do": "offer peace", "nation": "Marignon"}, {"do": "letter", "nation": 61, "words": "Hello", "gold": 25}])[0]["ok"]
    match.save(ulm)
    match.host()
    other = match.view(61)
    assert brief.offers(other) == [60] and any("Hello" in n.text for n in other.news)
    assert brief.apply(other, [{"do": "answer peace", "nation": 60, "yes": True}])[0]["ok"]
    match.save(other)
    assert not match.host().cheat
    assert match.view(60).treaties[61] < 0 and match.view(61).treaties[60] < 0


@hosted
@pytest.mark.parametrize("tempers", [("raider", "turtle", "sage"), ("schemer", "zealot", "reveller")])
def test_scripted_rivals_play_by_the_rules(world, tmp_path, tempers):
    match = Match.create(tmp_path / "game", world, bots=list(tempers), seed=3)
    assert not match.about["rivals"] and len(set(match.view().gods.values())) == 4
    for _ in range(5):
        done = match.host()
        assert not done.ended and not done.cheat
        assert all(match.diary[int(n)] is not None for n in match.about["bots"])
    assert sum(len(match.view(int(n)).mine) for n in match.about["bots"]) > 3          # somebody got somewhere


@hosted
def test_a_tale_is_told_kept_and_taken_up_again(world, tmp_path):
    tale = Tale(tmp_path / "tales", world)
    tale.begin()
    tale.say("1")
    tale.say("Man")
    page = tale.say("1")
    assert page["status"]["nation"] == "Man" and page["choices"]
    assert "do not know" in tale.say("juggle")["lines"][0]["text"]
    before = page["status"]["gold"]
    tale.say("hire 3 spearmen" if "Spearmen" in str(page) else "hire 3 spearman")
    assert tale.view.orders.gold < before and tale.say("undo")["status"]["gold"] == before
    page = tale.say("end")
    assert page["status"]["month"] == 2
    other = Tale(tmp_path / "tales", world)
    assert "month 2" in other.begin()["choices"][0]
    assert other.say("1")["status"]["month"] == 2


def test_the_page_answers_only_its_own_address(tmp_path):
    server = AdventureServer(0, Tale(tmp_path / "none", tmp_path))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port = server.server_address[1]

    def ask(method, path, body=None, **headers):
        link = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        link.request(method, path, body, headers)
        answer = link.getresponse()
        return answer.status, answer.read().decode("utf-8")
    try:
        assert "Text Adventure" in ask("GET", "/")[1]
        status, page = ask("POST", "/api/begin", "{}", **{"Content-Type": "application/json"})
        assert status == 200 and json.loads(page)["choices"] == ["Begin a new tale"]
        assert ask("POST", "/api/say", '{"words": "1"}', **{"Content-Type": "application/json", "Origin": "http://evil.example"})[0] == 403
        assert ask("GET", "/", Host="evil.example")[0] == 403
        assert ask("GET", "/../tale.py")[0] == 404
    finally:
        server.shutdown()
        server.server_close()
