"""Each sort of soldier gets the part it is good at."""
from dataclasses import replace
from types import SimpleNamespace

import pytest

from pforge.players import codes, gamedata, lineup, matchup

try:
    gamedata.kind(18)
except Exception:                                                                                   # noqa: BLE001
    pytest.skip("needs Dominions 6", allow_module_level=True)

HEAVY, ARCHER, KNIGHT, FLYER, FLYING_ARCHER, MAMMOTH, MINOTAUR = 40, 17, 22, 131, 128, 419, 234


@pytest.mark.parametrize("kind, part", [(HEAVY, "line"), (ARCHER, "shoot"), (KNIGHT, "ride"), (FLYER, "fly"),
                                        (FLYING_ARCHER, "shoot"), (MAMMOTH, "trample"), (MINOTAUR, "trample")])
def test_everybody_plays_the_part_they_are_good_at(kind, part):
    assert lineup.role(kind) == part


def test_every_part_has_orders_that_the_game_knows():
    assert len(lineup.ORDERS) <= 5                      # a commander has five squads
    for o in lineup.ORDERS.values():
        assert o.order in codes.BATTLE and o.target in codes.TARGETS and o.formation in codes.FORMATIONS


def test_a_handful_joins_the_line_unless_there_is_none():
    men = lambda kind, n: [SimpleNamespace(kind=kind) for _ in range(n)]          # noqa: E731
    mixed = lineup.squads(men(HEAVY, 20) + men(FLYER, 3) + men(MAMMOTH, 2))
    assert [len(mixed[p]) for p in ("line", "fly", "trample")] == [23, 0, 2]
    assert len(lineup.squads(men(FLYER, 3))["fly"]) == 3


def test_a_mammoth_walks_over_smaller_soldiers_only():
    mammoth = gamedata.kind(MAMMOTH).value(gamedata.MOUNT)
    plain = replace(matchup.WEIGHTS, trample=0)
    assert matchup.deals(mammoth, HEAVY) > matchup.deals(mammoth, HEAVY, plain)
    assert matchup.deals(mammoth, mammoth) == matchup.deals(mammoth, mammoth, plain)


def test_flyers_who_go_for_the_leaders_count_for_more():
    assert lineup.counts(FLYER) > 1 == lineup.counts(HEAVY) == lineup.counts(FLYING_ARCHER)
