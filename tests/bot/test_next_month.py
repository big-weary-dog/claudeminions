"""Next month's recruits, as the war plan counts on them: what the bot really buys, wherever it buys it, and no trace of having tried."""
import json
import pickle
from collections import Counter
from pathlib import Path

import pytest

from claudeminions.bot.decisions import recruiting
from claudeminions.bot.decisions.month import Month
from claudeminions.bot.decisions.temperament import STEWARD
from claudeminions.bot.questions import land_production
from claudeminions.dominions import game_tables
from claudeminions.dominions.month_view import View

MONTHS = sorted((Path(__file__).parents[2] / "out" / "same_orders").glob("*.pickle"))


@pytest.fixture(scope="module")
def looks(tmp_path_factory):
    """Recorded turns: each a function that makes the bot's month anew."""
    if not MONTHS:
        pytest.skip("record months with scripts/check_same_orders.py first")
    file, game = tmp_path_factory.mktemp("next") / "turn.trn", pickle.loads(MONTHS[0].read_bytes())

    def look(turn):
        file.write_bytes(turn["file"])
        view = View(file, *game["ground"])
        view.home, view.silent = turn["home"], set(turn["silent"])
        return Month(view, STEWARD, json.loads(json.dumps(turn["memory"])), turn["seed"])
    return [lambda turn=turn: look(turn) for month in game["months"][1::3] for turn in list(month["turns"].values())[:3]]


def raised(m):
    """What stands ready next month if the bot buys now, with the real gold."""
    recruiting.RECRUIT(m)
    lots = {n: Counter(land_production.equipped(m.view, n, land_production.means(m.view, n))[0]) for n in m.view.mine}
    return {n: lot for n, lot in lots.items() if lot}


def trace(m):
    """Everything that orders could change."""
    return (pickle.dumps(m.f), json.dumps(m.memory, sort_keys=True), m.dice.getstate(), list(m.given), list(m.notes), m.f.gold, m.saving, m.built,
            sorted(m.moved), dict(m.coming), sorted(m.claimed), m.builder, m.local_scouts, dict(m.why), sorted(m.view.mine))


def test_trying_leaves_no_trace(looks):
    for look in looks:
        m = look()
        before = trace(m)
        assert m.view.orders is m.f
        recruiting.next_month(m)
        assert trace(m) == before and m.view.orders is m.f


def test_it_says_what_would_be_bought(looks):
    """The same gold and the same dice, so the same soldiers: nothing is spent twice, for the real buying has one purse for all lands."""
    said = [recruiting.next_month(m := look()) == raised(m) for look in looks]
    assert len(said) > 5 and all(said)


def test_recruits_come_from_more_lands_than_the_capital(looks):
    months = [look() for look in looks]
    assert any(set(recruiting.next_month(m)) - {m.view.home} for m in months)


def test_gold_kept_for_a_building_is_not_counted_as_soldiers(looks):
    """Somebody saving for a fort gets no more soldiers than his allowance pays for, and says so."""
    cost, less = lambda lots: sum(game_tables.gold(k) * n for lot in lots.values() for k, n in lot.items()), 0            # noqa: E731
    for look in looks:
        free, saving = look(), look()
        saving.saving = saving.due = saving.f.gold                    # for a date: in the first year one without gives way to soldiers
        lots = recruiting.next_month(saving)
        assert lots == raised(saving)
        less += cost(lots) < cost(recruiting.next_month(free))
    assert less
