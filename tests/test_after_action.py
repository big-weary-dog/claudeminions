"""The pages of a recorded game: claudeminions/after_action. What they show must be what the turn file says."""
import json
from collections import Counter
from pathlib import Path
from types import SimpleNamespace as Some

import pytest

from claudeminions.after_action import battle_data, month_data, pages, recruits
from claudeminions.after_action.recording import Recording
from claudeminions.battles.battle_log import Battle, Round
from claudeminions.bot.questions import land_production
from claudeminions.dominions import game_tables

OUT = Path(__file__).resolve().parent.parent / "out"
RECORDINGS = sorted((OUT / "recordings").glob("*.z"))


# without the game

def news(text, land=3, sort=5):
    return Some(text=text, sort=sort, values=[land, 0, 0], sender=0)


def month_of_gold(start, left_before, income, *told):
    begins = Some(orders=Some(nation=60, gold=start, commanders=[]), scores={60: [Some(income=income)]}, news=list(told))
    done = [{"do": {"do": "raise defence", "at": 3}, "ok": True, "paid": 12, "said": "Defence raised, 12 gold."}, {"do": {"do": "build fort", "at": 3}, "ok": False, "paid": 0, "said": "No."}]
    game = Some(seen=lambda i: begins, ordered=lambda i: (begins, done), months=[{"left": left_before}, {}])
    return month_data.gold(game, 1)


def test_the_upkeep_is_what_income_and_events_do_not_explain():
    g = month_of_gold(1000, 50, 1200, news("Pirates!\nTheir cargo is ours.##EFFGold +648"), news("Thieves.##EFFGold +-63"), news("Bad harvest.##EFFTax +-100%"), news("A letter.\nGold 500 or war!"))
    assert [e["gold"] for e in g["events"]] == [648, -63]
    assert g["before"] + g["income"] + sum(e["gold"] for e in g["events"]) - g["upkeep"] == g["start"] == 1000
    assert [t["text"] for t in g["taxes"]] == ["Bad harvest."]


def test_only_what_was_really_done_costs_gold():
    g = month_of_gold(1000, 50, 1200)
    assert [(s["what"], s["gold"]) for s in g["spent"]] == [("defence", 12)] and g["left"] == 988


def test_a_folder_of_somebody_else_is_left_alone(tmp_path):
    (tmp_path / "letters").mkdir()
    with pytest.raises(FileExistsError):
        pages.write(None, tmp_path / "letters")


def test_a_run_that_breaks_off_leaves_the_old_pages(tmp_path):
    (tmp_path / "report" / "data").mkdir(parents=True)
    (tmp_path / "report" / "data" / "game.js").write_text("old")
    with pytest.raises(AttributeError):
        pages.write(None, tmp_path / "report")
    assert [f.name for f in tmp_path.iterdir()] == ["report"] and (tmp_path / "report" / "data" / "game.js").read_text() == "old"


def fight(lines, strikes=(), shots=(), deaths=()):
    """A battle of two Peltasts and a Charioteer against two Militia, of one round."""
    units = [Some(number=n, kind=kind, owner=owner, squad=1, rider=0, health=10) for n, kind, owner in ((1, 201, 50), (2, 201, 50), (3, 200, 50), (4, 31, 0), (5, 31, 0))]
    return Battle(9, "", 50, 0, winner=50, units=units, lines=list(lines), rounds=[Round(1, strikes=Counter(strikes), shots=Counter(shots), deaths=list(deaths))])


@pytest.fixture
def names(monkeypatch):
    monkeypatch.setattr(battle_data, "called", {201: "Peltast", 200: "Charioteer", 31: "Militia"}.get)
    monkeypatch.setattr(battle_data, "_arms", lambda kind: frozenset())


def killers(b):
    told = battle_data.battle(b"", b)
    name = lambda i: None if i is None else told["types"][i]["name"]                                 # noqa: E731
    return {(name(d["by"]), name(d["to"]), d["how"]): d["kills"] for d in told["deeds"] if d["kills"]}


