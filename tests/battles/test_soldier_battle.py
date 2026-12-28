"""Battles fought out soldier by soldier, and the search for a better way to stand. No game is started here."""
import heapq
import random
from dataclasses import replace

import pytest

from claudeminions.battles import arrange_army, matchups, soldier_battle, squad_morale
from claudeminions.battles.soldier_battle_men import BLOW, GAME, RULES, Dice, Man, Squad as Company, body
from claudeminions.battles.soldier_battle_rules import CHARGE, LOOSED, TOLD, Field, _meets_mount
from claudeminions.battles.staged_battles import Squad
from claudeminions.dominions import game_tables

try:
    game_tables.kind(18)
except Exception:                                                                                   # noqa: BLE001
    pytest.skip("needs Dominions 6", allow_module_level=True)

ARCHER, HEAVY, LEADER = 17, 38, 34
WILD, TAMER = 139, 296                 # a Barbarian, and one who keeps the undisciplined on a tight rein


def plans(theirs, times=300):
    dice = random.Random(3)
    return [soldier_battle.drawn_up([Squad(HEAVY, 5)], 1, theirs, [LEADER], RULES, [0], dice) for _ in range(times)]


def middle(places):
    return [sum(at[i] for at in places) / len(places) for i in (0, 1)]


def test_the_bigger_army_wins_and_loses_less():
    few, many = (soldier_battle.judge([Squad(HEAVY, n, "line", 5)], 1, {HEAVY: 20}, [LEADER], 20) for n in (10, 40))
    assert few.win < 0.3 and many.win > 0.7
    assert many.lost < few.lost


def test_the_same_seed_gives_the_same_answer():
    one, other = (soldier_battle.judge([Squad(HEAVY, 15)], 1, {HEAVY: 15}, [LEADER], 5, seed=4) for _ in range(2))
    assert one == other


def test_independents_stand_somewhere_else_in_every_battle_but_we_do_not():
    drawn = plans({HEAVY: 1, ARCHER: 1})
    assert len({tuple(p[0][1]) for p in drawn}) == 1
    for kind, x in ((HEAVY, soldier_battle.RIGHT), (ARCHER, soldier_battle.RIGHT + soldier_battle.BACK)):
        spots = [middle(at) for p in drawn for (who, *_), at in p if who is body(kind) and _[0] == 1]
        assert min(s[0] for s in spots) < x - 7 and max(s[0] for s in spots) > x + 7
        assert min(s[1] for s in spots) < 18 and max(s[1] for s in spots) > 32
        assert all(abs(s[0] - x) <= soldier_battle.ASTRAY + 1 for s in spots)


def test_their_commander_starts_in_the_middle():
    for plan in plans({HEAVY: 3}, 20):
        (at,), = [places for (_, side, _, _, chief, *_), places in plan if side and chief]
        assert max(abs(at[0] - soldier_battle.RIGHT), abs(at[1] - 25)) <= 1


def test_fliers_come_down_around_the_one_they_set_out_for():
    flier = next(k.number for k in map(game_tables.kind, range(1, 3000)) if k.flies and k.size == 3 and not k.rides)
    plan = [((body(flier), 0, "fly and attack", "commanders", False, 0, True), [(10 + i, 10) for i in range(8)]),
            ((body(LEADER), 1, "stay behind troops", "closest", True, 0, False), [(76, 25)])]
    field = Field(plan, Dice(1), RULES)
    foe = field.squads[1].men[0]
    for man in field.squads[0].men:
        field._land(man, foe)
        assert max(abs(man.x - foe.x), abs(man.y - foe.y)) == 1


def test_a_few_lose_heart_as_soon_as_one_is_hurt_and_many_do_not():
    squad = Company(body(HEAVY), 0, "attack", "closest", False, 0, False)
    squad.many, squad.hurt = 20, 1
    assert squad.tested(1) and not squad.tested(20)
    squad.fell = 10
    assert squad.tested(10)


