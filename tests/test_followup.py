"""What scripts/followup.py says in the end. Its battles need the real game, its verdict does not."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import followup                                                             # noqa: E402


def land(after, went="nobody", taken=False):
    return {"after": after, "went": went, "taken": taken}


def test_without_a_leaderless_garrison_there_is_no_answer():
    said = followup.verdict([land("won", taken=True), land("led"), land("unseen")])
    assert "NO ANSWER" in said and "Leaderless 0" in said


def test_nobody_sent_is_no_failure_of_the_scouts():
    said = followup.verdict([land("leaderless"), land("led")])
    assert "sent somebody to 0" in said and "stays open" in said


def test_it_counts_who_was_sent_and_what_they_took():
    said = followup.verdict([land("leaderless", "a scout alone", True)] * 3 + [land("leaderless", "a scout alone")] + [land("leaderless", "others", True)]
                            + [land("leaderless"), land("led", "a scout alone"), land("won", taken=True)])
    assert "Leaderless 6, the bot sent somebody to 5, took 4. A scout alone: sent to 4, took 3." in said
    assert "none should: 1." in said and "ANSWER from 5 lands." in said


def test_one_land_in_six_is_a_control():
    assert [followup.staged(i)[1] for i in range(6)] == [followup.ROUNDS] * 5 + [followup.CONTROL]
