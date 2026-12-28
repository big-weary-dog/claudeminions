"""Gold that is left when the soldiers are paid buys a better mage for the same places."""
from collections import Counter
from types import SimpleNamespace

import pytest

from claudeminions.bot.decisions import hire_mages
from claudeminions.dominions import game_tables
from claudeminions.dominions.install import find_install

pytestmark = pytest.mark.skipif(find_install() is None, reason="reads the installed game")
DAUGHTER, MOTHER = 151, 152         # of Avalon: 9 and 13 study a month for 120 and 305 gold, in two places each


@pytest.mark.parametrize("gold, saving, ready, ordered", [
    (205, 0, 10, MOTHER),
    (184, 0, 10, DAUGHTER),         # one gold short
    (400, 300, 10, DAUGHTER),       # the rest is kept for a fort
    (205, 0, 9, DAUGHTER)])         # her weapons would be missing for a soldier
def test_idle_gold_buys_the_mage_who_studies_more(monkeypatch, gold, saving, ready, ordered):
    queue = Counter({DAUGHTER: 1})
    f = SimpleNamespace(gold=gold)

    def do(order, quiet=False):
        (who, _), = order["commanders"].items()
        sign = 1 if order["do"] == "hire" else -1
        queue[int(who)] += sign
        f.gold -= sign * game_tables.gold(int(who), True)
        return True
    monkeypatch.setattr(hire_mages.recruitable_units, "hiring", lambda view, n: {"commanders": {k: game_tables.gold(k, True) for k in (DAUGHTER, MOTHER)}})
    monkeypatch.setattr(hire_mages.land_production, "means", lambda view, n: None)
    monkeypatch.setattr(hire_mages.land_production, "equipped", lambda view, n, have: ([0] * (ready if queue[MOTHER] else 10), []))
    m = SimpleNamespace(f=f, view=None, saving=saving, memory={}, given=[{"do": "hire", "at": 1, "commanders": {str(DAUGHTER): 1}}], do=do)
    hire_mages.better(m)
    assert +queue == {ordered: 1} and f.gold == gold - 185 * (ordered == MOTHER)
