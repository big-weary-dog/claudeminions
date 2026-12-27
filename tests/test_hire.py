"""Rules for hiring, which the bot follows with --set recruiting=hire or monthly. All of it from the game's own tables, so the game has to be there."""
import pytest

from pforge.players import clash, gamedata, hire, party
from pforge.players.party import Means

try:
    gamedata.kind(18)
except Exception:                                                                                   # noqa: BLE001
    pytest.skip("needs Dominions 6", allow_module_level=True)

MILITIA, ARCHER, HEAVY, COMMANDER, SCOUT, GLADIATOR = 18, 17, 39, 34, 426, 12
WARRIOR, MAMMOTH, SACRED = 131, 419, 422                # Caelum
FOES = [[clash.wild(39, 25), clash.wild(17, 15), clash.chief(35)], [clash.wild(139, 33), clash.wild(140, 15), clash.chief(141)],
        [clash.wild(18, 40), clash.wild(17, 20), clash.chief(35)]]
PRICES = {k: gamedata.gold(k) for k in (WARRIOR, MAMMOTH)}


def test_a_party_keeps_every_limit_and_beats_the_plain_one():
    have, plain = Means(440, 786, 3), {WARRIOR: 40}
    got = party.party(PRICES, 1100, have, COMMANDER, FOES)
    assert max(party.used(got, PRICES, 1100, have).values()) <= 1
    assert party.worth(got, COMMANDER, FOES) >= party.worth(plain, COMMANDER, FOES)
    assert got.get(MAMMOTH, 0) >= 3                     # what the game itself said too: mammoths won 70% of staged fights, warriors 53%


def test_nothing_to_buy_is_nothing():
    assert party.party(PRICES, 5, Means(440, 786, 3), COMMANDER, FOES) == {}
    assert party.party({}, 500, Means(440, 786, 3), COMMANDER, FOES) == {}


def test_gladiators_count_as_spent():
    assert party.single_use(GLADIATOR) and not party.single_use(HEAVY)
    fight = clash.outlook(clash.drawn({GLADIATOR: 50}, {COMMANDER: 1}), FOES[0])
    assert party.worth({GLADIATOR: 50}, COMMANDER, FOES[:1]) == pytest.approx(fight.win - 0.5)


def test_a_handful_is_no_party():
    two, ten = party.worth({HEAVY: 2}, COMMANDER, FOES), party.worth({HEAVY: 30}, COMMANDER, FOES)
    assert two < 0.1 < ten


def test_horses_do_not_make_a_small_party_larger_but_elephants_do():
    rider = next(k for k in range(1, 4000) if (r := gamedata.kind(k).rides) and not r.tramples)
    assert party.body({rider: 2}) == 2 * min(40, gamedata.kind(rider).health)
    assert party.body({MAMMOTH: 2}) > 2 * gamedata.kind(MAMMOTH).health


def test_the_crew_of_a_mammoth_counts_as_well():
    beast = gamedata.kind(MAMMOTH)
    assert beast.crew
    assert party.body({MAMMOTH: 2}) == 2 * sum(min(40, x.health) for x in (beast, beast.rides, *beast.crew))


def test_a_local_leader_beats_a_better_one_who_takes_the_place_of_a_mage():
    here, there = hire.Offer(7, COMMANDER, 55, False), hire.Offer(1, COMMANDER, 45, True)
    assert hire.captain([there, here], 30) == here
    assert hire.captain([there], 30) == there
    assert hire.captain([hire.Offer(1, SCOUT, 35)], 30) is None


def test_scouts_come_from_new_lands_when_they_can():
    assert hire.scout([hire.Offer(1, SCOUT, 35, True), hire.Offer(9, SCOUT, 40, False)]).land == 9
    assert hire.scout([hire.Offer(1, COMMANDER, 55)]) is None


def test_ferries_grow_with_the_way_and_the_army():
    assert hire.ferries(30, 1) == 0
    assert hire.ferries(20, 2) == 2 and hire.ferries(30, 3) == 4 and hire.ferries(30, 3, 100) == 2


CAPITAL = hire.Shop(1, PRICES, {COMMANDER: 45}, Means(220, 390, 3))
VILLAGE = hire.Shop(9, {MILITIA: 7}, {COMMANDER: 55, SCOUT: 35}, Means(60, 60, 1), fort=False)


def bought(got, why):
    return [(x.land, x.kind) for x in got if x.why == why]


@pytest.mark.parametrize("gold", [0, 50, 200, 600, 1500])
def test_a_month_keeps_to_the_gold_the_means_and_one_commander_a_land(gold):
    shops = {s.land: s for s in (CAPITAL, VILLAGE)}
    got = hire.recruit([*shops.values()], hire.Need(gold, FOES, waiting=20, scouts=1))
    assert sum((shops[x.land].troops | shops[x.land].leaders)[x.kind] * x.count for x in got) <= gold
    for land, shop in shops.items():
        assert sum(x.count for x in got if x.land == land and x.kind in shop.leaders) <= 1
        men = {x.kind: x.count for x in got if x.land == land and x.kind in shop.troops}
        assert max(hire.party.used(men, shop.troops, gold, shop.means).values()) <= 1


def test_whoever_stands_idle_gets_a_leader_first():
    got = hire.recruit([CAPITAL, VILLAGE], hire.Need(400, FOES, waiting=30))
    assert got[0] == hire.Buy(9, COMMANDER, 1, hire.LEADER)
    assert not bought(hire.recruit([CAPITAL], hire.Need(40, FOES, waiting=30, room=30)), hire.LEADER)


def test_new_soldiers_leave_gold_for_their_leader():
    got = hire.recruit([CAPITAL], hire.Need(300, FOES))
    assert bought(got, hire.ARMY) and bought(got, hire.LEADER) == [(1, COMMANDER)]


def test_villages_get_what_the_forts_cannot_use():
    busy = hire.Need(300, FOES, scouts=0)
    assert not bought(hire.recruit([CAPITAL, VILLAGE], busy), hire.LOCAL)
    rich = bought(hire.recruit([CAPITAL, VILLAGE], hire.Need(2000, FOES, room=500)), hire.LOCAL)
    assert rich == [(9, MILITIA), (9, COMMANDER)]


def test_another_way_to_choose_soldiers_can_be_put_in():
    got = hire.recruit([CAPITAL], hire.Need(400, FOES), choose=lambda prices, gold, have, chief, foes: {WARRIOR: 6})
    assert [x for x in got if x.why == hire.ARMY] == [hire.Buy(1, WARRIOR, 6, hire.ARMY)]


def test_a_month_like_the_last_costs_nothing(monkeypatch):
    first = party.monthly(PRICES, 1100, Means(440, 786, 3), COMMANDER, FOES)
    monkeypatch.setattr(party, "party", None)                       # would fail if it had to think again
    again = party.monthly(PRICES, 1110, Means(441, 788, 3), COMMANDER, FOES)
    assert again.keys() == first.keys()
    for gold, have, men in ((1100, Means(440, 786, 3), first), (1110, Means(441, 788, 3), again)):
        assert max(party.used(men, PRICES, gold, have).values()) <= 1


def test_giants_among_the_sacred_take_two_holy_points():
    from pforge.players.brain import buying
    giant, prices = gamedata.kind(845), {845: 100}
    assert giant.holy == 2 and giant.sacred
    assert buying.raised(prices, 10_000, Means(9999, 9999, 5)) == {845: 2}
    assert party.filled({}, 845, prices, 10_000, Means(9999, 9999, 5)) == {845: 2}
