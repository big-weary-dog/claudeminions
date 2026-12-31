"""Games played a month at a time, the data and text formats, scripted rivals and the text adventure."""
import http.client
import json
import shutil
import threading
from collections import Counter
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import pytest

from claudeminions.ai_wars.play import ready
from claudeminions.battles import battle_log
from claudeminions.battles.battle_log import Battle, Round
from claudeminions.bot.bot_player import Bot, cast
from claudeminions.bot.decisions import assign_leaders, building, raise_soldiers, remembered_garrisons, research, win_chances
from claudeminions.bot.decisions.month import Month
from claudeminions.bot.decisions.temperament import STEWARD, TEMPERS, tuned
from claudeminions.bot.questions import buildings, land_production, options, recruitable_units, report, situation, unit_strength
from claudeminions.bot.questions.fight_outcome import wanted
from claudeminions.dominions import fixed_dice, game_tables, hosted_game, order_codes, plain_orders
from claudeminions.dominions.hosted_game import Match, MatchError
from claudeminions.dominions.install import find_install
from claudeminions.dominions.monthly_news import News
from claudeminions.text_adventure import kept_battles, order_desk, painted_map, scenes
from claudeminions.text_adventure.server import AdventureServer
from claudeminions.text_adventure.storyteller import COURSES, Tale, _clean



def hosted(test):
    """It starts the installed game, so the fast tests leave it out."""
    return pytest.mark.game(pytest.mark.skipif(bool(ready()), reason="needs Dominions 6 and a saved pretender")(test))


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    from claudeminions.map_maker.world.config import MapConfig
    from claudeminions.dominions import export
    from claudeminions.map_maker.make_map import forge_one

    made = forge_one(MapConfig(seed=5, players=4, provinces_per_player=8, candidates=1, winter=False))
    return export(made, tmp_path_factory.mktemp("maps"), winter=False).folder


def test_every_action_is_described_once_and_completely():
    each = {a["properties"]["do"]["const"]: a for a in plain_orders.schema()["items"]["anyOf"]}
    assert set(each) == set(plain_orders.ACTIONS)
    for name, action in plain_orders.ACTIONS.items():
        assert action.help and all(k in plain_orders.FIELDS for k in action.needs + action.may), name
        assert f"**{name}**" in plain_orders.handbook()
        assert action.code is None or action.code in vars(order_codes).values()
    json.dumps(plain_orders.tool())


@pytest.mark.parametrize("field, value, fine", [
    ("level", 5, True), ("level", "5", False), ("level", True, False), ("who", "Götvid", True), ("squad", 5, False),
    ("schools", ["Blood"], True), ("schools", ["Cooking"], False), ("schools", [], False), ("yes", 1, False)])
def test_wrong_values_are_named(field, value, fine):
    assert (plain_orders._wrong(plain_orders.FIELDS[field], value) == "") is fine


def test_the_other_seats_are_always_mixed():
    for rivals in range(2, 9):
        for seed in range(12):
            seats = cast(rivals, seed)
            named = [s for s in seats if s]
            assert len(seats) == rivals and None in seats and named
            assert len(set(named)) == min(len(named), len(TEMPERS))


def test_two_bots_of_one_temper_differ_and_can_be_kept():
    one, other = Bot("raider", 1), Bot("raider", 2)
    assert one.nerve != other.nerve
    kept = json.loads(json.dumps(one.save()))
    again = Bot(kept["temper"], kept["seed"], kept["memory"])
    assert again.nerve == one.nerve


@pytest.mark.skipif(find_install() is None, reason="reads the installed game")
def test_equipment_costs_and_local_peoples_come_from_the_game():
    named = {k.number: k for k in game_tables.kinds()}
    assert {named[n].name: named[n].arms for n in (218, 221, 133)} == {"Crossbowman": 8, "Pikeneer": 20, "Man at Arms": 24}
    # what the game itself accepted in provinces with these peoples
    assert game_tables.locals_of(49)[0] == (18, 28, 39) and game_tables.locals_of(28)[0] == (18, 33, 39) and 240 in game_tables.locals_of(28)[1]
    assert game_tables.locals_of(0) == game_tables.locals_of(999) == ((), ())
    assert unit_strength.worth(135) > unit_strength.worth(133) > unit_strength.worth(18)          # knight, man at arms, militia