def test_a_mixed_squad_has_the_mean_courage_of_those_still_there():
    brave = next(k.number for k in map(game_tables.kind, range(1, 3000)) if k.morale == 14 and not k.rides and "undisciplined" not in k.abilities)
    timid = next(k.number for k in map(game_tables.kind, range(1, 3000)) if k.morale == 8 and not k.rides and "undisciplined" not in k.abilities)
    ours = [Squad(brave, 5, "line"), Squad(timid, 10, "line")]
    dice = Dice(1)
    apart, one = (Field(soldier_battle.drawn_up(ours, 1, {HEAVY: 5}, [LEADER], GAME, [0, 0], dice.random, joined), dice, GAME).squads for joined in (None, [7, 7]))
    assert [len(s.men) for s in apart if s.side == 0] == [5, 10, 1] and [len(s.men) for s in one if s.side == 0] == [15, 1]
    squad, = (s for s in one if s.side == 0 and not s.chief)
    both = squad_morale.morale({brave: 5, timid: 10}, LEADER, ground=soldier_battle.OUR_GROUND)
    assert squad.many == 15 and squad.average(squad.men) == both
    assert squad.average([m for m in squad.men if m.body is body(brave)]) == both + 4


def test_only_the_first_blow_of_a_lance_does_more():
    rider = next(k for k in map(game_tables.kind, range(1, 3000)) if k.rides and any(a.charges and a.once for a in k.arsenal))
    field = Field([((body(k), side, "attack", "closest", False, 0, False), [(10 + side, 10)])
                   for side, k in enumerate((rider.number, HEAVY))],
                  Dice(1), RULES)
    seen, (man, foe) = [], (s.men[0] for s in field.squads)
    field._cut = lambda foe, j, other, arm, shield, more=0, by=None: seen.append(more)
    for _ in range(40):
        man.fresh = True
        field._strike(man, foe)
    assert CHARGE[1] in seen
    seen.clear()
    for _ in range(40):
        field._strike(man, foe)
    assert seen and not any(seen)


def duel(one, other, rules=GAME):
    """Two who stand side by side."""
    plan = [((body(k), side, "attack", "closest", False, 0, False), [(10 + side, 10)]) for side, k in enumerate((one, other))]
    field = Field(plan, Dice(1), rules)
    return field, *(s.men[0] for s in field.squads)


def test_a_blow_meets_only_what_is_within_reach():
    giant, man = body(437).halves[0], body(HEAVY).halves[0]
    field, *_ = duel(HEAVY, 437)
    assert giant.size == 6 and {field._place(3 + 1, 3, giant) for _ in range(300)} == {2, 3}       # a mace: the arms and legs
    assert {field._place(3 + 3, 3, giant) for _ in range(300)} == {0, 1, 2, 3}
    met = [field._place(9, 6, man) for _ in range(4000)]
    assert abs(met.count(0) / 4000 - 0.2) < 0.03 and abs(met.count(3) / 4000 - 0.1) < 0.03         # a giant strikes down at men


def test_no_blow_at_a_limb_takes_more_than_half_of_the_health(monkeypatch):
    field, _, foe = duel(HEAVY, HEAVY)
    whole, half = foe.health[0], foe.body.halves[0]
    club = replace(half.arms[0], damage=200)
    monkeypatch.setattr(field, "_place", lambda *a: 3)
    field._cut(foe, 0, half, club, False)
    assert foe.health[0] == whole - whole // 2
    assert foe.up
    monkeypatch.setattr(field, "_place", lambda *a: 1)
    field._cut(foe, 0, half, club, False)
    assert not foe.up


def test_a_hard_blow_breaks_a_shield():
    field, _, foe = duel(HEAVY, 40)
    half = foe.body.halves[0]
    field._cut(foe, 0, half, replace(half.arms[0], damage=0), True)
    assert half.guard == 16 and foe.shield == 1
    field._cut(foe, 0, half, replace(half.arms[0], damage=200), True)
    assert foe.shield == 0.5


def test_the_longer_the_weapon_the_more_often_it_meets_the_rider():
    knight, man = body(19), body(HEAVY).halves[0]
    arm = man.arms[0]
    odds = [_meets_mount(knight, man, replace(arm, length=n)) for n in range(6)]
    assert odds == sorted(odds, reverse=True) and odds[0] == 1 and odds[-1] == pytest.approx(0.1)


