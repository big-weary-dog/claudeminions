"""The pages of a recorded game: claudeminions/after_action. What they show must be what the turn file says."""
import json
from collections import Counter
from pathlib import Path
from types import SimpleNamespace as Some

import pytest

from claudeminions.after_action import month_data, pages
from claudeminions.after_action.recording import Recording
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


def test_the_dead_of_a_battle_add_up(months):
    sides = [side for shown in months for b in shown["battles"] for side in b["sides"].values()]
    assert sides
    for side in sides:
        assert sum(n for _, n, _ in side["types"] + side["guards"]) + len(side["leaders"]) == side["men"]
        assert sum(row[-1] for part in ("types", "beside", "guards", "leaders", "others") for row in side[part]) == side["died"]


def test_the_pages_have_a_picture_and_a_card_for_everybody(game, tmp_path):
    page = pages.write(game, tmp_path / "report")
    assert page.exists() and not list(page.parent.glob("*unfinished*"))
    text = (page.parent / "data" / "game.js").read_text()
    told = json.loads(text[text.index(",") + 1:text.rindex(")")])
    assert told["months"] == [m["month"] for m in game.months]
    assert all((page.parent / "units" / f"{name.rstrip('c')}.png").exists() for name in told["cards"])
    assert all(card["name"] == game_tables.kind(int(name.rstrip("c"))).name for name, card in told["cards"].items())
