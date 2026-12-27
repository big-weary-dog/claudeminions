"""Battles fought out soldier by soldier, and the search for a better way to stand. No game is started here."""
import random
from dataclasses import replace

import pytest

from claudeminions.battles import arrange_army, matchups, soldier_battle
from claudeminions.battles.soldier_battle_men import BLOW, GAME, RULES, Dice, Man, Squad as Company, body
from claudeminions.battles.soldier_battle_rules import CHARGE, LOOSED, Field
from claudeminions.battles.staged_battles import Squad
from claudeminions.dominions import game_tables

try:
    game_tables.kind(18)
except Exception:                                                                                   # noqa: BLE001
    pytest.skip("needs Dominions 6", allow_module_level=True)

ARCHER, HEAVY, LEADER = 17, 38, 34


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
    assert squad.many == 15 and squad.average(squad.men) == 10
    assert squad.average([m for m in squad.men if m.body is body(brave)]) == 14


def test_only_the_first_blow_of_a_lance_does_more():
    rider = next(k for k in map(game_tables.kind, range(1, 3000)) if k.rides and any(a.charges and a.once for a in k.arsenal))
    field = Field([((body(k), side, "attack", "closest", False, 0, False), [(10 + side, 10)])
                   for side, k in enumerate((rider.number, HEAVY))],
                  Dice(1), RULES)
    seen, (man, foe) = [], (s.men[0] for s in field.squads)
    field._cut = lambda foe, j, other, arm, shield, more=0: seen.append(more)
    for _ in range(40):
        man.fresh = True
        field._strike(man, foe)
    assert CHARGE[1] in seen
    seen.clear()
    for _ in range(40):
        field._strike(man, foe)
    assert seen and not any(seen)


def test_harassment_wears_off():
    man = Man(Company(body(HEAVY), 0, "attack", "closest", False, 0, False), (1, 1))
    field = Field([((body(HEAVY), 0, "attack", "closest", False, 0, False), [(1, 1)])], Dice(1), RULES)
    man.pressed = 4
    field.now = BLOW
    assert field._pressed(man) == 4 * RULES.easing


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
