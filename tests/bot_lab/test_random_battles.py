"""Random match-ups for the real game. None is fought here."""
import json
import random

import pytest

from claudeminions.battles import staged_battles
from claudeminions.battles.staged_battles import Squad
from claudeminions.bot_lab import random_battles
from claudeminions.dominions import game_tables

try:
    game_tables.kind(18)
except Exception:                                                                                   # noqa: BLE001
    pytest.skip("needs Dominions 6", allow_module_level=True)


def test_nobody_gets_more_soldiers_than_the_commanders_can_lead():
    for bout in random_battles.draw(random.Random(5), 300):
        for i in range(bout.leaders):
            led = bout.ours[i::bout.leaders]                # as staged_battles.py shares them out
            assert sum(s.count for s in led) <= random_battles.LEADS and len(led) <= staged_battles.HEAD


def test_the_same_dice_draw_the_same_bouts():
    assert random_battles.draw(random.Random(1), 20) == random_battles.draw(random.Random(1), 20)


def test_a_book_tells_who_came_and_what_was_kept(tmp_path):
    name, squad = game_tables.kind(38).name, vars(Squad(38, 20))
    row = {"number": 3, "time": 0, "bout": {"ours": [squad], "leaders": 1, "theirs": [[17, 5]], "chiefs": [34]}, "won": True, "dominion": False,
           "start": {"attacker": {name: 16}}, "fell": [[name, "attacker", 4], [name, "defender", 9]]}
    (tmp_path / "book.jsonl").write_text(json.dumps(row) + "\n")
    met, = random_battles.read(tmp_path / "book.jsonl")
    assert met.won and not met.dominion and met.kept == 0.75 and met.bout.ours[0].count == 16