def test_with_half_of_the_army_gone_every_squad_is_tested():
    def run(half):
        left = 0
        for seed in range(60):
            plan = [((body(HEAVY), 0, "attack", "closest", False, -4, False), [(10, y) for y in range(10)])]
            field = Field(plan, Dice(seed), GAME)
            field._nerves(0, half)
            left += not field.squads[0].men[0].up
        return left
    assert run(False) == 0 < run(True) < 60


def test_a_soldier_killed_while_warded_off_does_not_strike_on():
    field, man, foe = duel(HEAVY, HEAVY)
    man.health[0], struck = 1, []
    field._held_off = lambda man, *_: field._wound(man, 0, 1) or True
    field._cut = lambda *a, **k: struck.append(1)
    field._strike(man, foe)
    assert not man.up and not struck


def test_whoever_of_two_equal_mates_is_warded_off_takes_the_wound_himself():
    beast = next(k.number for k in map(game_tables.kind, range(1, 3000)) if len(k.crew) > 1)
    field, man, foe = duel(beast, HEAVY)
    last = len(man.body.halves) - 1
    assert man.body.halves[last] is man.body.halves[last - 1]
    man.health[last - 1] = 0                                    # his mate is dead already
    whole, half, short = man.health[last], body(HEAVY).halves[0], replace(body(HEAVY).halves[0].arms[0], length=0)
    pike = half._replace(attack=0, arms=(replace(short, length=1, damage=99, attack=man.body.halves[last].nimble + 4),))
    man.body, field.dice.gap = man.body._replace(morale=29), lambda: 0      # it hits, he is not afraid, and it goes through his armour
    dropped = field._held_off(man, last, short, foe, pike)
    assert man.health[last - 1] == 0 and man.health[last] == whole - 1 and not dropped


def test_our_leaders_can_be_named_by_type():
    def nerves(leaders):
        plan = soldier_battle.drawn_up([Squad(HEAVY, 5)], leaders, {HEAVY: 5}, [LEADER], GAME, [0], random.Random(1))
        ours = [who for who, _ in plan if who[1] == 0]
        return [who[0] for who in ours if who[4]], next(who[5] for who in ours if not who[4])
    good = max(range(1, 200), key=lambda k: squad_morale.led(k))
    (plain, usual), (named, same), (better, braver) = nerves(1), nerves([soldier_battle.CAPTAIN]), nerves([good])
    assert plain == named == [body(soldier_battle.CAPTAIN)] and usual == same
    assert better == [body(good)] and braver - usual == squad_morale.led(good) - squad_morale.led(soldier_battle.CAPTAIN) > 0
    assert soldier_battle.judge([Squad(HEAVY, 5)], [good, good], {HEAVY: 5}, [LEADER], 2).rounds > 0


def test_harassment_wears_off():
    man = Man(Company(body(HEAVY), 0, "attack", "closest", False, 0, False), (1, 1))
    field = Field([((body(HEAVY), 0, "attack", "closest", False, 0, False), [(1, 1)])], Dice(1), RULES)
    man.pressed[0] = 4
    field.now = BLOW
    assert field._pressed(man, 0) == 4 * RULES.easing


def test_a_changed_way_keeps_everybody_and_asks_no_more_of_the_commanders_than_they_can():
    men, dice = {HEAVY: 20, ARCHER: 15}, random.Random(2)
    way = arrange_army.usual(men)
    for _ in range(300):
        way = arrange_army._changed(way, 1, False, dice)
        assert {k: sum(s.count for s in way if s.kind == k) for k in men} == men
        assert len(way) <= arrange_army.MOST
        assert all(matchups.shoots(s.kind) for s in way if s.order.startswith("fire"))


def test_the_search_judges_both_ways_afresh(monkeypatch):
    monkeypatch.setattr(arrange_army, "ROUNDS", 1)
    monkeypatch.setattr(arrange_army, "TRIED", 4)
    monkeypatch.setattr(arrange_army, "PROOF", 30)
    found = arrange_army.search({HEAVY: 8}, 1, {HEAVY: 8}, [LEADER])
    assert found.usual.squads == arrange_army.usual({HEAVY: 8})
    assert found.best.battles == found.usual.battles == 30
    assert found.best.worth >= found.usual.worth


