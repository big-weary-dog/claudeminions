"""Rules for hiring, which the bot follows with --set recruiting=hire or monthly. All of it from the game's own tables, so the game has to be there."""
import pytest

from claudeminions.battles import quick_battle
from claudeminions.bot import best_party, recruiting_plan
from claudeminions.bot.best_party import Means
from claudeminions.dominions import game_tables

try:
    game_tables.kind(18)
except Exception:                                                                                   # noqa: BLE001
    pytest.skip("needs Dominions 6", allow_module_level=True)

MILITIA, ARCHER, HEAVY, COMMANDER, SCOUT, GLADIATOR = 18, 17, 39, 34, 426, 12
WARRIOR, MAMMOTH, SACRED = 131, 419, 422                # Caelum
FOES = [[quick_battle.wild(39, 25), quick_battle.wild(17, 15), quick_battle.chief(35)], [quick_battle.wild(139, 33), quick_battle.wild(140, 15), quick_battle.chief(141)],
        [quick_battle.wild(18, 40), quick_battle.wild(17, 20), quick_battle.chief(35)]]
PRICES = {k: game_tables.gold(k) for k in (WARRIOR, MAMMOTH)}


def test_a_party_keeps_every_limit_and_beats_the_plain_one():
    have, plain = Means(440, 786, 3), {WARRIOR: 40}
    got = best_party.party(PRICES, 1100, have, COMMANDER, FOES)
    assert max(best_party.used(got, PRICES, 1100, have).values()) <= 1
    assert best_party.worth(got, COMMANDER, FOES) >= best_party.worth(plain, COMMANDER, FOES)
    assert got.get(MAMMOTH, 0) >= 3                     # what the game itself said too: mammoths won 70% of staged fights, warriors 53%


def test_nothing_to_buy_is_nothing():
    assert best_party.party(PRICES, 5, Means(440, 786, 3), COMMANDER, FOES) == {}
    assert best_party.party({}, 500, Means(440, 786, 3), COMMANDER, FOES) == {}


def test_gladiators_count_as_spent():
    assert best_party.single_use(GLADIATOR) and not best_party.single_use(HEAVY)
    fight = quick_battle.outlook(quick_battle.drawn({GLADIATOR: 50}, {COMMANDER: 1}), FOES[0])
    assert best_party.worth({GLADIATOR: 50}, COMMANDER, FOES[:1]) == pytest.approx(fight.win - 0.5)


def test_a_handful_is_no_party():
    two, ten = best_party.worth({HEAVY: 2}, COMMANDER, FOES), best_party.worth({HEAVY: 30}, COMMANDER, FOES)
    assert two < 0.1 < ten


def test_horses_do_not_make_a_small_party_larger_but_elephants_do():
    rider = next(k for k in range(1, 4000) if (r := game_tables.kind(k).rides) and not r.tramples)
    assert best_party.body({rider: 2}) == 2 * min(40, game_tables.kind(rider).health)
    assert best_party.body({MAMMOTH: 2}) > 2 * game_tables.kind(MAMMOTH).health


def test_the_crew_of_a_mammoth_counts_as_well():
    beast = game_tables.kind(MAMMOTH)
    assert beast.crew
    assert best_party.body({MAMMOTH: 2}) == 2 * sum(min(40, x.health) for x in (beast, beast.rides, *beast.crew))


def test_a_local_leader_beats_a_better_one_who_takes_the_place_of_a_mage():
    here, there = recruiting_plan.Offer(7, COMMANDER, 55, False), recruiting_plan.Offer(1, COMMANDER, 45, True)
    assert recruiting_plan.captain([there, here], 30) == here
    assert recruiting_plan.captain([there], 30) == there
    assert recruiting_plan.captain([recruiting_plan.Offer(1, SCOUT, 35)], 30) is None


def test_scouts_come_from_new_lands_when_they_can():
    assert recruiting_plan.scout([recruiting_plan.Offer(1, SCOUT, 35, True), recruiting_plan.Offer(9, SCOUT, 40, False)]).land == 9
    assert recruiting_plan.scout([recruiting_plan.Offer(1, COMMANDER, 55)]) is None


