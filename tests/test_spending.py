"""Which lot of soldiers is worth most when the dead have to be bought again."""
import pytest

from pforge.dominions.install import find_install
from pforge.players import forecast, fray
from pforge.players.ask import parties, spending

pytestmark = pytest.mark.skipif(find_install() is None, reason="reads the installed game")

CHEAP, GOOD, PRICES = {28: 40}, {38: 20}, {28: 7, 38: 11}


def foretold(monkeypatch, says):
    """*says* gives the chance to win and the share lost for each army."""
    spending._judged.cache_clear()
    monkeypatch.setattr(forecast, "KNOWN", lambda ours, theirs: forecast.Outcome(*says({g.kind: g.count for g in ours if not g.chief}), 1.0))
    monkeypatch.setattr(fray, "judge", lambda squads, *_, **__: fray.Outcome(*says({s.kind: s.count for s in squads}), 1.0, 0.0))


def test_who_loses_fewer_is_taken_if_both_win(monkeypatch):
    foretold(monkeypatch, lambda men: (0.9, 0.4 if 28 in men else 0.05))
    assert spending.wisest([CHEAP, GOOD], {}, PRICES) == GOOD
    assert spending.wisest([GOOD, CHEAP], {}, PRICES) == GOOD


def test_land_counts_for_more_than_a_few_dead(monkeypatch):
    foretold(monkeypatch, lambda men: (0.9, 0.2) if 28 in men else (0.5, 0.05))
    assert spending.wisest([GOOD, CHEAP], {}, PRICES) == CHEAP


def test_the_first_stays_unless_another_is_clearly_better(monkeypatch):
    foretold(monkeypatch, lambda men: (0.9, 0.1))
    assert spending.wisest([{38: 21}, GOOD], {}, PRICES) == {38: 21}
    assert spending.wisest([CHEAP, {}, CHEAP], {}, PRICES) == CHEAP
    assert spending.wisest([{}], {}, PRICES) == {}


def test_they_fight_beside_those_who_stand_there(monkeypatch):
    seen = []
    foretold(monkeypatch, lambda men: seen.append(men) or (0.9, 0.1))
    spending.wisest([CHEAP, GOOD], {17: 40}, PRICES)
    assert all(17 in men for men in seen) and {28: 40, 17: 40} in seen
    seen.clear()
    spending.wisest([CHEAP, GOOD], {17: 1}, PRICES)             # hardly anybody: two months of the same
    assert {28: 80, 17: 1} in seen


def test_worth_is_land_less_the_gold_and_iron_of_the_dead():
    from pforge.players import gamedata
    p = parties.Party({38: 10}, 1, 110, 1.0, 0.1, 0.0, 0.0)
    lands, fights = parties.row(1.0, 0.1)
    assert spending.worth(p) == pytest.approx(parties.LAND * lands - (110 + 10 * gamedata.kind(38).arms) * 0.1 * fights)
