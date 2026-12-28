"""Fights played through on paper. The units come from the game's own tables, so the game has to be there."""
import pytest

from claudeminions.battles import quick_battle
from claudeminions.battles.quick_battle import TUNING, chief, landing, outlook, troops
from claudeminions.dominions import game_tables

try:
    game_tables.kind(18)
except Exception:                                                                                   # noqa: BLE001
    pytest.skip("needs Dominions 6", allow_module_level=True)

ARCHER, LIGHT, HEAVY, LEADER = 17, 28, 38, 34              # LIGHT and HEAVY differ only in their mail and how fast it lets them walk


def army(kind, count, **more):
    return [troops(kind, count, **more), chief(LEADER)]


def test_fewer_arrows_land_from_afar_and_more_from_a_steady_hand():
    assert landing(10, 5, 25) > landing(10, 20, 25) > landing(10, 35, 25) > 0
    assert 1 > landing(13, 20, 25) > landing(10, 20, 25) > landing(8, 20, 25)
    assert landing(10, 20, 50) > landing(10, 20, 25)                        # a crowd is easier to hit


def test_archers_walk_up_until_they_are_in_range_and_then_shoot():
    archers, foes = (quick_battle._Squad(g, 10) for g in (troops(ARCHER, 20, order="fire"), troops(HEAVY, 20)))
    reach, hits, rounds = quick_battle._bow(ARCHER)[1], {}, 0
    while not hits:
        before, rounds = archers.at, rounds + 1
        assert rounds < 20
        quick_battle._round(rounds, [archers], [foes], TUNING, TUNING.gap, hits)
    assert rounds > 1 and TUNING.gap - archers.at == pytest.approx(reach)
    assert archers.at == before                                             # nobody shoots while walking


def test_the_bigger_of_two_equal_armies_is_favoured():
    small, big = army(HEAVY, 20), army(HEAVY, 30)
    assert outlook(big, small).edge > 0 > outlook(small, big).edge
    assert outlook(big, small).win > outlook(small, small).win > outlook(small, big).win
    assert outlook(big, small).lost < outlook(small, big).lost


def test_mail_helps_the_same_men_against_arrows():
    archers = army(ARCHER, 40, order="fire")
    heavy, light = outlook(army(HEAVY, 20), archers), outlook(army(LIGHT, 20), archers)
    assert heavy.edge > light.edge and heavy.lost < light.lost


def test_odds_are_corrected_as_far_as_we_ask():
    assert quick_battle.blended(1.3, 2.0, 0) == 1.3
    assert quick_battle.blended(1.3, -1) < quick_battle.blended(1.3, 0) < quick_battle.blended(1.3, 1)
    assert abs(quick_battle.blended(1.3, 1, 0.5) - 1.3) < abs(quick_battle.blended(1.3, 1, 1) - 1.3)
    assert quick_battle.blended(0, 1) == 0


def test_berserkers_hold_longer():
    wild = next(k for k in map(game_tables.kind, range(1, 3000)) if k.abilities.get("berserk", 0) > 0 and not k.rides)
    assert quick_battle._facts(wild.number).fury == quick_battle.FURY


def test_the_archers_on_a_mammoth_count_and_shoot_on_the_way(monkeypatch):
    MAMMOTH, ours = 419, [troops(419, 6), chief(LEADER)]
    assert quick_battle.men([troops(MAMMOTH, 6), troops(HEAVY, 10), chief(LEADER)]) == 28
    full, bare = [], []
    quick_battle.play(ours, army(HEAVY, 80), tale=full)
    cached = quick_battle._facts, quick_battle._strikes
    try:
        monkeypatch.setattr(quick_battle, "_crew", lambda kind: ())
        for f in cached:
            f.cache_clear()
        quick_battle.play(ours, army(HEAVY, 80), tale=bare)
    finally:
        for f in cached:
            f.cache_clear()
    assert len(full) < len(bare)                    # over sooner, and further on in every round until then
    assert all(a[0] >= b[0] and a[1] <= b[1] for a, b in zip(full, bare)) and full[1][1] < bare[1][1]


@pytest.mark.parametrize("kind", (22, 40, 173))
def test_our_dominion_makes_us_braver_and_independents_less_so(kind):
    side = army(kind, 20)
    (here, there), (us, them) = ([quick_battle.morale(side, quick_battle.Ground(dominion=d), foes)[kind, False] for d in (0, 1)] for foes in (False, True))
    assert there == here + 1 and them == us - 1


def test_a_nation_is_braver_in_its_own_dominion_than_in_that_of_a_third():
    own, third, nobodys, ours = (quick_battle.morale(army(HEAVY, 20), quick_battle.Ground(True, *god), True)[HEAVY, False]
                                 for god in ((-1, True), (-1, False), (0,), (1,)))
    assert own == nobodys + 1 and third == ours == nobodys - 1


