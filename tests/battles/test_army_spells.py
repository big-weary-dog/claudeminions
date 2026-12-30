import re
from pathlib import Path

import pytest

from claudeminions.battles.army_spells import MAGES, MOST, SIZES, SPELLS, worth
from claudeminions.dominions import game_tables

WHOLE_FIELD = ("Howl", "Curse of Stones")


def test_the_spells_are_the_games_own():
    assert set(SPELLS) <= {s.name for s in game_tables.spells()}


def test_it_gives_the_shares_and_margins_that_are_written_down():
    text, spell, found = Path("docs/bot/findings.md").read_text("utf-8").split("## Mages in the open")[1], "", 0
    for name, mages, *cells in re.findall(r"^\| ([\w ]*?) ?\| (\d) \| (.+?) \| (.+?) \| (.+?) \|$", text, re.M):
        spell = name or spell
        for gold, cell in zip(SIZES, cells):
            if spell in SPELLS and (numbers := re.fullmatch(r"(\d+) \((-?\d+) to (\d+)\)", cell)):
                assert worth(spell, int(mages), gold) == pytest.approx([int(n) / 100 for n in numbers.groups()], abs=0.0051), (spell, mages, gold)
                found += 1
    assert found == 3 * (2 + 5 * len(MAGES) + 1) - 1                        # all but the one cell that says only "over"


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
