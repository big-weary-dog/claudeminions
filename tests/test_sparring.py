"""Random match-ups for the real game. None is fought here."""
import json
import random

import pytest

from pforge.lab import sparring
from pforge.players import gamedata, staged
from pforge.players.staged import Squad

try:
    gamedata.kind(18)
except Exception:                                                                                   # noqa: BLE001
    pytest.skip("needs Dominions 6", allow_module_level=True)


def test_nobody_gets_more_soldiers_than_the_commanders_can_lead():
    for bout in sparring.draw(random.Random(5), 300):
        for i in range(bout.leaders):
            led = bout.ours[i::bout.leaders]                # as staged.py shares them out
            assert sum(s.count for s in led) <= sparring.LEADS and len(led) <= staged.HEAD


def test_the_same_dice_draw_the_same_bouts():
    assert sparring.draw(random.Random(1), 20) == sparring.draw(random.Random(1), 20)


def test_a_book_tells_who_came_and_what_was_kept(tmp_path):
    name, squad = gamedata.kind(38).name, vars(Squad(38, 20))
    row = {"number": 3, "time": 0, "bout": {"ours": [squad], "leaders": 1, "theirs": [[17, 5]], "chiefs": [34]}, "won": True,
           "start": {"attacker": {name: 16}}, "fell": [[name, "attacker", 4], [name, "defender", 9]]}
    (tmp_path / "book.jsonl").write_text(json.dumps(row) + "\n")
    met, = sparring.read(tmp_path / "book.jsonl")
    assert met.won and met.kept == 0.75 and met.bout.ours[0].count == 16
