"""Which conquered lands raise troops, on a made-up country. No game needed."""
import random
from collections import Counter
from types import SimpleNamespace

from claudeminions.bot import bot_settings
from claudeminions.bot.decisions import choose_soldiers, local_recruits
from claudeminions.bot.decisions.temperament import STEWARD, tuned
from claudeminions.bot.questions import commander_skills, situation
from claudeminions.dominions import game_tables, order_codes


def country(seed):
    """Twelve lands with any resources, unrest, idle soldiers, queues and leaders."""
    dice = random.Random(seed)
    report = lambda: SimpleNamespace(fort=dice.random() < .1, fort_holder=dice.choice((60, 60, 60, 61)), unrest=dice.choice((None, 0, 10, 40)),     # noqa: E731
                                     resources=dice.choice((None, *range(10, 160, 5))))
    reports = {n: report() for n in range(1, 13)}
    queue = lambda: SimpleNamespace(troops=[0] * dice.choice((0, 0, 0, 5, 45)), commanders=[0] * dice.choice((0, 0, 1)))                          # noqa: E731
    leaders = [SimpleNamespace(number=n, order=order_codes.DEFEND, unit=SimpleNamespace(province=n, kind=34)) for n in reports if dice.random() < .3]
    orders = SimpleNamespace(nation=60, gold=dice.choice((100, 200, 500, 1000, 2000, 3500)), provinces={n: queue() for n in reports}, commanders=leaders)
    return SimpleNamespace(mine=sorted(reports), reports=reports, orders=orders, idle={n: dice.choice((0, 0, 3, 6)) for n in reports}, saving=dice.choice((0, 0, 400)))


def hired(monkeypatch, view, settings=None):
    """What `villagers` orders. A land raises one soldier for ten resources, at ten gold each."""
    given, f, temper = [], view.orders, tuned(STEWARD, settings or {})
    levy = lambda m, n, purse, *_: Counter({28: k}) if (k := max(0, min(view.reports[n].resources, purse) // 10)) else Counter()                  # noqa: E731

    def do(order):
        given.append(order)
        f.gold -= 60 if "commanders" in order else 10 * sum(order["troops"].values())
        return True
    monkeypatch.setattr(choose_soldiers, "BUYER", levy)
    monkeypatch.setattr(commander_skills, "leader", lambda v, n, purse=None: (34, 60))
    monkeypatch.setattr(situation, "idle_troops", lambda v, n: [0] * view.idle[n])
    monkeypatch.setattr(game_tables, "kind", lambda k: SimpleNamespace(leads=40))
    local_recruits.villagers(SimpleNamespace(f=f, view=view, saving=view.saving, temper=temper, dials=temper.dials, on_site=set(), do=do))
    return given


def as_before(view):
    """The rule with the numbers it had before they became dials: 40 resources, lots of 8, 2 lands."""
    f, out = view.orders, []
    lands = [n for n in view.mine if not view.reports[n].fort and view.reports[n].fort_holder == 60 and (view.reports[n].unrest or 0) < 30
             and (view.reports[n].resources or 0) >= 40]
    for n in sorted(lands, key=lambda n: -view.reports[n].resources)[:2 + (f.gold > 900) + (f.gold > 1800) + (f.gold > 3000)]:
        if f.gold < 150 + view.saving:
            break
        lot, queue = max(0, min(view.reports[n].resources, f.gold - view.saving - 75) // 10), f.provinces[n]
        if lot + view.idle[n] + len(queue.troops) < 8:
            continue
        if not any(c.unit.province == n for c in f.commanders) and not queue.commanders:
            out.append({"do": "hire", "at": n, "commanders": {"34": 1}})
            f.gold -= 60
        if lot and view.idle[n] + len(queue.troops) < 40:
            out.append({"do": "hire", "at": n, "troops": {"28": lot}})
            f.gold -= 10 * lot
    return out


def test_the_dials_change_nothing_until_they_are_turned(monkeypatch):
    orders = [as_before(country(seed)) for seed in range(400)]
    assert sum(map(bool, orders)) > 150
    assert [hired(monkeypatch, country(seed)) for seed in range(400)] == orders


def test_more_lands_and_smaller_lots(monkeypatch):
    def view():
        v = country(1)
        for n, r in v.reports.items():
            r.fort, r.fort_holder, r.unrest, r.resources, v.idle[n] = 0, 60, 0, 10 * n, 0
            v.orders.provinces[n] = SimpleNamespace(troops=[], commanders=[])
        v.orders.gold, v.orders.commanders, v.saving = 5000, [], 0
        return v
    where = lambda settings: [x["at"] for x in hired(monkeypatch, view(), settings) if "troops" in x]                                             # noqa: E731
    assert where({}) == [12, 11, 10, 9, 8]                                  # two, and three more for that much gold. Five men are too few
    assert where({"locals_lands": 8, "locals_lot": 4}) == [12, 11, 10, 9, 8, 7, 6, 5, 4]
    assert where({"locals_lands": 8, "locals_lot": 1, "locals_iron": 20}) == [12, 11, 10, 9, 8, 7, 6, 5, 4, 3, 2]
    assert where({"locals_lands": 0}) == []


def test_the_dials_can_be_set_by_name():
    knobs = {k.name: k for k in bot_settings.KNOBS}
    assert knobs["locals_lands"].fit(8) == 8 and knobs["locals_lot"].fit(4) == 4 and knobs["locals_iron"].fit(20) == 20
