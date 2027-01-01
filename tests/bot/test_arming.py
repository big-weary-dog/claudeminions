"""Arms for our god: which piece, who forges it, and when he goes home for it."""
from types import SimpleNamespace

import pytest

from claudeminions.bot.decisions import arming
from claudeminions.dominions import game_tables

PLATE, FULL, RING = (next(i for i in game_tables.items() if i.name == name) for name in ("Blacksteel Plate", "Blacksteel Full Plate", "Ring of Fire"))
TITAN, HOME, FRONT = 600, 1, 3


class Orders:
    """A titan in *place* and a smith at home, with a laboratory only there."""

    def __init__(self, place: int, smith: dict[str, int], own: dict[str, int], treasury: list[int], earth: int = 10):
        self.nation, self.research, self.gems, self.treasury = 5, {"Construction": 1}, {"earth": earth}, treasury
        self.god, self.smith = (SimpleNamespace(number=n, name=name, unit=SimpleNamespace(province=p, kind=TITAN, health=85)) for n, name, p in ((1, "Leo", place), (2, "Tom", HOME)))
        self.magic, self.on = {1: own, 2: smith}, []

    worn = lambda self, c: dict(enumerate(self.on)) if c is self.god else {}             # noqa: E731
    levels = skill = lambda self, c: self.magic[c.number]                                 # noqa: E731
    army = lambda self, c: []                                                             # noqa: E731
    why_not = lambda self, c, order: "" if c.unit.province == HOME else "no laboratory"   # noqa: E731


@pytest.fixture
def month(monkeypatch):
    def made(place=HOME, smith=None, own=None, treasury=(), now=0.2, **more):
        f, given = Orders(place, smith or {}, own or {}, list(treasury), **more), []
        view = SimpleNamespace(orders=f, mine={1, 2, 3}, reports={n: SimpleNamespace(lab=n == HOME) for n in (1, 2, 3)})
        m = SimpleNamespace(view=view, f=f, moved=set(), given=given)

        def do(*a, quiet=False):
            given.append((a[0]["do"], a[0]["who"], a[0].get("item")))
            if a[0]["do"] == "equip":
                f.on.append(a[0]["item"])
                f.treasury.remove(a[0]["item"])
            return True
        m.do = do
        m.all = lambda team, what, to: given.append((what, team[0].number, to))
        better = {PLATE.number: 0.2, FULL.number: 0.3}
        monkeypatch.setattr(arming.god_life, "border", lambda m: [9])
        monkeypatch.setattr(arming, "prospects", lambda m, god, items=(), casts=(): min(1, now + sum(better.get(i, 0) for i in (*f.on, *items))))
        monkeypatch.setattr(arming, "Range", lambda m: SimpleNamespace(paths=lambda goal, team: {1: (0, 1), 2: (1, 1), 3: (2, 2)}))
        monkeypatch.setattr(arming.situation, "present", lambda view: [f.god, f.smith])
        monkeypatch.setattr(arming.fighting_god, "awake", lambda view: f.god)
        arming.arm(m)
        return given
    return made


def test_a_mage_forges_the_best_that_we_can_pay(month):
    assert month(smith={"earth": 2}) == [("forge", 2, FULL.number)]
    assert month(smith={"earth": 2}, earth=9) == [("forge", 2, PLATE.number)]
    assert month(smith={"fire": 3}) == []


def test_he_puts_on_what_lies_ready_in_the_laboratory(month):
    assert month(treasury=[RING.number, PLATE.number])[0] == ("equip", 1, PLATE.number)


def test_he_goes_home_for_it_if_that_costs_him_little(month):
    assert month(FRONT, treasury=[FULL.number]) == [("move", 1, 2)]
    assert month(FRONT, treasury=[FULL.number], now=0.7) == []              # he wins without it, and three months are too much


def test_he_is_his_own_smith_if_nobody_else_can(month):
    assert month(own={"earth": 2}) == [("forge", 1, FULL.number)]
    assert month(own={"earth": 2}, smith={"earth": 2}) == [("forge", 2, FULL.number)]
    assert month(own={"earth": 1}, now=0.75) == [("forge", 1, PLATE.number)]
    assert month(own={"earth": 1}, now=0.96) == []


def test_two_cuirasses_find_no_room():
    god = SimpleNamespace(unit=SimpleNamespace(kind=TITAN))
    assert arming.has_room(god, [], PLATE) and not arming.has_room(god, [PLATE.number], FULL)


def test_nothing_that_makes_him_run_away_from_his_men():
    """The Berserker Pelt: with it 30% fell behind their men, without it 6%."""
    frenzied = {i.name for i in game_tables.items() if i.frenzied}
    assert {"Berserker Pelt", "Fenris' Pelt", "Harvest Blade"} <= frenzied and "Hell Sword" not in frenzied
    assert arming.is_arms(PLATE) and not any(arming.is_arms(i) for i in game_tables.items() if i.frenzied)