def test_javelins_fly_on_the_order_to_fire_and_late_from_those_who_held_but_never_on_the_attack():
    thrower = next(k.number for k in map(game_tables.kind, range(1, 3000)) if 0 < sum(a.shots for a in k.arsenal if a.far) <= 3 and not k.rides)

    def thrown(order, ours, theirs, rules=GAME):
        field = Field([((body(thrower), 0, order, "closest", False, 0, False), [(ours, 20 + i) for i in range(10)]),
                       ((body(HEAVY), 1, "hold and attack", "closest", False, 0, False), [(theirs, 20 + i) for i in range(10)]),
                       *(((body(LEADER), side, "stay behind troops", "closest", True, 0, False), [(3 + 73 * side, 45)]) for side in (0, 1))],
                      Dice(1), rules)
        shots = []
        field._shoot, field._strike = lambda *a: shots.append(field.now), lambda *a: None
        field.run()
        return shots

    assert not thrown("attack", 40, 48) and not thrown("attack", 5, 75)
    assert min(thrown("fire", 40, 48)) < BLOW
    assert not thrown("hold and attack", 40, 48)                    # met before they may
    assert min(thrown("hold and attack", 5, 75)) >= LOOSED
    assert thrown("attack", 40, 48, RULES)                          # as the forecasts were fitted


def test_who_picks_his_own_mark_shoots_at_the_nearest_of_all():
    plan = [((body(ARCHER), 0, "fire", "closest", False, 0, False), [(40, 25)]),
            ((body(HEAVY), 1, "attack", "closest", False, 0, False), [(60, 25)]),
            ((body(LEADER), 1, "attack", "closest", False, 0, False), [(50, 25), (70, 25)])]
    for rules in (RULES, replace(GAME, own=True)):
        field = Field(plan, Dice(1), rules)
        archer, far, near = (s.men[0] for s in field.squads)
        field.squads[0].aim, shots = far, []
        field._shoot = lambda precision, bow, foe, away: shots.append(foe)
        field._act(archer)
        assert shots == [near if rules.own else far]


def shot_at(rules, walks):
    """An archer shoots at somebody ten squares off, who has *walks* squares behind him before the missile is down."""
    plan = [((body(ARCHER), 0, "fire", "closest", False, 0, False), [(40, 25)]),
            ((body(HEAVY), 1, "attack", "closest", False, 0, False), [(50, 25)])]
    field = Field(plan, Dice(1), rules)
    archer, mark = (s.men[0] for s in field.squads)
    field.queue, struck = [], []
    field._cut = lambda foe, *_, **__: struck.append(foe)
    for _ in range(200):
        field._put(mark, (50, 25))
        field._shoot(30, archer.body.bows[0], mark, 10)         # with such an eye nothing strays
        field._put(mark, (50 - walks, 25))
        while field.queue:
            field.now, _, volley = heapq.heappop(field.queue)
            field._fall(*volley)
    return len(struck), field.now


def test_a_missile_comes_down_later_where_the_mark_stood_when_it_was_shot():
    assert shot_at(GAME, walks=0)[0] > 100 and shot_at(GAME, walks=2)[0] == 0
    assert shot_at(GAME, walks=0)[1] == 200 * BLOW // 4         # the bow reaches far: a quarter of a round each
    assert shot_at(RULES, walks=2) == (shot_at(RULES, walks=0)[0], 0) and shot_at(RULES, walks=2)[0] > 100


def test_a_missile_strays_no_further_than_the_manual_says():
    field = Field([((body(ARCHER), 0, "fire", "closest", False, 0, False), [(40, 25)])], Dice(1), GAME)
    strayed = [field._astray(4) for _ in range(4000)]
    assert -4 <= min(strayed) < -3 and 3 < max(strayed) <= 4
    assert 1.5 < (sum(s * s for s in strayed) / len(strayed)) ** 0.5 < 1.75      # two dice: 4 / sqrt(6)


