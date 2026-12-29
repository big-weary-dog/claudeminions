"""Who may stand in a land that nobody has looked at."""
import pytest

from claudeminions.bot.questions import unscouted_lands


def test_nobody_there_is_weaker_than_who_beat_us():
    usual, hard = unscouted_lands.foes(3, False, 1.12), unscouted_lands.foes(3, False, 1.12, beaten=600)
    assert len(usual) == len(unscouted_lands.garrisons())
    assert all(h.might >= max(u.might, 1800) for u, h in zip(usual, hard))
    assert all(sum(f.share.values()) == pytest.approx(1) for f in usual)