@pytest.mark.skipif(find_install() is None, reason="reads the installed game")
def test_size_and_kind_decide_what_a_soldier_costs():
    named = {k.number: k for k in game_tables.kinds()}
    assert (named[2153].arms, named[278].arms) == (9, 39)                       # a war dog and a giant with a spear, as hosted
    points = {n: named[n].points for n in (2004, 61, 133, 57)}                  # slave, spearman, man at arms, knight on a horse
    assert points[2004] == 3 and points[61] == 9 and 15 <= points[133] <= 21 and 38 <= points[57] <= 50


@hosted
def test_a_nation_gets_the_god_we_designed_or_hears_why_not(world, tmp_path, monkeypatch):
    from claudeminions.dominions.pretender import Build

    written, reseat = [], hosted_game.pretender.reseat
    monkeypatch.setattr(hosted_game.pretender, "reseat", lambda *a, **k: written.append(k.get("build") or a[4]) or reseat(*a, **k))
    build = Build(2, -2, -2, paths={"earth": 5, "nature": 4}, blessing=("Larger",))
    match = Match.create(tmp_path / "game", world, seats=[60, 57], seed=2, god="imprisoned", gods={60: (266, build)})
    assert any(c.unit.kind == 266 for c in match.view(60).orders.commanders)
    assert hosted_game.pretender.named(match.view(60).blessings) == ("Larger",) and match.view(57).blessings == ()
    assert {b.cold for b in written if b.paths} == {0}                                  # his nation's climate, not the saved god's
    with pytest.raises(MatchError, match="refused these gods: Ulm: Dragon"):            # one bless point short
        Match.create(tmp_path / "other", world, seats=[60], gods={60: (266, hosted_game.pretender.replace(build, paths={"earth": 4, "nature": 4}))})
    with pytest.raises(MatchError, match="order 3, may be .*no path is called erth"):       # the game itself would take these scales
        Match.create(tmp_path / "third", world, seats=[60], gods={60: (266, Build(2, 3, -2, cold=0, paths={"erth": 4}))})
    with pytest.raises(MatchError, match="do not play"):
        Match.create(tmp_path / "third", world, seats=[60], gods={57: (266, build)})


@hosted
def test_a_month_recruits_what_we_expect(world, tmp_path):
    match = Match.create(tmp_path / "game", world, seats=[61], seed=2)
    view = match.view()
    month, home = land_production.means(view, view.home), view.home
    raise_soldiers.soldiers(Month(view))
    lot = view.orders.provinces[home].troops
    spare = land_production.left(view, home, month)
    assert spare.arms >= 0 and spare.points >= 0 and spare.holy >= 0
    # The game rolls the land's resources anew each time: three knights and a crossbowman, or a dozen men, can both be right.
    can = [game_tables.kind(k) for k in raise_soldiers.useful(recruitable_units.hiring(view, home)["troops"])]
    assert lot and not [k.name for k in can if k.arms <= spare.arms and k.points <= spare.points and k.holy <= spare.holy]
    match.save(view)
    match.host()
    assert len(match.view().orders.provinces[home].troops) <= 1                 # they have come; with nothing to spare, the last can be a month late


@hosted
@pytest.mark.skipif(not fixed_dice.library(), reason="needs Linux and a C compiler")
def test_the_same_dice_make_the_same_months(world, tmp_path):
    def play(name, dice):
        """The whole game after two months without an order."""
        shutil.copytree(tmp_path / "start", tmp_path / name)
        match = Match(tmp_path / name, about)
        match.dice = dice
        for _ in range(2):
            match.host(replays=False)
        return (match.save_folder / "ftherlnd").read_bytes()

    about = Match.create(tmp_path / "start", world, seats=[60, 57], seed=2).about
    first = play("first", "a")
    assert play("again", "a") == first != play("other", "b")