def test_those_told_to_hold_stand_for_two_rounds_but_the_undisciplined_go_at_once():
    def seen(kind, leader, until):
        plan = soldier_battle.drawn_up([Squad(kind, 5, order="hold and attack")], [leader], {HEAVY: 5}, [LEADER], GAME, [0], random.Random(1))
        field = Field(plan, Dice(1), GAME)
        start = [m.x for m in field.squads[0].men]
        while field.queue[0][0] < until:
            field.now, _, man = heapq.heappop(field.queue)
            field.count += 1
            heapq.heappush(field.queue, (field.now + int(field._act(man)), field.count, man))
        return field, [m.x - x for m, x in zip(field.squads[0].men, start)]

    assert body(WILD).rough and not body(HEAVY).rough
    assert not any(seen(HEAVY, LEADER, 2 * BLOW)[1]) and all(seen(HEAVY, LEADER, 3 * BLOW)[1])
    field, gone = seen(WILD, LEADER, BLOW)
    assert min(gone) > 3 and field.squads[0].order == "attack"
    assert not any(seen(WILD, TAMER, 2 * BLOW)[1])                  # on a tight rein they hold like the others


def test_one_undisciplined_soldier_takes_the_orders_from_his_whole_squad_except_to_fire():
    def order(kinds, given, joined):
        ours = [Squad(k, 5, "line", order=given) for k in kinds]
        plan = soldier_battle.drawn_up(ours, [LEADER], {HEAVY: 5}, [LEADER], GAME, [0] * len(ours), random.Random(1), joined)
        return [s[2] for s, _ in plan[:len(ours)]]

    assert order([HEAVY, WILD], "hold and attack", [0, 0]) == ["attack", "attack"]
    assert order([HEAVY, WILD], "hold and attack", [0, 1]) == ["hold and attack", "attack"]
    for given in ("fire", "fire and keep distance"):
        assert order([WILD], given, [0]) == [given]


def test_a_whole_squad_goes_for_the_enemy_closest_to_its_first_soldier():
    squads = [((body(HEAVY), side, "attack", "closest", False, 0, False, None), places)
              for side, places in ((0, [(20, 10), (20, 30)]), (1, [(24, 10), (24, 30)]))]
    for herd in (True, False):
        field = Field(squads, Dice(1), replace(GAME, herd=herd))
        first, last = field.squads[0].men
        near, far = field.squads[1].men
        assert field._goal(first) is near
        if herd:
            assert field._goal(last) is near
            first.up, field.now = False, field.now + TOLD           # the next one is the first now
            assert field._goal(last) is far


def test_the_usual_rules_keep_every_type_in_its_own_squad():
    ours = [Squad(HEAVY, 10, "line"), Squad(ARCHER, 10, "line")]
    usual, joined = (soldier_battle.judge(ours, 1, {HEAVY: 15}, [LEADER], 5, joined=j) for j in (None, [0, 0]))
    assert usual == joined


def test_who_dies_by_an_arrow_of_his_own_crew_does_nothing_more(monkeypatch):
    chariot = next(n for n in range(1, 3000) if body(n).crew and body(n).tramples)
    plan = [((body(chariot), 0, "attack", "commanders", False, 0, False), [(40, 25)]),
            ((body(HEAVY), 1, "attack", "closest", False, 0, False), [(41, 25)]),
            ((body(LEADER), 1, "stay behind troops", "closest", True, 0, False), [(50, 25)])]
    field = Field(plan, Dice(1), RULES)
    man, beside = field.squads[0].men[0], field.squads[1].men[0]
    man.health = [0, man.health[1], *[0] * (len(man.health) - 3), 1]                    # the last of the crew is left
    monkeypatch.setattr(field, "_shoot", lambda *_: field._wound(man, len(man.health) - 1, 5))      # it aims far away, and the arrow falls here
    field._act(man)
    assert not man.up and (40, 25) not in field.grid
    assert beside.health == [h.health for h in body(HEAVY).halves] and (beside.x, beside.y) == (41, 25)
