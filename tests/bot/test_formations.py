"""Fliers sent at the commanders can go in several squads, and the odds can count that."""
from collections import Counter
from types import SimpleNamespace

import pytest

from claudeminions.battles import quick_battle
from claudeminions.battles.battle_forecast import TAUGHT
from claudeminions.bot.decisions import formations, win_chances
from claudeminions.bot.decisions.temperament import STEWARD, tuned
from claudeminions.dominions import game_tables, plain_orders

try:
    game_tables.kind(18)
except Exception:                                                                                   # noqa: BLE001
    pytest.skip("needs Dominions 6", allow_module_level=True)

HEAVY, JAVELIN, ARCHER, FLYER, MAMMOTH, CREW = 40, 29, 17, 131, 419, 4015
BARBARIAN, TRIBESMAN, MILITIA = 139, 1600, 30
LEADS = {n: next(k for k in range(1, 3000) if game_tables.kind(k).leads == n) for n in (50, 100, 150)}


def month(army, leads=100, **parts):
    units = [SimpleNamespace(kind=k, number=i, rider=0) for i, k in enumerate(k for k, n in army.items() for _ in range(n))]
    beasts = [u.number for u in units if u.kind == MAMMOTH]
    units += [SimpleNamespace(kind=CREW, number=1000 + i, rider=n) for i, n in enumerate(beasts * 2)]
    c = SimpleNamespace(number=7, unit=SimpleNamespace(kind=LEADS[leads]))
    m = SimpleNamespace(f=SimpleNamespace(army=lambda who: units), view=SimpleNamespace(holders={}), temper=tuned(STEWARD, parts),
                        dials=SimpleNamespace(shape="line"), dice=SimpleNamespace(choice=lambda lot: lot[0]))
    return m, c


def stand(army, leads=100, version="shared"):
    m, c = month(army, leads, formation=version)
    groups, *plans, _ = formations.FORMATION(m, c)
    return groups["groups"], plans


def fliers(plans):
    return [p for p in plans if p["target"] == "commanders"]


@pytest.mark.parametrize("army, leads, squads", [
    ({FLYER: 40}, 100, 3), ({FLYER: 40}, 50, 2), ({FLYER: 12}, 100, 2), ({FLYER: 8}, 100, 1),
    ({FLYER: 40, HEAVY: 20}, 100, 2), ({FLYER: 40, HEAVY: 20}, 50, 1), ({FLYER: 40, HEAVY: 20, ARCHER: 10}, 100, 1),
    ({FLYER: 40, HEAVY: 20, ARCHER: 10}, 150, 2), ({FLYER: 28, MAMMOTH: 3}, 100, 2)])
def test_fliers_take_only_places_that_are_left(army, leads, squads):
    groups, plans = stand(army, leads)
    _, before = stand(army, leads, "sorted")
    assert len(fliers(plans)) == squads and len({p["squad"] for p in plans}) == len(plans)
    assert [p for p in plans if p not in fliers(plans)] == [p for p in before if p not in fliers(before)]
    assert {(p["order"], p["x"], p["formation"]) for p in fliers(plans)} == {(p["order"], p["x"], p["formation"]) for p in fliers(before)}
    assert groups[str(FLYER)] == ([p["squad"] for p in fliers(plans)] if squads > 1 else fliers(plans)[0]["squad"])


@pytest.mark.parametrize("army", [{HEAVY: 40, ARCHER: 20}, {MAMMOTH: 6}, {MAMMOTH: 6, HEAVY: 20}, {HEAVY: 40, FLYER: 7}])
def test_nobody_else_is_divided(army):
    assert stand(army) == stand(army, version="sorted")


@pytest.mark.parametrize("version", ["sorted", "shared"])
def test_the_crews_on_mammoths_are_no_archers(version):
    groups, plans = stand({FLYER: 28, HEAVY: 12, MAMMOTH: 8}, version=version)
    assert str(CREW) not in groups and not any(p["order"] == "fire" for p in plans)
    assert {x for s in groups.values() for x in (s if isinstance(s, list) else [s])} == {p["squad"] for p in plans}


def against(foe, army, leads=100, version="throwing", holder=0):
    m, c = month(army, leads, formation=version)
    m.view = SimpleNamespace(holders={9: holder}, averages={}, counted={}, reports={9: SimpleNamespace(scouted=SimpleNamespace(kinds=[foe], units=40))})
    groups, *plans, _ = formations.FORMATION(m, c, 9)
    return groups["groups"], {p["squad"]: p for p in plans}


@pytest.mark.parametrize("foe", [BARBARIAN, TRIBESMAN])
def test_javelin_men_throw_from_beside_the_line_while_it_attacks(foe):
    groups, plans = against(foe, {HEAVY: 20, JAVELIN: 10})
    line, thrown = plans[groups[str(HEAVY)]], plans[groups[str(JAVELIN)]]
    assert (line["order"], line["y"], line["formation"]) == ("attack", 0, "line")
    assert (thrown["order"], thrown["x"], thrown["formation"]) == ("fire", line["x"], "box") and thrown["y"] < 0
    assert against(foe, {HEAVY: 20, JAVELIN: 20}, 50)[1][1]["formation"] == "box"
    assert against(foe, {HEAVY: 10, JAVELIN: 20})[1][1]["formation"] == "line"


