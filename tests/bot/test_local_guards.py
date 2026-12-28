"""Local guards beside a rival are paid before the soldiers, and out of their gold alone. No game is needed."""
from types import SimpleNamespace

import pytest

from claudeminions.bot.decisions import local_guards, recruiting
from claudeminions.bot.decisions.temperament import STEWARD

US, RIVAL = 50, 60


def month(gold, saving=0, rival=RIVAL, defence=1):
    """Our lands 1 and 2, and land 3 of a rival beside land 2."""
    links, held = {1: [2], 2: [1, 3], 3: [2]}, {2: defence, 1: defence}
    orders = SimpleNamespace(nation=US, gold=gold, turn=5, facts=lambda n: {"defence": held[n]})
    view = SimpleNamespace(orders=orders, home=1, mine={1, 2}, near=links.get, holders={1: US, 2: US, 3: rival}, treaties={},
                           reports={n: SimpleNamespace(fort_holder=US, fort=0, population=5000, unrest=0) for n in (1, 2)})

    def do(order, quiet=False):
        orders.gold -= sum(range(held[order["at"]] + 1, order["level"] + 1))
        held[order["at"]] = order["level"]
    return SimpleNamespace(f=orders, view=view, saving=saving, due=0, memory={}, do=do, temper=STEWARD, held=held)


@pytest.mark.parametrize("gold, saving, rival, level", [
    (2000, 0, RIVAL, 10),
    (600, 0, RIVAL, 1),                 # too large a share of the soldiers' gold
    (2000, 1000, RIVAL, 1),             # what is kept for a building does not count
    (2000, 0, 0, 1),                    # free people do not march in
])
def test_ten_guards_beside_a_rival_if_the_soldiers_hardly_miss_the_gold(gold, saving, rival, level):
    m = month(gold, saving, rival)
    local_guards.beside_rivals(m)
    assert m.held == {1: 1, 2: level} and m.f.gold >= saving


def test_the_soldiers_do_not_take_the_gold_first(monkeypatch):
    m = month(2000)
    for part in (recruiting.assign_leaders, recruiting.hire_commanders):
        for name in ("hire", "scouts", "captain_at_home"):
            monkeypatch.setattr(part, name, lambda m: None, raising=False)
    monkeypatch.setattr(recruiting, "offices", lambda m: [])
    monkeypatch.setattr(recruiting.mercenaries, "MERCS", lambda m: SimpleNamespace(first=lambda: None, last=lambda: None))
    monkeypatch.setattr(recruiting.building, "with_idle_gold", lambda m: None)
    monkeypatch.setattr(recruiting.hire_mages, "better", lambda m: None)
    monkeypatch.setattr(recruiting.raise_soldiers, "soldiers", lambda m: setattr(m.f, "gold", 0))
    recruiting.purse(m)
    assert m.held[2] == 10