def test_whoever_is_trampled_was_killed_by_the_trampler(names):
    lines = ["realbatmelee Militia strikes Charioteer with Spear (reach 1)", "Charioteer trampling square with Militia (60,25)", "trampunit 0: Militia",
             "expirebattleenches Militia (unr 4, hp -4, lnr 33 [-1,-1])", "trampleonestep: Charioteer got delay 2375"]
    assert killers(fight(lines, {("Militia", "Charioteer", "Spear"): 1}, deaths=[("Militia", 4, "Militia", "Spear")])) == {("Charioteer", "Militia", "Trampling"): 1}


def test_a_blow_at_the_enemy_kills_nobody_of_the_own_side(names):
    assert killers(fight([], {("Militia", "Peltast", "Spear"): 1}, deaths=[("Militia", 4, "Militia", "Spear")])) == {(None, "Militia", ""): 1}


def test_arrows_can_kill_the_own_side(names):
    assert killers(fight([], shots={("Peltast", "Militia"): 3}, deaths=[("Peltast", 1, "Peltast", "missiles")])) == {("Peltast", "Peltast", "missiles"): 1}


def followed(monkeypatch, months, dead=(), due=()):
    """*months*: unit number -> (type, experience) for each month; *dead* die in battle before the last month, *due* are the types its queue promised."""
    seen = [Some(orders=Some(nation=50, commanders=[], experience=lambda u: u.learnt, units={n: Some(number=n, kind=k, learnt=x, owner=50, province=1, rider=0) for n, (k, x) in m.items()})) for m in months]
    battles = [Some(rounds=[Some(deaths=[("", n, "", "") for n in dead])])]
    game = Some(seen=lambda i: seen[i], months=[{"month": i + 1, "battles": battles if i == len(months) - 2 else []} for i in range(len(months))])
    monkeypatch.setattr(recruits, "_due", lambda g, i: Counter({(1, k, False): 1 for k in due}) if i == len(months) - 1 else Counter())
    monkeypatch.setattr(recruits.game_tables, "gold", lambda kind, chief: 10)
    return [(r["from"], r["kind"], r["alive"], r["fallen"]) for r in recruits.follow(game)]


def test_a_recruit_with_the_number_of_a_dead_soldier_is_new(monkeypatch):
    assert followed(monkeypatch, [{7: (201, 0)}, {7: (201, 0)}], dead=[7], due=[201]) == [("start", 201, [1, 0], [0, 1]), ("bought", 201, [1], [0])]


def test_whoever_comes_back_from_death_is_no_recruit(monkeypatch):
    assert followed(monkeypatch, [{7: (201, 5)}, {7: (201, 9)}], dead=[7]) == [("start", 201, [1, 1], [0, 0])]


def test_a_summoned_one_with_the_number_of_a_dead_soldier_has_joined(monkeypatch):
    assert followed(monkeypatch, [{7: (201, 0)}, {7: (202, 0)}], dead=[7]) == [("start", 201, [1, 0], [0, 1]), ("joined", 202, [1], [0])]


def test_whoever_changes_shape_stays_the_same(monkeypatch):
    assert followed(monkeypatch, [{7: (201, 5)}, {7: (202, 6)}]) == [("start", 201, [1, 1], [0, 0])]


# with a recording

@pytest.fixture(scope="module")
def game():
    if not RECORDINGS:
        pytest.skip("put a recorded game into out/recordings first")
    return Recording.open(RECORDINGS[0], OUT / "mapnuke")


@pytest.fixture(scope="module")
def months(game):
    return [json.loads(json.dumps(month_data.month(game, i))) for i in range(len(game.months))]


def test_every_soldier_of_the_turn_file_is_shown_once(game, months):
    for i, shown in enumerate(months):
        f = game.seen(i).orders
        leaders = {c.unit.number for c in f.commanders}
        there = Counter(u.kind for u in f.units.values() if u.number not in leaders and not u.rider and u.province > 0)
        led = Counter(m[0] for c in shown["commanders"] if c["at"] for s in c["squads"] for m in s["men"])
        assert led + Counter(m[0] for men in shown["loose"].values() for m in men) == there, shown["month"]
        assert len(shown["commanders"]) == len(f.commanders)