@hosted
def test_the_long_view(world, tmp_path):
    match = Match.create(tmp_path / "game", world, seats=[57], seed=2)
    view = match.view()
    remembered_garrisons.GARRISONS(Month(view))
    best = research.rank(view)
    assert len({g.school for g in best}) >= 3 and all(g.level > view.orders.research[g.school] for g in best)
    assert set(research.queue(view, best[0].school, best[0].level)) == {best[0].school}
    near = view.near(view.home)
    assert view.home not in buildings.fort_sites(view) and not set(near) & set(buildings.fort_sites(view))     # one circle each
    assert building.forts_wanted(view, 2) == 1
    captain = next(c for c in view.orders.commanders if game_tables.kind(c.unit.kind).leads >= 40)
    asked = {a["who"] for a in assign_leaders.muster(view)}
    assert not any(game_tables.kind(c.unit.kind).mage for c in view.orders.commanders if c.number in asked)
    assert captain.number not in {a["who"] for a in assign_leaders.muster(view, spare=captain.number)}


def _realm(turn: int, gold: int, lands: int, income: int = 600):
    return SimpleNamespace(mine=set(range(lands)), scores={1: [SimpleNamespace(income=income)]},
                           orders=SimpleNamespace(turn=turn, gold=gold, nation=1))


def test_forts_follow_the_mages_we_want():
    assert building.forts_wanted(_realm(1, 500, 1), 1, 4) == 1
    assert building.forts_wanted(_realm(3, 500, 2), 1, 4) == 1                     # the first gold belongs to the armies
    assert building.forts_wanted(_realm(5, 500, 2), 1, 4) == building.forts_wanted(_realm(7, 500, 3), 1, 4) == 2                    # to be looked for
    assert building.forts_wanted(_realm(20, 500, 12), 0, 8) > building.forts_wanted(_realm(20, 500, 12), 0, 1)
    assert building.forts_wanted(_realm(8, 2000, 12), 1, 4) == building.forts_wanted(_realm(12, 2000, 12), 2, 8) == 2             # one new fort in the first year
    assert building.forts_wanted(_realm(13, 2000, 12), 1, 4) > building.forts_wanted(_realm(13, 200, 12), 1, 4)


@pytest.mark.skipif(find_install() is None, reason="reads the installed game")
def test_a_rider_counts_with_the_horse():
    rider = next(k for k in game_tables.kinds() if k.name == "Light Cavalry")
    foot = next(k for k in game_tables.kinds() if k.name == "Heavy Infantry")
    assert unit_strength.mounted(rider.number) == unit_strength.worth(rider.number) + unit_strength.worth(rider.value(game_tables.MOUNT))
    assert unit_strength.mounted(foot.number) == unit_strength.worth(foot.number)


@pytest.mark.skipif(find_install() is None, reason="reads the installed game")
def test_a_lost_attack_is_not_repeated_with_as_few():
    bot = Bot("raider", 1)
    bot.memory["sent"] = {"9": 3000}
    lost = SimpleNamespace(province=9, sides=(60, 0), attacker=60, defender=0, winner=0, rounds=[], certain=False)
    bot.learn(60, [lost])
    assert bot.memory["fields"] == [lost.province]          # nobody who marched there or from there stood still for no reason
    assert bot.memory["guard"]["9"] * unit_strength.PER_HEALTH >= 1.5 * 3000


def test_more_soldiers_make_better_odds_and_doubt_about_a_report_does_not_change_them(monkeypatch):
    from claudeminions.bot.decisions import march_range
    from claudeminions.bot.questions import travel
    monkeypatch.setattr(march_range.Range, "pace", lambda self, team, more=(): travel.Pace(0, frozenset(), False))
    monkeypatch.setattr(march_range.Range, "ways", lambda self, start, who, won: self.view.near(start))
    seen = SimpleNamespace(units=40, kinds=(28,), powerful=False)
    army = lambda n: [SimpleNamespace(kind=28)] * n                                                 # noqa: E731
    who = SimpleNamespace(name="Tom", unit=SimpleNamespace(kind=34, province=1), men=60)
    view = SimpleNamespace(gods={}, near=lambda n: [2], borders={}, holders={2: 0}, mine={1}, treaties={}, averages={2: 40}, unsure={2: 0.3}, counted={}, leaders={},
                           reports={2: SimpleNamespace(scouted=seen, throne=0, strength=None, seen=("border",))}, orders=SimpleNamespace(nation=5, turn=1, commanders=[], army=lambda c: army(c.men)))
    once = win_chances.targets(Month(view, STEWARD), [who])[0]
    more = wanted(view, [who], once, 2 * once.odds)
    assert 55 <= more <= 65                                                     # twice the odds takes about twice the men
    view.unsure[2] = 0.1
    often = win_chances.targets(Month(view, STEWARD), [who])[0]
    assert often.odds == once.odds                                              # the forecast learned from what scouts said, doubt and all


