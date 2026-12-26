"""Who raises a fort stays until it stands, and a fort that nobody works on gets somebody."""
from types import SimpleNamespace

import pytest

from pforge.players import bots, codes, steward

LINKS = {1: [2], 2: [1, 3], 3: [2]}


def commander(number, land, order=codes.DEFEND):
    return SimpleNamespace(number=number, name=f"c{number}", order=order, unit=SimpleNamespace(province=land, kind=1))


@pytest.fixture
def bot(monkeypatch):
    """Three lands in a row, a fort in the first and another begun in the third. All the forts that are wanted."""
    monkeypatch.setattr(bots.gamedata, "kind", lambda k: SimpleNamespace(mage=False, stealthy=False, leads=40))
    monkeypatch.setattr(bots.plans, "forts_wanted", lambda *a: 2)
    monkeypatch.setattr(bots.plans, "lab_sites", lambda view: [])
    land = lambda fort, building: SimpleNamespace(fort=fort, building=building, lab=True)                      # noqa: E731
    out = bots.Bot(bots.STEWARD, 1)
    out.f = SimpleNamespace(nation=5, turn=12, gold=300, commanders=[], army=lambda c: [], levels=lambda c: {})
    out.view = SimpleNamespace(mine=[1, 2, 3], home=1, gods={}, orders=out.f, reports={1: land(1, 0), 2: land(0, 0), 3: land(0, 1)},
                               paths=lambda to: {p: (abs(p - to), p + (to > p) - (to < p)) for p in LINKS})
    out.orders = []
    out._do = lambda *actions, quiet=False: not out.orders.extend(actions)

    def people(*them):
        out.f.commanders = list(them)
        out.on_site = {c.number for c in them if c.order == codes.FORT}
        out.moved = set(out.on_site)
        return out
    out.people = people
    return out


def test_nobody_else_is_sent_while_the_builder_is_at_work(bot):
    bot.people(commander(7, 3, codes.FORT), commander(8, 1))._build()
    assert bot._mason() == 0 and bot.orders == []


def test_an_abandoned_fort_gets_a_new_builder(bot):
    bot.people(commander(7, 1), commander(8, 1))._build()
    assert [(a["do"], a["to"]) for a in bot.orders] == [("move", 2)]


def test_the_work_goes_on_without_paying_again(bot):
    bot.people(commander(7, 3), commander(8, 3))._build()
    assert [a["do"] for a in bot.orders] == ["build fort"]


def test_a_builder_is_given_no_soldiers(bot, monkeypatch):
    monkeypatch.setattr(steward.brief, "idle_troops", lambda view, n: [1] * 20)
    monkeypatch.setattr(steward.gamedata, "kind", lambda k: SimpleNamespace(mage=False, leads=40))
    bot.people(commander(7, 3, codes.FORT))
    assert steward.muster(bot.view, apart=bot.on_site) == []
    assert [a["who"] for a in steward.muster(bot.view)] == [7]
