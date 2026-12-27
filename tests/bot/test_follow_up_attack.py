"""Going after a garrison without leaders, on recorded months in which we say of a land that its leaders fell."""
import json
import pickle
from pathlib import Path

import pytest

from claudeminions.bot.bot_player import Bot
from claudeminions.bot.decisions import follow_up_attack
from claudeminions.bot.decisions.month import Month
from claudeminions.bot.decisions.temperament import STEWARD, tuned
from claudeminions.bot.questions import commander_skills
from claudeminions.dominions import game_tables
from claudeminions.dominions.month_view import View

MONTHS = sorted((Path(__file__).parents[2] / "out" / "same_orders").glob("*.pickle"))
USUAL, SCOUT = STEWARD, tuned(STEWARD, {"follow": "scout"})


@pytest.fixture(scope="module")
def turns(tmp_path_factory):
    """Recorded months: (a new view of it, what the bot remembered, its seed)."""
    if not MONTHS:
        pytest.skip("record months with scripts/check_same_orders.py first")
    file, game = tmp_path_factory.mktemp("follow") / "turn.trn", pickle.loads(MONTHS[0].read_bytes())

    def look(turn):
        file.write_bytes(turn["file"])
        view = View(file, *game["ground"])
        view.home, view.silent = turn["home"], set(turn["silent"])
        return view
    return [(lambda turn=turn: look(turn), turn["memory"], turn["seed"]) for month in game["months"][2:9:2] for turn in list(month["turns"].values())[:3]]


def given(turn, temper, *lands):
    """The bot's month if the leaders in these lands fell."""
    look, memory, seed = turn
    view, memory = look(), json.loads(json.dumps(memory))
    for n in lands:
        now = view.reports[n].scouted
        many = now.units if now else 60                                 # or the report would say that others stand there
        memory.setdefault("seen", {})[str(n)] = {"holder": view.holders[n], "low": many, "high": many, "looks": 1, "mean": many, "turn": 0,
                                                 "kinds": {"40": many}, "leaders": 0}
        memory.setdefault("guard", {})[str(n)] = 10_000                 # they beat us there
    bot = Bot(temper, seed, memory)
    bot.turn(view)
    return bot


def free(turn):
    """Lands of independents that somebody without soldiers could go to, and who that is: {land: numbers of commanders}."""
    look, memory, seed = turn
    m = Month(look(), SCOUT, json.loads(json.dumps(memory)), seed)
    near = {n: {c.number for c in follow_up_attack.spare(m) if follow_up_attack.reaches(m, [c], n)} for n, holder in m.view.holders.items() if holder <= 4}
    return {n: who for n, who in near.items() if who}


def reachable(turn):
    return list(free(turn))


def test_nothing_changes_where_no_leader_fell(turns):
    for turn in turns:
        assert given(turn, USUAL).month.given == given(turn, SCOUT).month.given


def test_the_usual_bot_does_not_heed_it(turns):
    for turn in turns:
        lands = reachable(turn)[:1]
        assert all(p.win < follow_up_attack.WIN or p.odds != follow_up_attack.ODDS for p in given(turn, USUAL, *lands).month.chosen)


def test_somebody_cheap_takes_it(turns):
    alone = 0
    for turn in turns:
        for land, who in list(free(turn).items())[:2]:
            m = given(turn, SCOUT, land).month
            if land not in m.claimed and who <= {a["who"] for a in m.given if a["do"].startswith("build ")}:
                continue                                                # everybody who could go is building something
            to_it = [a for a in m.given if a["do"] in ("move", "attack here") and a.get("to", land) == land]
            assert land in m.claimed and to_it
            goers = [c for c in m.f.commanders if c.number in {a["who"] for a in to_it}]
            if any(m.f.army(c) for c in goers):
                continue
            alone += 1
            assert len(goers) == 1 and not game_tables.kind(goers[0].unit.kind).mage
            back = next(a for a in m.given if a["do"] == "battle place" and a["who"] == goers[0].number)
            assert back["order"] == "stay behind troops"
            assert commander_skills.scouting(game_tables.kind(goers[0].unit.kind)) or game_tables.kind(goers[0].unit.kind).leads
    assert alone


def test_who_hides_there_attacks_where_they_stand(turns):
    found = 0
    for turn in turns:
        look, memory, seed = turn
        m = Month(look(), SCOUT, json.loads(json.dumps(memory)), seed)
        for c in follow_up_attack.spare(m):
            if (land := c.unit.province) in m.view.holders and m.view.holders[land] <= 4 and land not in m.view.mine:
                orders = given(turn, SCOUT, land).month.given
                assert any(a["do"] == "attack here" and a["who"] == c.number for a in orders)
                found += 1
    if not found:
        pytest.skip("nobody hides in a land of independents in these months")
