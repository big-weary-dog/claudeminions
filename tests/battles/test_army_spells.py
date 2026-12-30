import pytest

from claudeminions.battles.army_spells import MOST, SPELLS, worth
from claudeminions.dominions import game_tables

WHOLE_FIELD = ("Howl", "Curse of Stones")


def test_the_spells_are_the_games_own():
    assert set(SPELLS) <= {s.name for s in game_tables.spells()}


@pytest.mark.parametrize("spell, mages, gold, share", [("Fog Warriors", 4, 12000, 0.22), ("Howl", 1, 4000, 0.18), ("Marble Warriors", 8, 12000, 0.11),
                                                       ("Summon Earth Elemental", 2, 1000, 0.47)])
def test_it_gives_the_shares_that_were_measured(spell, mages, gold, share):
    assert worth(spell, mages, gold).share == pytest.approx(share, abs=0.01)


@pytest.mark.parametrize("spell", SPELLS)
def test_more_mages_never_hurt_and_a_larger_army_gains_a_smaller_share(spell):
    shares = [worth(spell, n, 4000).share for n in (0, 1, 2, 4, 8)]
    assert shares == sorted(shares) and shares[0] == 0 and (shares[1] == shares[4]) == (spell in WHOLE_FIELD)
    assert worth(spell, 2, 1000).share > worth(spell, 2, 12000).share
    assert worth(spell, 2, 4000).low < shares[2] < worth(spell, 2, 4000).high


def test_beyond_what_was_tried_the_nearest_counts():
    assert worth("Howl", 1, 100) == worth("Howl", 1, 1000) and worth("Fog Warriors", 30, 50000) == worth("Fog Warriors", 8, 12000)
    assert worth("Summon Earth Elemental", 8, 1000).share == MOST
    with pytest.raises(KeyError):
        worth("Rigor Mortis", 1, 1000)