def _told(*news):
    tale = Tale(Path("none"), Path("none"))
    tale.view = SimpleNamespace(news=[News(sort, text, sender, (0,)) for sort, sender, text in news])
    tale._news()
    return [line["text"] for line in tale.out]


def test_only_news_that_matters_is_told():
    odd = "An unexpected event has occured in "
    assert _told((5, -1, "The province contains about 30 enemy units."), (2, -1, "Mari has cast Summon Sea Dogs.")) == []
    assert _told((1, -1, odd + "Ulm. A festival was held.")) == []
    assert _told(*[(1, -1, odd + "Ulm. Gems were found.##EFFEarth Gems +3")] * 3) == []
    flood = (1, -1, odd + "Ulm. A flood has hit the land. Woe.##EFFPopulation -900")
    assert len(_told(flood, (1, -1, flood[2].replace("Ulm", "Bern")))) == 1                 # one flood is a story, two are weather
    assert len(_told((0, 61, "Hello."), (0, 61, "Hello."))) == 1
    assert "Famine has struck the land" in _told((1, -1, odd + "Ulm. Famine has struck the land. Woe.##EFFPopulation -400"))[0]
    assert "Hello" in _told((0, 61, "Hello there."))[0]
    assert "do not want peace" in _told((0, 61, "Now the head of our herald has been returned to us."))[0]


def test_messages_are_made_readable():
    assert _clean("A martyr has died.##EFFDominion +2") == "A martyr has died. (Dominion +2)"
    assert _clean("One. Two is long.", 9) == "One. ..."