@pytest.mark.parametrize("change", [{"foe": MILITIA}, {"holder": 71}, {"army": {HEAVY: 20, JAVELIN: 4}}, {"army": {JAVELIN: 30}}, {"army": {HEAVY: 30}},
                                    {"army": {HEAVY: 20, JAVELIN: 10, ARCHER: 8}}, {"army": {HEAVY: 20, JAVELIN: 10, ARCHER: 4}, "leads": 50}])
def test_everybody_else_keeps_the_usual_orders(change):
    case = {"foe": BARBARIAN, "army": {HEAVY: 20, JAVELIN: 10}, **change}
    assert against(**case) == against(**case, version="sorted")


def test_a_list_of_squads_shares_soldiers_out_evenly_and_horses_go_along():
    unit = lambda n, kind, rider=0: SimpleNamespace(number=n, kind=kind, rider=rider)           # noqa: E731
    army = [*(unit(n, 1) for n in range(10, 17)), *(unit(n, 2) for n in range(20, 25)), *(unit(n + 100, 3, n) for n in range(10, 17)), unit(50, 4)]
    joined = {}
    f = SimpleNamespace(army=lambda c: army, join=lambda c, units, squad: joined.update({squad: units}), squads=lambda c: list(joined.values()))
    d = SimpleNamespace(f=f, who=lambda who: SimpleNamespace(name="She"))
    plain_orders._arrange(d, 7, {"1": [3, 0, 2], "2": [3, 0, 2], "4": 1})
    assert sorted(len([u for u in joined[s] if not u.rider]) for s in (3, 0, 2)) == [4, 4, 4] and [u.number for u in joined[1]] == [50]
    where = {u.number: s for s, units in joined.items() for u in units}
    assert len(where) == len(army) and all(where[n] == where[n + 100] for n in range(10, 17))
    joined.clear()
    plain_orders._arrange(d, 7, {"1": 2, "3": 4})                                                          # horses are not told to go elsewhere
    assert {s: {u.kind for u in units} for s, units in joined.items()} == {2: {1, 3}}
    for wrong in ([], [0, 5], "2", [True]):
        with pytest.raises(plain_orders.BadAction):
            plain_orders._arrange(d, 7, {"1": wrong})


def credit(army, leads=100, captains=1, holder=0, version="squads"):
    m, _ = month(army, leads, credit=version)
    m.view.holders[9] = holder
    us = SimpleNamespace(line=quick_battle.drawn(Counter(army), {LEADS[leads]: captains} if captains else {}))
    return win_chances.CREDIT(m, us, SimpleNamespace(land=9), TAUGHT.curve)


def test_the_odds_grow_with_the_squads_that_fliers_make():
    two, three = credit({FLYER: 40}, 50), credit({FLYER: 40})
    assert 1 < two < three
    p, q = (TAUGHT.curve.chance(x, men=40) for x in (0.8, 0.8 * three))
    assert q / (1 - q) == pytest.approx(p / (1 - p) * 2.718281828 ** win_chances.SQUADS[3])
    assert credit({FLYER: 40}, 50, captains=2) == three
    assert credit({FLYER: 25, ARCHER: 20}) == two and credit({FLYER: 25, ARCHER: 20}, 50) == 1        # the archers take a place


@pytest.mark.parametrize("army, captains, foe, holder, better", [
    ({HEAVY: 20, JAVELIN: 10}, 1, BARBARIAN, 0, True), ({HEAVY: 20, JAVELIN: 10}, 2, TRIBESMAN, 0, True), ({HEAVY: 20, JAVELIN: 8}, 2, BARBARIAN, 0, False),
    ({HEAVY: 20, JAVELIN: 10}, 1, MILITIA, 0, False), ({HEAVY: 20, JAVELIN: 10}, 1, BARBARIAN, 71, False), ({HEAVY: 30}, 1, BARBARIAN, 0, False),
    ({HEAVY: 20, JAVELIN: 10, ARCHER: 8}, 1, BARBARIAN, 0, False), ({HEAVY: 20, JAVELIN: 10}, 0, BARBARIAN, 0, False)])
def test_the_odds_grow_for_those_who_get_the_orders_to_throw(army, captains, foe, holder, better):
    m, _ = month(army, credit="javelins")
    m.view.holders[9] = holder
    us = SimpleNamespace(line=quick_battle.drawn(Counter(army), {LEADS[100]: captains} if captains else {}))
    more = win_chances.CREDIT(m, us, SimpleNamespace(land=9, share={foe: 1.0}), TAUGHT.curve)
    assert (1 < more < 1.2) if better else more == 1
    if captains == 1:
        assert better == (against(foe, army, holder=holder) != against(foe, army, holder=holder, version="sorted"))


@pytest.mark.parametrize("more", [{"army": {FLYER: 19}}, {"army": {FLYER: 19, ARCHER: 20}}, {"army": {FLYER: 40, HEAVY: 5}}, {"army": {MAMMOTH: 30}}, {"holder": 71}, {"captains": 0}, {"version": "none"}])
def test_nobody_else_gets_better_odds(more):
    assert credit(**{"army": {FLYER: 40}, **more}) == 1
