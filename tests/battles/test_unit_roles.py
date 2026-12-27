"""Each sort of soldier gets the part it is good at."""
from dataclasses import replace
from types import SimpleNamespace

import pytest

from claudeminions.battles import matchups, unit_roles
from claudeminions.dominions import game_tables, order_codes

try:
    game_tables.kind(18)
except Exception:                                                                                   # noqa: BLE001
    pytest.skip("needs Dominions 6", allow_module_level=True)

HEAVY, ARCHER, KNIGHT, FLYER, FLYING_ARCHER, MAMMOTH, MINOTAUR = 40, 17, 22, 131, 128, 419, 234


@pytest.mark.parametrize("kind, part", [(HEAVY, "line"), (ARCHER, "shoot"), (KNIGHT, "ride"), (FLYER, "fly"),
                                        (FLYING_ARCHER, "shoot"), (MAMMOTH, "trample"), (MINOTAUR, "trample")])
def test_everybody_plays_the_part_they_are_good_at(kind, part):
    assert unit_roles.role(kind) == part


def test_every_part_has_orders_that_the_game_knows():
    assert len(unit_roles.ORDERS) <= 5                      # a commander has five squads
    for o in unit_roles.ORDERS.values():
        assert o.order in order_codes.BATTLE and o.target in order_codes.TARGETS and o.formation in order_codes.FORMATIONS


def test_a_handful_joins_the_line_unless_there_is_none():
    men = lambda kind, n: [SimpleNamespace(kind=kind) for _ in range(n)]          # noqa: E731
    mixed = unit_roles.squads(men(HEAVY, 20) + men(FLYER, 3) + men(MAMMOTH, 2))
    assert [len(mixed[p]) for p in ("line", "fly", "trample")] == [23, 0, 2]
    assert len(unit_roles.squads(men(FLYER, 3))["fly"]) == 3


def test_a_mammoth_walks_over_smaller_soldiers_only():
    mammoth = game_tables.kind(MAMMOTH).value(game_tables.MOUNT)
    plain = replace(matchups.WEIGHTS, trample=0)
    assert matchups.deals(mammoth, HEAVY) > matchups.deals(mammoth, HEAVY, plain)
    assert matchups.deals(mammoth, mammoth) == matchups.deals(mammoth, mammoth, plain)


def test_flyers_who_go_for_the_leaders_count_for_more():
    assert unit_roles.counts(FLYER) > 1 == unit_roles.counts(HEAVY) == unit_roles.counts(FLYING_ARCHER)


@pytest.mark.parametrize("men, places, squads", [(40, 5, 3), (40, 2, 2), (40, 0, 1), (15, 3, 3), (14, 3, 2), (9, 3, 1), (0, 3, 1)])
def test_those_who_go_for_the_commanders_are_divided_as_far_as_there_are_men_and_places(men, places, squads):
    assert unit_roles.shares(men, places) == squads


def test_better_leaders_lead_more_squads():
    assert [unit_roles.easy(n) for n in (0, 10, 50, 100, 150, 200)] == [1, 1, 2, 3, 4, 5]
