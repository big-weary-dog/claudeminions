"""What a soldier is like in a fight, and what buffs make of him."""
from __future__ import annotations

from claudeminions.battles import fighter as f
from claudeminions.dominions import game_tables


def test_a_soldier_is_read_as_the_tables_have_him():
    kind, one = game_tables.kind(40), f.fighter(40)
    body = one.bodies[0]
    assert (body.health, body.attack, body.defence, body.strength) == (kind.health, kind.attack, kind.nimble, kind.strength)
    assert [w.name for w in body.weapons] == [a.name for a in kind.arsenal if not a.far]
    assert one.fits == 3 and not one.mounted


def test_a_rider_and_his_horse_are_two_bodies():
    rider = f.fighter(20)
    assert rider.mounted and len(rider.bodies) == 2
    assert rider.size == rider.bodies[1].size


def test_who_changes_shape_when_he_falls():
    ulfhedin = f.fighter(1310)
    assert ulfhedin.second is not None
    assert ulfhedin.second == f.fighter(game_tables.kind(1310).abilities["secondshape"])


def test_buffs_leave_the_one_they_are_given_as_he_was():
    plain = f.fighter(40)
    better = f.living_again(f.regenerating(f.stronger(f.nimbler(plain, 4), 3), 0.1), 2)
    assert better.bodies[0].defence == plain.bodies[0].defence + 4
    assert better.bodies[0].weapons[0].damage == plain.bodies[0].weapons[0].damage + 3
    assert better.bodies[0].regrows == 0.1 and better.lives == 2
    assert plain == f.fighter(40) != better


def test_a_thicker_hide_adds_less_under_armour():
    bare, clad = (f.fighter(40).bodies[0]._replace(hide=0, worn=(w,) * 4) for w in (0, 20))
    more = [f.tougher(f.fighter(40)._replace(bodies=(b,)), 10).bodies[0].armour[1] - b.armour[1] for b in (bare, clad)]
    assert more == [10, 5]


def test_who_has_a_life_to_spare_has_one_from_the_tables():
    marked = next(k for k in (3675, 3677, 3685) if game_tables.kind(k).stands_up)
    assert f.fighter(marked).lives == 1 and f.fighter(40).lives == 0