@hosted
def test_orders_as_data_reach_the_game(world, tmp_path):
    match = Match.create(tmp_path / "game", world, seats=[73])
    view = match.view()
    state, can = json.loads(json.dumps(situation.state(view))), json.loads(json.dumps(options.options(view)))
    home = state["you"]["capital"]
    assert home in view.mine and state["you"]["name"] == "Mictlan" and "Mictlan" in report.text(view)
    chief = next(c for c in can["commanders"] if any(r["do"] == "move" for r in c["can"]))
    hire = next(p for p in can["provinces"] if p["at"] == home)["hire"]["troops"][0]
    gold = view.orders.gold
    results = plain_orders.apply(view, [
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
    assert plain_orders.apply(ulm, [{"do": "offer peace", "nation": "Marignon"}, {"do": "letter", "nation": 61, "words": "Hello", "gold": 25}])[0]["ok"]
    match.save(ulm)
    match.host()
    other = match.view(61)
    assert situation.offers(other) == [60] and any("Hello" in n.text for n in other.news)
    assert plain_orders.apply(other, [{"do": "answer peace", "nation": 60, "yes": True}])[0]["ok"]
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
    known = page["map"]["lands"]
    assert known[tale.view.home]["home"] and known[tale.view.home]["who"] == 57
    assert all("who" not in row or row["who"] in (0, 57) for row in known.values())         # no rival is given away
    goal = next(n for n, row in known.items() if row["near"] and row.get("who") == 0)
    tale.say(f"take {known[goal]['name']}")
    assert tale.mind["aim"] == goal
    dream = next(g for g in research.rank(tale.view) if g.school != tale.view.orders.studying)
    tale.say(f"study {dream.name}")
    assert tale.mind["goal"] == [dream.name, dream.school, dream.level] and tale.view.orders.studying == dream.school
    asked = []
    for _ in range(6):
        asked.append(tuple(page["choices"]))
        for key, scene in scenes.find(tale).items():                                        # the game takes whatever could be answered
            assert scene.lines and 2 <= len(scene.choices) <= 4, key
            for choice in scene.choices:
                assert all(r["ok"] for r in plain_orders.apply(tale.match.view(), choice.orders)), (key, choice)
        page = tale.say("1")
        assert not [line for line in page["lines"] if "objects" in line["text"]]
    month = page["status"]["month"]
    while page["status"]["month"] == month:                                                 # a tale is taken up at the first question of its month
        page = tale.say("1")
    month = page["status"]["month"]
    assert month > 2 and len(set(asked)) >= 5 and page["choices"]                           # not the same question again and again
    plane = painted_map.planes(str(world))[0]
    assert plane.land[:2] == b"\xff\xd8" and set(known) & set(plane.middles)
    other = Tale(tmp_path / "tales", world)
    assert f"month {month}" in other.begin()["choices"][0]
    assert other.say("1")["choices"] == page["choices"] or tale.memory["quiet"]


@hosted
def test_the_month_is_sent_as_the_desk_shows_it(world, tmp_path, monkeypatch):
    tale = Tale(tmp_path / "tales", world)
    for words in ("", "1", "Man", "1"):
        tale.say(words) if words else tale.begin()
    alone = Bot(COURSES[tale.course()].temper, tale.match.about["tale"], deepcopy(tale.mind))
    view = tale.match.view()
    alone.turn(view, asks=True)
    assert bytes(view.orders.body) == bytes(order_desk.draft(tale).view.orders.body)              # untouched, it is the steward's own month
    assert not any(o["do"]["do"] == "become prophet" for o in tale.desk()["desk"]["orders"])           # the player is asked who it shall be
    page = tale.desk()["desk"]
    hires = [o for o in page["orders"] if o["key"].startswith(f"hire {tale.view.home} troops")]
    assert hires and page["left"] < page["gold"] and all(o["ok"] and o["text"] for o in page["orders"])
    without = tale.desk("cancel", {"key": hires[0]["key"]})["desk"]
    assert without["left"] > page["left"] and next(o for o in without["orders"] if o["key"] == hires[0]["key"])["off"]
    kind = int(hires[0]["key"].split()[-1])
    mine = tale.desk("order", {"do": {"do": "hire", "at": tale.view.home, "troops": {str(kind): 2}}})["desk"]
    assert [o["do"]["troops"] for o in mine["orders"] if o["key"] == hires[0]["key"] and not o["off"]] == [{str(kind): 2}]
    captain = next(c for c in mine["commanders"] if c["men"])
    squad = captain["squads"][0]
    plan = {"do": "battle plan", "who": captain["id"], "squad": squad["squad"], "order": "hold and attack", "target": "archers",
            "formation": "box", "x": -7, "y": 4}
    after = next(c for c in tale.desk("fight", {"do": plan})["desk"]["commanders"] if c["id"] == captain["id"])
    assert after["yours"] and (after["squads"][0]["x"], after["squads"][0]["y"], after["squads"][0]["target"]) == (-7, 4, "archers")
    with pytest.raises(plain_orders.BadAction):
        tale.desk("order", {"do": {"do": "move", "who": captain["id"], "to": 999}})
    assert tale.options(captain["id"])["can"]
    other = next(c for c in mine["commanders"] if c["id"] != captain["id"] and c["at"] == captain["at"])
    joined = tale.desk("join", {"who": other["id"], "lead": captain["id"]})["desk"]
    assert next(c for c in joined["commanders"] if c["id"] == other["id"])["with"] == captain["id"]
    does = {o["who"]: o["do"] for o in joined["orders"] if "who" in o and not o["off"] and o["sort"] == "march"}
    if does.get(captain["id"], {}).get("do") == "move":
        assert does[other["id"]]["to"] == does[captain["id"]]["to"]
    assert next(c for c in tale.desk("leave", {"who": other["id"]})["desk"]["commanders"] if c["id"] == other["id"])["with"] is None
    ready_to_go, sent, host = bytes(order_desk.draft(tale).view.orders.body), [], tale.match.host
    monkeypatch.setattr(tale.match, "host", lambda: (sent.append((bytes(tale.view.orders.body), list(tale.written))), host())[1])
    tale.say("end")
    assert sent[0][0] == ready_to_go and {"do": "hire", "at": page["lands"][0]["id"], "troops": {str(kind): 2}} in sent[0][1]
    assert not tale.vetoed and not [line for line in tale.out if "objects" in line["text"]]


def test_a_battle_as_data_adds_up_and_is_kept(tmp_path):
    rounds = [Round(0, {"attacker": 100, "defender": 50}), Round(1, {"attacker": 90, "defender": 0})]
    rounds[1].deaths = [("Militia", 7, "Knight", "Lance"), ("Militia", 8, "Knight", "Lance"), ("Shrub", 9, "Knight", "Lance")]
    rounds[1].strikes["Knight", "Militia", "Lance"] = 5
    b = Battle(3, "Ulm", 60, 0, 60, {"attacker": 100, "defender": 50}, rounds, side={"Knight": "attacker", "Militia": "defender"},
               start={"attacker": Counter(Knight=4), "defender": Counter(Militia=2)}, certain=True)
    told = kept_battles.data(b, 60, {60: "Ulm"})
    assert told["won"] and told["mine"] == "attacker" and told["lost"] == [0, 2] and told["start"] == [4, 2]
    assert {u["name"]: (u["start"], u["died"], u["kills"]) for u in told["units"]} == {"Knight": (4, 0, 2), "Militia": (2, 2, 0)}
    kept_battles.keep(tmp_path, 9, [told])
    kept_battles.keep(tmp_path, 12, [told, told])
    assert kept_battles.read(tmp_path)["month"] == 12 and len(kept_battles.read(tmp_path, 9)["battles"]) == 1 and kept_battles.months(tmp_path) == [12, 9]
    assert kept_battles.read(tmp_path / "nowhere")["battles"] == []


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
        assert ask("GET", "/../tale.py")[0] == 404 and ask("GET", "/map/anything/0/land")[0] == 404
    finally:
        server.shutdown()
        server.server_close()


@pytest.mark.parametrize("seats", [[60, 52], [52, 60]])
def test_every_battle_of_a_land_reaches_all_who_fought_there(tmp_path, monkeypatch, seats):
    """52 beats the tribe in land 7, then 60 falls on 52 there. It does not matter whose turn is read first."""
    log = "\n".join(line for one, other in ((52, 0), (60, 52)) for line in (
        f"{one} vs {other} in lnr 7 (castlemode 2)", "initbattle lnr7 ", "leftplayer teamhp 9 max 9 (batround 0)", f"___ the winner is {one}"))
    units = lambda *owners: [SimpleNamespace(owner=n, number=10 * i + n, province=7, kind=n) for i, n in enumerate(owners)]          # noqa: E731
    lists = {60: [(7, units(60, 52), [])], 52: [(7, units(52, 0), []), (7, units(60, 52), [])]}
    monkeypatch.setattr(battle_log, "_muster", lambda turn: lists[int(turn)])
    monkeypatch.setattr(battle_log, "_deployed", lambda turn, leaders: ({}, {}))
    monkeypatch.setattr(battle_log, "_from_turn", lambda b, ids, muster, kinds: setattr(b, "units", muster[1]))
    monkeypatch.setattr(battle_log, "_guards", lambda b, muster: Counter())
    match = Match.__new__(Match)
    match.folder = match.save_folder = tmp_path
    match.seats, match.about, match.kinds, match.ground = seats, {}, {}, SimpleNamespace(names={7: "Hill"})
    orders = lambda n: SimpleNamespace(nation=n, turn=3, commanders=[], write=lambda file: None)          # noqa: E731
    match._saved = lambda blank: blank
    monkeypatch.setattr(hosted_game.OrderFile, "from_turn", lambda file: orders(int(file.read_bytes())))
    for n in match.seats:
        match.turn_file(n).write_bytes(str(n).encode())
    state = tmp_path / "ftherlnd"
    state.write_bytes(b"before")
    monkeypatch.setattr(hosted_game.run_game, "run_game", lambda *a, **k: (state.write_bytes(b"after"), SimpleNamespace(log=log, code=0, seconds=1.0))[1])
    done = match.host(replays=False)
    assert [b.sides for b in done.battles] == [(52, 0), (60, 52)]                       # in the order they were fought
    assert [{u.owner for u in b.units} for b in done.battles] == [{52, 0}, {60, 52}]    # and each knows who was in it
