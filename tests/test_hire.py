"""Rules for hiring that no bot follows yet. All of it from the game's own tables, so the game has to be there."""
import pytest

from pforge.players import clash, gamedata, hire
from pforge.players.steward import Means

try:
    gamedata.kind(18)
except Exception:                                                                                   # noqa: BLE001
    pytest.skip("needs Dominions 6", allow_module_level=True)

MILITIA, ARCHER, HEAVY, COMMANDER, SCOUT, GLADIATOR = 18, 17, 39, 34, 426, 12
WARRIOR, MAMMOTH, SACRED = 131, 419, 422                # Caelum
FOES = [[clash.wild(39, 25), clash.wild(17, 15), clash.chief(35)], [clash.wild(139, 33), clash.wild(140, 15), clash.chief(141)],
        [clash.wild(18, 40), clash.wild(17, 20), clash.chief(35)]]
PRICES = {k: gamedata.gold(k) for k in (WARRIOR, MAMMOTH)}


def test_the_tightest_limit_comes_first():
    k = gamedata.kind(HEAVY)
    have = Means(k.arms * 10, k.points * 100, 1)
    assert hire.binds({HEAVY: 10}, {HEAVY: 10}, 1000, have) == ["resources"]
    assert hire.binds({HEAVY: 10}, {HEAVY: 10}, 100, Means(1e6, 1e6, 1)) == ["gold"]
    assert hire.binds({HEAVY: 1}, {HEAVY: 10}, 1000, have) == []


def test_a_party_keeps_every_limit_and_is_never_worse_than_the_first_guess():
    have, start = Means(440, 786, 3), {WARRIOR: 40}
    got = hire.party(PRICES, 1100, have, COMMANDER, FOES, start)
    assert max(hire.used(got, PRICES, 1100, have).values()) <= 1
    assert hire.worth(got, COMMANDER, FOES) >= hire.worth(start, COMMANDER, FOES)
    assert got.get(MAMMOTH, 0) >= 3                     # what the game itself said too: mammoths won 70% of staged fights, warriors 53%


def test_nothing_to_buy_is_nothing():
    assert hire.party(PRICES, 5, Means(440, 786, 3), COMMANDER, FOES) == {}
    assert hire.party({}, 500, Means(440, 786, 3), COMMANDER, FOES) == {}


def test_gladiators_count_as_spent():
    assert hire.single_use(GLADIATOR) and not hire.single_use(HEAVY)
    fight = clash.outlook(clash.drawn({GLADIATOR: 50}, {COMMANDER: 1}), FOES[0])
    assert hire.worth({GLADIATOR: 50}, COMMANDER, FOES[:1]) == pytest.approx(fight.win - 0.5)


def test_a_handful_is_no_party():
    two, ten = hire.worth({HEAVY: 2}, COMMANDER, FOES), hire.worth({HEAVY: 30}, COMMANDER, FOES)
    assert two < 0.1 < ten


def test_a_local_leader_beats_a_better_one_who_takes_the_place_of_a_mage():
    here, there = hire.Offer(COMMANDER, 55, 7, False), hire.Offer(COMMANDER, 45, 1, True)
    assert hire.captain([there, here], 30) == here
    assert hire.captain([there], 30) == there
    assert hire.captain([hire.Offer(SCOUT, 35)], 30) is None


def test_scouts_come_from_new_lands_when_they_can():
    kind = next(k for k in range(1, 4000) if (u := gamedata.kind(k)) and u.name == "Scout" and u.stealthy)
    assert hire.eyes([hire.Offer(kind, 35, 1, True), hire.Offer(kind, 40, 9, False)]).land == 9
    assert hire.eyes([hire.Offer(COMMANDER, 55)]) is None


def test_ferries_grow_with_the_way_and_the_army():
    assert hire.ferries(30, 1) == 0
    assert hire.ferries(20, 2) == 2 and hire.ferries(30, 3) == 4 and hire.ferries(30, 3, 100) == 2


def test_local_troops_are_for_gold_that_would_lie_idle():
    assert hire.local(1, 200, 85, 55)
    assert not hire.local(2, 0, 85, 55)
    assert hire.local(0, 0, 85, 0, worth=1.4)            # where the natives are better than one's own
    assert hire.local(8, 0, 85) and not hire.local(4, 0, 85)


def test_who_is_short_of_resources_builds_early():
    assert hire.fort_month(1, 600, 450, 200) == 3
    assert hire.fort_month(1, 600, 450, 450) == 99
    assert hire.fort_month(5, 1200, 450, 450) == 5


def test_spare_gold_first_leads_then_builds_then_levies():
    assert hire.next_use(30, 0, ["resources"], 1500, 0) == "leader"
    assert hire.next_use(0, 0, ["resources"], 1500, 0) == "fort"
    assert hire.next_use(0, 0, ["resources", "gold"], 1500, 0) == "local levy"
    assert hire.next_use(0, 0, ["resources"], 600, 0) == "local levy"
    assert hire.next_use(0, 0, ["resources"], 600, 500) == "keep"


def test_a_month_like_the_last_costs_nothing(monkeypatch):
    prices, foes = {WARRIOR: gamedata.gold(WARRIOR), MAMMOTH: gamedata.gold(MAMMOTH)}, FOES
    first = hire.monthly(prices, 1100, Means(440, 786, 3), COMMANDER, foes)
    monkeypatch.setattr(hire, "party", None)                        # would fail if it had to think again
    again = hire.monthly(prices, 1110, Means(441, 788, 3), COMMANDER, foes)
    assert again.keys() == first.keys()
    for gold, have, men in ((1100, Means(440, 786, 3), first), (1110, Means(441, 788, 3), again)):
        assert max(hire.used(men, prices, gold, have).values()) <= 1


def test_two_nations_pay_more_for_a_fort():
    assert hire.fort_price(60) == 1000 and hire.fort_price(53) == 1500 == hire.fort_price(7)