def test_a_type_with_nobody_left_changes_nothing():
    side = army(HEAVY, 20)
    for more in ([troops(ARCHER, 0)], [chief(162, 0)]):
        for defending in (False, True):
            assert quick_battle.morale([*side, *more], defending=defending) == quick_battle.morale(side, defending=defending)
    assert quick_battle.morale([troops(HEAVY, 0)], defending=True) == {}


def test_a_leader_of_a_hundred_gives_more_than_one_of_fifty():
    fifty, hundred = (quick_battle.morale([troops(HEAVY, 20), chief(k)]) for k in (LEADER, 162))
    assert hundred[HEAVY, False] == fifty[HEAVY, False] + 1


def test_each_captain_leads_his_share_of_every_type():
    men = [troops(HEAVY, 20), troops(ARCHER, 20), troops(22, 20)]                       # three squads are one too many for a leader of fifty
    alone, two = (quick_battle.morale([*men, chief(LEADER, n)])[HEAVY, False] for n in (1, 2))
    assert alone == two == quick_battle.morale([*men[:2], chief(LEADER)])[HEAVY, False] - 1


def test_a_garrison_of_many_types_under_one_chief_is_timid():
    kinds = [troops(k, 10) for k in (HEAVY, ARCHER, LIGHT, 22)]
    one, two = (quick_battle.morale([*kinds, chief(LEADER, n)], defending=True)[HEAVY, False] for n in (1, 2))
    assert one == two - 2


def test_a_captain_lives_by_his_body_and_his_soldiers():
    herse, chief_on_wolf, bare, foes = 437, 283, 148, [troops(HEAVY, 30), chief(LEADER, 2)]
    edge = {who: outlook([troops(HEAVY, 25), chief(who)], foes).edge for who in (herse, chief_on_wolf, bare)}
    assert edge[herse] > edge[chief_on_wolf] > edge[bare]
    assert outlook([troops(HEAVY, 25), chief(bare, 3)], foes).edge > edge[bare]          # one of three is likelier to be left

    def still_leads(soldiers: int) -> float:
        us, them = (quick_battle._squads(side, quick_battle.GROUND) for side in ([troops(HEAVY, soldiers), chief(bare)], [troops(HEAVY, 20)]))
        for now in range(12):
            quick_battle._round(now, them, us, TUNING, TUNING.gap, {})
        return -us[1].wounds - us[1].deaths
    assert still_leads(60) > still_leads(5)                                              # fewer blows fall on one among many


def test_what_a_wound_does_to_a_commander():
    captain = quick_battle._squads([chief(LEADER)], quick_battle.GROUND)[0]
    quick_battle._nerve(captain, False)
    assert captain.men == 1
    captain.wounds, captain.harm = 1.0, 3.0
    quick_battle._nerve(captain, False)
    light = captain.men
    captain.harm = 9.0
    quick_battle._nerve(captain, False)
    assert 0 < captain.men < light < 1
    captain.deaths = 2.0
    quick_battle._nerve(captain, False)
    assert captain.men < 0.15


def test_who_is_still_on_the_way_does_not_crowd_those_who_strike(monkeypatch):
    crowds, real = [], quick_battle._strikers
    monkeypatch.setattr(quick_battle, "_strikers", lambda us, them: crowds.append(sum(s.kind == 30 for s in us)) or real(us, them))
    quick_battle.play([troops(22, 5, x=30), troops(30, 60), chief(34)], [troops(40, 60), chief(34)])
    assert crowds[1] == 0 and max(crowds[1::2]) == 1            # ours is every second one: the militia joins the crowd only once it is near


def test_rider_and_mount_are_two_lives():
    rider = game_tables.kind(22)
    assert rider.rides and quick_battle._facts(22).health == rider.health + rider.rides.health


def test_flyers_who_arrive_at_once_are_a_crowd_too(monkeypatch):
    shares, real = [], quick_battle._strikers
    monkeypatch.setattr(quick_battle, "_strikers", lambda us, them: shares.append(real(us, them)) or shares[-1])
    assert game_tables.kind(2667).flies
    quick_battle.play([troops(2667, 60), chief(34)], [troops(40, 40), chief(34)])
    x, y, z = quick_battle.CROWDED
    assert shares[3] == pytest.approx(x * 60 ** y * 41 ** z, rel=0.1)       # ours in the second round, when they land


def test_some_squads_run_before_the_average_has_lost_enough():
    def stays(courage: float, lost: float) -> float:
        squad = quick_battle._Squad(troops(HEAVY, 30), courage)
        quick_battle._spirits([squad], False, {id(squad): lost * squad.whole}, TUNING)
        return squad.stay
    assert quick_battle._bears(10) == 0.25 and quick_battle._bears(6) == 0.1 and quick_battle._bears(16) == 0.4
    assert stays(10, 0.02) > 0.99 > stays(10, 0.15) > stays(10, 0.3)
    assert stays(8, 0.15) < stays(10, 0.15) < stays(12, 0.15)