def test_ferries_grow_with_the_way_and_the_army():
    assert recruiting_plan.ferries(30, 1) == 0
    assert recruiting_plan.ferries(20, 2) == 2 and recruiting_plan.ferries(30, 3) == 4 and recruiting_plan.ferries(30, 3, 100) == 2


CAPITAL = recruiting_plan.Shop(1, PRICES, {COMMANDER: 45}, Means(220, 390, 3))
VILLAGE = recruiting_plan.Shop(9, {MILITIA: 7}, {COMMANDER: 55, SCOUT: 35}, Means(60, 60, 1), fort=False)


def bought(got, why):
    return [(x.land, x.kind) for x in got if x.why == why]


@pytest.mark.parametrize("gold", [0, 50, 200, 600, 1500])
def test_a_month_keeps_to_the_gold_the_means_and_one_commander_a_land(gold):
    shops = {s.land: s for s in (CAPITAL, VILLAGE)}
    got = recruiting_plan.recruit([*shops.values()], recruiting_plan.Need(gold, FOES, waiting=20, scouts=1))
    assert sum((shops[x.land].troops | shops[x.land].leaders)[x.kind] * x.count for x in got) <= gold
    for land, shop in shops.items():
        assert sum(x.count for x in got if x.land == land and x.kind in shop.leaders) <= 1
        men = {x.kind: x.count for x in got if x.land == land and x.kind in shop.troops}
        assert max(recruiting_plan.best_party.used(men, shop.troops, gold, shop.means).values()) <= 1


def test_whoever_stands_idle_gets_a_leader_first():
    got = recruiting_plan.recruit([CAPITAL, VILLAGE], recruiting_plan.Need(400, FOES, waiting=30))
    assert got[0] == recruiting_plan.Buy(9, COMMANDER, 1, recruiting_plan.LEADER)
    assert not bought(recruiting_plan.recruit([CAPITAL], recruiting_plan.Need(40, FOES, waiting=30, room=30)), recruiting_plan.LEADER)


def test_new_soldiers_leave_gold_for_their_leader():
    got = recruiting_plan.recruit([CAPITAL], recruiting_plan.Need(300, FOES))
    assert bought(got, recruiting_plan.ARMY) and bought(got, recruiting_plan.LEADER) == [(1, COMMANDER)]


def test_villages_get_what_the_forts_cannot_use():
    busy = recruiting_plan.Need(300, FOES, scouts=0)
    assert not bought(recruiting_plan.recruit([CAPITAL, VILLAGE], busy), recruiting_plan.LOCAL)
    rich = bought(recruiting_plan.recruit([CAPITAL, VILLAGE], recruiting_plan.Need(2000, FOES, room=500)), recruiting_plan.LOCAL)
    assert rich == [(9, MILITIA), (9, COMMANDER)]


def test_another_way_to_choose_soldiers_can_be_put_in():
    got = recruiting_plan.recruit([CAPITAL], recruiting_plan.Need(400, FOES), choose=lambda prices, gold, have, chief, foes: {WARRIOR: 6})
    assert [x for x in got if x.why == recruiting_plan.ARMY] == [recruiting_plan.Buy(1, WARRIOR, 6, recruiting_plan.ARMY)]


def test_a_month_like_the_last_costs_nothing(monkeypatch):
    first = best_party.monthly(PRICES, 1100, Means(440, 786, 3), COMMANDER, FOES)
    monkeypatch.setattr(best_party, "party", None)                       # would fail if it had to think again
    again = best_party.monthly(PRICES, 1110, Means(441, 788, 3), COMMANDER, FOES)
    assert again.keys() == first.keys()
    for gold, have, men in ((1100, Means(440, 786, 3), first), (1110, Means(441, 788, 3), again)):
        assert max(best_party.used(men, PRICES, gold, have).values()) <= 1


def test_giants_among_the_sacred_take_two_holy_points():
    from claudeminions.bot.decisions import choose_soldiers
    giant, prices = game_tables.kind(845), {845: 100}
    assert giant.holy == 2 and giant.sacred
    assert choose_soldiers.raised(prices, 10_000, Means(9999, 9999, 5)) == {845: 2}
    assert best_party.filled({}, 845, prices, 10_000, Means(9999, 9999, 5)) == {845: 2}
