"""Marches through rows of garrisons. The tests marked `game` play one short game."""
import re
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest

from claudeminions.battles.staged_battles import Squad
from claudeminions.bot_lab import blessed_fights
from claudeminions.bot_lab.blessed_fights import MarchError, Party, march, rows
from claudeminions.dominions import game_tables, pretender

WORLD = Path(__file__).parents[2] / "out" / "bench" / "bench_a"
GOD = (606, pretender.Build(6, 0, 0, wakes=pretender.IMPRISONED))
WARDEN, CASTELLAN, MONK = 65, 54, 60

try:
    game_tables.kind(18)
except Exception:                                                                                   # noqa: BLE001
    pytest.skip("needs Dominions 6", allow_module_level=True)


def ground(width, height, wet=()):
    """A field of lands in rows and columns, each joined to those beside it."""
    at = {(x, y): y * width + x + 1 for y in range(height) for x in range(width)}
    links = {p: [at[q] for q in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)) if q in at] for (x, y), p in at.items()}
    return SimpleNamespace(terrain={p: 4 if p in wet else 0 for p in links}, links=links)


def test_rows_share_no_land_and_stay_dry():
    here = ground(6, 6, wet={8, 15})
    out = rows(here, 5, 4)
    assert len(out) == 5 and all(len(r) == 5 for r in out)
    assert max(Counter(p for r in out for p in r).values()) == 1
    assert not {8, 15} & {p for r in out for p in r}
    assert all(b in here.links[a] for r in out for a, b in zip(r, r[1:]))


def test_too_many_rows_are_refused():
    with pytest.raises(MarchError, match="room for"):
        rows(ground(3, 3), 4, 2)


def test_a_party_has_to_make_sense():
    men = (Squad(WARDEN, 10),)
    for wrong in (dict(squads=men), dict(captain=CASTELLAN), dict(priest=MONK), dict(squads=men, captain=MONK, priest=MONK),
                  dict(squads=men * 5, captain=CASTELLAN)):
        with pytest.raises(MarchError):
            Party(GOD, (33,), **wrong)
    assert Party(GOD, (33,)).gold == 0                                  # a god who walks alone


def test_a_priest_casts_the_best_blessing_he_can():
    party = Party(GOD, (33,), (Squad(WARDEN, 10),), CASTELLAN, MONK)
    assert party.steps == (blessed_fights.BLESSING,) * 5
    assert Party(GOD, (33,), party.squads, CASTELLAN, MONK, holy=3).steps == (blessed_fights.DIVINE_BLESSING,) * 5
    assert Party(GOD, (33,), party.squads, CASTELLAN, MONK, script=("hold",)).steps == ("hold",)
    assert party.gold == 10 * game_tables.gold(WARDEN) + game_tables.gold(CASTELLAN, True) + game_tables.gold(MONK, True)


def test_the_priest_of_a_garrison_does_not_count_as_ours():
    def cast(x, spell="200 (Blessing)"):
        return f"castspell: cnr356 spl{spell} vis0 x{x} y20 spldmg1"

    def hit(number):
        return f"  eff_ben 10 on Warden of Avalon (unr {number}, hp 17)"

    lines = [cast(78), "  eff_ben 10 on Militia (unr 9, hp 9)", cast(24, "220 (Divine Blessing)"), hit(1), hit(2), cast(24), hit(2), hit(3)]
    assert blessed_fights._reached(lines, {"Warden of Avalon"}) == (3, 2)
    assert blessed_fights._reached(lines[:2], {"Warden of Avalon"}) == (0, 0)


@pytest.mark.game
def test_a_blessed_army_goes_from_land_to_land():
    larger = pretender.Build(6, 0, 0, wakes=pretender.IMPRISONED, paths={"earth": 5, "nature": 4}, blessing=("Larger",))
    blessed = Party((606, larger), (119, 146), (Squad(WARDEN, 15, "box", 5, 0, "hold and attack"),), CASTELLAN, MONK, holy=3)
    plain = Party((3080, GOD[1]), (119, 146), (Squad(217, 30, "box", 5, 0),), 148)
    out = march(WORLD, {57: blessed, 61: plain}, lines=True)
    assert [x.won for x in out[57].lands] == [True, True] and out[57].fair
    first = out[57].lands[0]
    assert first.blessed == first.first == 15                           # a prophet reaches them all at once
    assert max(int(m[1]) for line in first.lines if (m := re.search(r"on Warden of Avalon \(unr \d+, hp (\d+)", line))) == 22      # 17 without it
    assert not any(x.blessed for x in out[61].lands)
