"""Whether an army that could win now goes, or waits for what the plan promises later."""
from types import SimpleNamespace

from claudeminions.bot.decisions import choose_attacks, wait_or_attack
from claudeminions.bot.decisions.temperament import STEWARD, tuned

A, B, LEVY = 0, 1, 2
HERE, NEXT, FAR = 11, 12, 13


def month(version="go"):
    return SimpleNamespace(dials=SimpleNamespace(sure=0.8), temper=tuned(STEWARD, {"waiting": version}))


def play(land, party, worth, months=0, win=0.9, then=()):
    return choose_attacks.Play(land, 1, frozenset(party), months, 2.0, worth, win, worth, then)


def told(*options, version="go"):
    return {(p.land, *sorted(p.party)) for p in choose_attacks.WAITING(month(version), sorted(options, key=lambda p: -p.total))}


def test_who_can_win_now_goes_although_waiting_promises_a_little_more():
    options = play(HERE, {A}, 100), play(NEXT, {A, LEVY}, 120, 1)
    assert told(*options, version="planned") == {(NEXT, A, LEVY)} and told(*options) == {(HERE, A)}


def test_it_waits_for_clearly_more():
    assert told(play(HERE, {A}, 100), play(NEXT, {A, LEVY}, 100 * (2.1 + wait_or_attack.MORE - 1), 1)) == {(NEXT, A, LEVY)}


def test_what_comes_after_the_first_fight_counts():
    after = ((FAR, 60.0),)
    assert told(play(HERE, {A}, 60, then=after), play(NEXT, {A, LEVY}, 230, 1)) == {(HERE, A)}


def test_a_doubtful_fight_is_no_reason_to_go():
    options = play(HERE, {A}, 100, win=0.7), play(NEXT, {A, LEVY}, 120, 1)
    assert told(*options) == told(*options, version="planned")


def test_who_would_find_no_land_waits_and_the_others_still_get_the_recruits():
    one_land = play(HERE, {A}, 100), play(HERE, {B}, 90), play(NEXT, {B, LEVY}, 95, 1)
    assert told(*one_land) == {(HERE, A), (NEXT, B, LEVY)}
    assert told(play(HERE, {A}, 100), play(NEXT, {A, B, LEVY}, 150, 1), play(NEXT, {B, LEVY}, 60, 1)) == {(HERE, A), (NEXT, B, LEVY)}


def test_two_who_can_win_now_only_together_go_together():
    """B would go home for the recruits, and A would then find nothing. Both stay if waiting is worth clearly more."""
    now = play(HERE, {A, B}, 100)
    assert told(now, play(NEXT, {A, B, LEVY}, 120, 1)) == {(NEXT, A, B, LEVY)}
    assert told(now, play(NEXT, {A, B, LEVY}, 120, 1), version="joined") == {(HERE, A, B)}
    assert told(now, play(NEXT, {B, LEVY}, 60, 1), play(FAR, {A, LEVY}, 60, 1), version="joined") == {(HERE, A, B)}
    assert told(now, play(NEXT, {A, B, LEVY}, 250, 1), version="joined") == {(NEXT, A, B, LEVY)}