def test_the_gold_is_that_of_the_turn_file_and_adds_up(game, months):
    for i, shown in enumerate(months):
        g, view = shown["gold"], game.seen(i)
        assert g["start"] == view.orders.gold
        assert g["start"] - sum(s["gold"] for s in g["spent"]) == g["left"]
        if not shown["over"]:
            assert g["left"] == game.months[i]["left"]
        if i:
            assert g["income"] == view.scores[game.nation][-1].income
            assert g["before"] + g["income"] + sum(e["gold"] for e in g["events"]) - g["upkeep"] == g["start"]
            assert g["upkeep"] >= 0


def test_each_land_has_the_points_and_the_queue_of_the_turn_file(game, months):
    for i, shown in enumerate(months):
        view, _ = game.ordered(i)
        assert {int(n) for n, now in shown["lands"].items() if "raise" in now} == set(view.mine)
        for n in view.mine:
            r, have, queue = shown["lands"][str(n)]["raise"], land_production.means(view, n), view.orders.provinces[n]
            assert (r["arms"][1], r["points"][1], r["holy"][1], r["places"][1]) == (round(have.arms), round(have.points), have.holy, land_production.places(view, n))
            for part, waiting in (("commanders", queue.commanders), ("troops", queue.troops)):
                assert {k: soon + later for k, soon, later in r[part]} == Counter(k for k, _ in waiting)
                assert all(soon >= 0 and later >= 0 for _, soon, later in r[part])


def test_the_dead_of_a_battle_add_up(game, months):
    pairs = [(b, told) for i, shown in enumerate(months) if i for b, told in zip(game.months[i - 1]["battles"], shown["battles"], strict=True)]
    assert pairs
    for b, told in pairs:
        types = told["types"]
        assert [t["id"] for t in types] == list(range(len(types)))
        for side in told["sides"]:
            assert sum(t["died"] for t in types if t["side"] == side) == b.lost(side)
        for t in types:
            assert t["died"] == sum(d["kills"] for d in told["deeds"] if d["to"] == t["id"]) == sum(n for r in told["by_round"] for who, n in r["died"] if who == t["id"])
            assert not t["start"] or t["died"] + t["fled"] <= t["start"]
            assert sum(n for s in told["squads"] for who, n in s["men"] if who == t["id"]) == (0 if t["commander"] or t["beside"] else t["start"])
        assert all(d["damage"] is None and d["hits"] is None for d in told["deeds"])            # not known is not none


def test_everybody_who_was_bought_is_followed(game):
    rows = recruits.follow(game)
    for i in range(len(game.months)):
        f = game.seen(i).orders
        there = Counter(u.kind for u in f.units.values() if u.owner == f.nation and not u.rider)
        alive, bought = Counter(), Counter()
        for r in rows:
            if r["since"] <= i:
                alive[r["kind"]] += r["alive"][i - r["since"]]
                assert r["alive"][i - r["since"]] + r["fallen"][i - r["since"]] <= r["count"]
            if r["since"] == i and r["from"] == "bought":
                bought[r["kind"], r["chief"]] += r["count"]
        assert +alive == there
        if i:
            due = Counter()
            for (_, kind, chief), n in recruits._due(game, i).items():
                due[kind, chief] += n
            assert bought == +due


def test_the_pages_have_a_picture_and_a_card_for_everybody(game, tmp_path):
    page = pages.write(game, tmp_path / "report")
    assert page.exists() and not list(page.parent.glob("*unfinished*"))
    text = (page.parent / "data" / "game.js").read_text()
    told = json.loads(text[text.index(",") + 1:text.rindex(")")])
    assert told["months"] == [m["month"] for m in game.months]
    assert all((page.parent / "units" / f"{name.rstrip('c')}.png").exists() for name in told["cards"])
    assert all(card["name"] == game_tables.kind(int(name.rstrip("c"))).name for name, card in told["cards"].items())
