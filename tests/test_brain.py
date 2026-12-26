"""The parts of a bot's brain can be told apart, chosen and swapped."""
from __future__ import annotations

import pytest

from pforge.players.brain import parts
from pforge.players.brain.temper import STEWARD, setting, tuned


def test_nothing_set_changes_nothing():
    assert tuned(STEWARD, {}) == STEWARD


def test_unknown_names_say_what_there_is():
    with pytest.raises(ValueError, match="nerve"):
        tuned(STEWARD, {"nonsense": 1})


def test_a_part_asks_the_version_of_the_temper(monkeypatch):
    monkeypatch.setattr(parts, "PARTS", dict(parts.PARTS))
    part = parts.Part("greeting", "what to say")
    part.version("kind")(lambda m, who: f"hello {who}")
    part.version("rude")(lambda m, who: f"off, {who}")
    monkeypatch.setattr("pforge.players.brain.temper.PARTS", parts.PARTS)

    class M:
        temper = STEWARD
    assert part(M, "you") == "hello you" and setting(M.temper, "greeting") == "kind"
    M.temper = tuned(STEWARD, {"greeting": "rude", "nerve": 2})
    assert part(M, "you") == "off, you" and setting(M.temper, "greeting") == "rude" and M.temper.nerve == 2
    with pytest.raises(ValueError, match="kind, rude"):
        tuned(STEWARD, {"greeting": "loud"})
    with pytest.raises(ValueError, match="already"):
        part.version("rude")(print)
