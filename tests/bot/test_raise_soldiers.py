"""One purse for the soldiers of all lands: a gold piece goes where it buys most."""
import itertools
from collections import Counter
from types import SimpleNamespace

import pytest

from claudeminions.battles import quick_battle
from claudeminions.bot.decisions import raise_soldiers
from claudeminions.bot.decisions.choose_soldiers import Offer
from claudeminions.bot.decisions.raise_soldiers import Land, able, purchase, share_out, worth_of_gold
from claudeminions.bot.decisions.temperament import STEWARD
from claudeminions.bot.questions.land_production import Means
from claudeminions.dominions import game_tables
from claudeminions.dominions.install import find_install

pytestmark = pytest.mark.skipif(find_install() is None, reason="reads the installed game")

WARRIOR, ICECLAD, MAMMOTH, SPEAR = 131, 132, 419, 28
CAPTAINS = 34, 116                              # a Commander, and a dearer Commander of Ulm who is worth more


def offered(have, **likes):
    kinds = [game_tables.kind(globals()[name]) for name in likes]
    return Offer(kinds, [game_tables.gold(k.number) for k in kinds], list(likes.values()), have)


def capital(resources=400):
    return Land(1, offered(Means(resources, 400, 0), ICECLAD=105.0, MAMMOTH=195.0))


def village(room=40, **more):
    have = Means(100, 100, 0)
    return Land(2, offered(have, SPEAR=40.0), room=room, fewest=4, after=offered(have, SPEAR=40.0), **more)


def test_good_soldiers_first_then_villagers_then_mammoths():
    few = share_out([capital(), village()], 60)
    assert set(few[0].troops) == {ICECLAD} and not few[1].troops
    some = share_out([capital(), village()], 260)
    assert some[0].troops[ICECLAD] == 10 and some[1].troops[SPEAR] >= 8 and MAMMOTH not in some[0].troops
    much = share_out([Land(1, offered(Means(400, 800, 0), ICECLAD=105.0, MAMMOTH=195.0)), village()], 5000)
    assert much[1].troops[SPEAR] >= 8 and sum(lot.gold for lot in much) <= 5000


def test_a_captain_is_part_of_the_price():
    assert not share_out([village(room=0)], 1000)[0].troops                                   # nobody could lead them
    lot = share_out([village(room=0, captain=(34, 60, 40))], 1000)[0]
    assert lot.captain == 34 and lot.gold == 60 + sum(game_tables.gold(k) * n for k, n in lot.troops.items())
    assert not share_out([village(room=0, captain=(34, 60, 40))], 90)[0].troops                # too few for the rest of the gold
    assert not share_out([village(captain=(34, 60, 40))], 1000)[0].captain                    # somebody with room is there


def test_never_more_than_the_purse_and_close_to_the_best():
    lands = [capital(200), village(), village(room=0, captain=(34, 60, 40))]
    for purse in range(0, 700, 45):
        lots = share_out(lands, purse)
        assert sum(lot.gold for lot in lots) <= purse
        steps = [[land.lot(gold, 0.0) for gold in range(0, purse + 1, 15)] for land in lands]
        best = max(sum(lot.worth for lot in some) for some in itertools.product(*steps) if sum(lot.gold for lot in some) <= purse)
        assert sum(lot.worth for lot in lots) >= 0.9 * best


def test_gold_is_never_kept_for_better_soldiers():
    """Few resources are left for Iceclads, and still the rest goes to a mammoth now."""
    now = capital(200)
    assert worth_of_gold([now], 5000) == 0 and MAMMOTH in share_out([now], 200)[0].troops


def test_no_land_buys_nothing():
    assert share_out([], 100) == [] and raise_soldiers.Lot().gold == 0


def month(monkeypatch, unrest, forts=(), gold=1000, saving=0, captains=None):
    """A month with a land for each number in *unrest*, where spearmen are for hire."""
    us, lands = 50, range(1, len(unrest) + 1)
    orders = SimpleNamespace(nation=us, turn=1, gold=gold, provinces={n: SimpleNamespace(commanders=[], troops=[]) for n in lands})
    view = SimpleNamespace(orders=orders, home=1, near=lambda n: [99], holders={}, mine=set(lands), reports={n: SimpleNamespace(fort_holder=us, fort=n in forts, unrest=u) for n, u in zip(lands, unrest)})
    for name, value in dict(means=Means(100, 100, 0), left=Means(100, 100, 0), places=1).items():
        monkeypatch.setattr(raise_soldiers, name, lambda *_, value=value: value)
    monkeypatch.setattr(raise_soldiers.recruitable_units, "hiring", lambda *_: {"troops": {SPEAR: 10}, "commanders": captains or {}})
    monkeypatch.setattr(raise_soldiers.commander_skills, "staying", lambda *_: [])
    monkeypatch.setattr(raise_soldiers.situation, "idle_troops", lambda *_: [])
    return SimpleNamespace(view=view, temper=STEWARD, f=orders, saving=saving, dials=STEWARD.dials, on_site=set())


def test_a_restless_fort_still_raises_soldiers_and_a_restless_village_does_not(monkeypatch):
    m = month(monkeypatch, unrest=[45, 29, 30, 60], forts=[1, 4])
    assert [land.number for land in able(m)] == [1, 2, 4]


def test_the_captain_is_one_we_can_pay_beside_the_building(monkeypatch):
    cheap, dear = CAPTAINS
    prices = {k: game_tables.gold(k, True) for k in CAPTAINS}
    assert able(month(monkeypatch, [0], captains=prices))[0].captain[0] == dear
    assert able(month(monkeypatch, [0], captains=prices, saving=1000 - prices[cheap]))[0].captain[0] == cheap


def test_armour_is_bought_with_the_resources_that_are_there(monkeypatch):
    """The whole choice at once, against thirty spearmen: Iceclads as far as the resources go, and none of the gold is left while anybody can be had."""
    prices = {k: game_tables.gold(k) for k in (WARRIOR, ICECLAD, MAMMOTH)}
    line = tuple(quick_battle.drawn({SPEAR: 30}, {34: 1}))
    for name, value in dict(force=Counter({WARRIOR: 30}), chief=34, foes=(line,)).items():
        monkeypatch.setattr(raise_soldiers.army_future, name, lambda *_, value=value: value)
    nothing = dict.fromkeys(prices, 0.0)
    rich, poor = [purchase(SimpleNamespace(view=None, dials=None, memory={}, soldier_worth=1.0), [Land(1, Offer.of(prices, Means(arms, 487, 0), nothing))], 300)[0] for arms in (900, 150)]
    assert rich.troops.get(ICECLAD, 0) >= 15 and rich.gold > 270
    assert poor.troops.get(ICECLAD, 0) < rich.troops[ICECLAD] and poor.troops[WARRIOR] > rich.troops.get(WARRIOR, 0)
