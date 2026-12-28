"""Fliers sent at the commanders go in several squads."""
from types import SimpleNamespace

import pytest

from claudeminions.bot.decisions import formations
from claudeminions.bot.decisions.temperament import STEWARD, tuned
from claudeminions.dominions import game_tables, plain_orders

try:
    game_tables.kind(18)
except Exception:                                                                                   # noqa: BLE001
    pytest.skip("needs Dominions 6", allow_module_level=True)

HEAVY, ARCHER, FLYER, MAMMOTH, CREW = 40, 17, 131, 419, 4015
LEADS = {n: next(k for k in range(1, 3000) if game_tables.kind(k).leads == n) for n in (50, 100, 150)}


BARBARIAN, CHIEF = 139, 141


def month(army, leads=100, foes=()):
    units = [SimpleNamespace(kind=k, number=i, rider=0) for i, k in enumerate(k for k, n in army.items() for _ in range(n))]
    beasts = [u.number for u in units if u.kind == MAMMOTH]
    units += [SimpleNamespace(kind=CREW, number=1000 + i, rider=n) for i, n in enumerate(beasts * 2)]
    c = SimpleNamespace(number=7, unit=SimpleNamespace(kind=LEADS[leads]))
    m = SimpleNamespace(f=SimpleNamespace(army=lambda who: units), temper=tuned(STEWARD, {}),
                        view=SimpleNamespace(averages={}, counted={}, reports={9: SimpleNamespace(scouted=SimpleNamespace(kinds=foes, units=40))}),
                        dials=SimpleNamespace(shape="line"), dice=SimpleNamespace(choice=lambda lot: lot[0]))
    return m, c


def stand(army, leads=100, foes=(HEAVY,)):
    m, c = month(army, leads, foes)
    groups, *plans, _ = formations.FORMATION(m, c, 9)
    return groups["groups"], plans


def together(army, leads=100):
    """With the fliers in one squad, as against those whose commander stands in front."""
    return stand(army, leads, (BARBARIAN, CHIEF))


def fliers(plans):
    return [p for p in plans if p["target"] == "commanders"]


@pytest.mark.parametrize("army, leads, squads", [
    ({FLYER: 40}, 100, 3), ({FLYER: 40}, 50, 2), ({FLYER: 12}, 100, 2), ({FLYER: 8}, 100, 1),
    ({FLYER: 40, HEAVY: 20}, 100, 2), ({FLYER: 40, HEAVY: 20}, 50, 1), ({FLYER: 40, HEAVY: 20, ARCHER: 10}, 100, 1),
    ({FLYER: 40, HEAVY: 20, ARCHER: 10}, 150, 2), ({FLYER: 28, MAMMOTH: 3}, 100, 2)])
def test_fliers_take_only_places_that_are_left(army, leads, squads):
    groups, plans = stand(army, leads)
    _, before = together(army, leads)
    assert len(fliers(plans)) == squads and len({p["squad"] for p in plans}) == len(plans)
    assert [p for p in plans if p not in fliers(plans)] == [p for p in before if p not in fliers(before)]
    assert {(p["order"], p["x"], p["formation"]) for p in fliers(plans)} == {(p["order"], p["x"], p["formation"]) for p in fliers(before)}
    assert groups[str(FLYER)] == ([p["squad"] for p in fliers(plans)] if squads > 1 else fliers(plans)[0]["squad"])


@pytest.mark.parametrize("army", [{HEAVY: 40, ARCHER: 20}, {MAMMOTH: 6}, {MAMMOTH: 6, HEAVY: 20}, {HEAVY: 40, FLYER: 7}])
def test_nobody_else_is_divided(army):
    assert stand(army) == together(army)


def test_fliers_stay_together_where_the_commander_stands_in_front():
    groups, plans = together({FLYER: 40})
    assert len(fliers(plans)) == len(plans) == 1 and groups == {str(FLYER): plans[0]["squad"]}
    assert len(fliers(stand({FLYER: 40}, foes=())[1])) == 3                                             # nobody has looked


@pytest.mark.parametrize("draw", [stand, together])
def test_the_crews_on_mammoths_are_no_archers(draw):
    groups, plans = draw({FLYER: 28, HEAVY: 12, MAMMOTH: 8})
    assert str(CREW) not in groups and not any(p["order"] == "fire" for p in plans)
    assert {x for s in groups.values() for x in (s if isinstance(s, list) else [s])} == {p["squad"] for p in plans}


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
