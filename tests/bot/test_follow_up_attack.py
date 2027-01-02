"""Going after a garrison without leaders, on recorded months in which we say of a land that its leaders fell."""
import json
import pickle
from pathlib import Path
from types import SimpleNamespace

import pytest

from claudeminions.bot.bot_player import Bot
from claudeminions.bot.decisions import follow_up_attack
from claudeminions.bot.decisions.month import Month
from claudeminions.bot.decisions.temperament import STEWARD, tuned
from claudeminions.bot.questions import commander_skills
from claudeminions.dominions import game_tables
from claudeminions.dominions.month_view import View

MONTHS = sorted((Path(__file__).parents[2] / "out" / "same_orders").glob("*.pickle"))
OLD_PLAN = tuned(STEWARD, {"war": "plays"})                         # the only one that goes after them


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


def given(turn, *lands):
    """The bot's month if the leaders in these lands fell."""
    look, memory, seed = turn
    view, memory = look(), json.loads(json.dumps(memory))
    for n in lands:
        now = view.reports[n].scouted
        many = now.units if now else 60                                 # or the report would say that others stand there
        memory.setdefault("seen", {})[str(n)] = {"holder": view.holders[n], "low": many, "high": many, "looks": 1, "mean": many, "turn": 0,
                                                 "kinds": {"40": many}, "leaders": 0}
        memory.setdefault("guard", {})[str(n)] = 10_000                 # they beat us there
    bot = Bot(OLD_PLAN, seed, memory)
    bot.turn(view)
    return bot


def free(turn):
    """Lands of independents that somebody without soldiers could go to, and who that is: {land: numbers of commanders}."""
    look, memory, seed = turn
    m = Month(look(), OLD_PLAN, json.loads(json.dumps(memory)), seed)
    near = {n: {c.number for c in follow_up_attack.spare(m) if follow_up_attack.reaches(m, [c], n)} for n, holder in m.view.holders.items() if holder <= 4}
    return {n: who for n, who in near.items() if who}


def test_no_leader_fell_nobody_goes(turns):
    for turn in turns:
        assert not any(p.odds == follow_up_attack.ODDS and p.win == follow_up_attack.WIN for p in given(turn).month.tried)


def test_somebody_cheap_takes_it(turns):
    alone = 0
    for turn in turns:
        for land, who in list(free(turn).items())[:2]:
            m = given(turn, land).month
            building = {a["who"] for a in m.given if a["do"].startswith("build ")}
            elsewhere = {c.number for p in m.chosen if p.land != land for i in p.party for c in m.parties[i].team}
            if land not in m.claimed and who <= building | elsewhere:
                continue                                                # everybody who could go does something worth more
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
    """The plan weighs whoever hides in the land as well. If it picks them, they attack where they stand; if somebody else serves better, they do not."""
    went = 0
    for turn in turns:
        look, memory, seed = turn
        m = Month(look(), OLD_PLAN, json.loads(json.dumps(memory)), seed)
        for c in follow_up_attack.spare(m):
            land = c.unit.province
            if land not in m.view.holders or m.view.holders[land] > 4 or land in m.view.mine:
                continue
            m = given(turn, land).month
            alone = {q.team[0].number: p for p in m.tried if p.land == land and p.odds == follow_up_attack.ODDS
                     for i in p.party if len((q := m.parties[i]).team) == 1 and not m.f.army(q.team[0])}
            assert alone[c.number].worth > 0
            orders = [a for a in m.given if a.get("who") == c.number]
            if land in m.claimed and any(p.land == land and p.party == alone[c.number].party for p in m.chosen):
                went += 1
                assert any(a["do"] == "attack here" for a in orders) and not any(a["do"] == "move" for a in orders)
            else:
                assert not any(a["do"] == "attack here" for a in orders)
    if not went:
        pytest.skip("nobody who hides in a land of independents was picked in these months")


def test_its_dead_cost_as_much_as_those_of_every_other_attack_this_month(monkeypatch):
    dials = STEWARD.dials
    monkeypatch.setattr(follow_up_attack, "leaderless", lambda m: [2])
    monkeypatch.setattr(follow_up_attack, "spare", lambda m: [])
    monkeypatch.setattr(follow_up_attack, "reaches", lambda m, team, land: True)
    monkeypatch.setattr(follow_up_attack.choose_attacks, "price", lambda view, p: 1000)
    monkeypatch.setattr(follow_up_attack.fighting_god, "fights", lambda view, c: False)
    army = follow_up_attack.choose_attacks.Party((SimpleNamespace(number=1),), 1)
    m = SimpleNamespace(view=SimpleNamespace(reports={2: SimpleNamespace(throne=0)}, holders={2: 0}), dials=dials, tried=[])
    _, (play,) = follow_up_attack.added(m, [army], [], lambda t: 600)
    assert play.worth == pytest.approx(follow_up_attack.WIN * 600 - (1 - follow_up_attack.WIN) * 1000 * dials.mourned(dials.ahead - 1))
