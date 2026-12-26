from types import SimpleNamespace

import pytest

from pforge.players import paper
from pforge.players.paper import Facts, Party, World, begin, close, fight, play
from pforge.players.paper_plans import Ahead, Older, Rules, dream


@pytest.fixture
def ground():
    """Forty lands in a five by eight grid."""
    links = {x + 5 * y + 1: [a + 5 * b + 1 for a, b in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)) if 0 <= a < 5 and 0 <= b < 8]
             for x in range(5) for y in range(8)}
    return SimpleNamespace(links=links, borders={}, blocked=set())


def world(ground, seed=1, **facts):
    return World.draw(ground, [3, 38], seed, Facts(**facts))


def test_same_seed_same_year(ground):
    a, b = (play(world(ground, 5), Rules()) for _ in range(2))
    assert a.lands == b.lands and a.fights == b.fights
    assert len(a.lands) == 13 and a.lands[0] == 1 and a.lands[-1] > 1


def test_facts_do_not_change_the_other_draws(ground):
    a, b = world(ground), world(ground, blur=0.0, income=900)
    assert a.need == b.need and a.luck == b.luck


@pytest.mark.parametrize("rules", [Rules(), Older(), Rules(groups="all", regroup=True), Rules(groups="one"), Rules(locals=0, forts=0), Ahead(depth=2, tries=3, dreams=2)])
def test_every_sort_of_rules_plays_a_year(ground, rules):
    year = play(world(ground, 2), rules)
    assert all(a <= b for a, b in zip(year.lands, year.lands[1:]))          # nobody takes land from us on paper
    assert all(row["gold"] >= 0 and row["army"] >= 0 for row in year.rows)


def test_strong_army_wins_and_moves_in(ground):
    s = begin(world(ground, fallen=(0, 0)))
    team = [Party(500, 3)]
    s.parties = team
    assert fight(s, 4, team)[-1] and 4 in s.mine and team[0].land == 4 and team[0].men < 500


def test_weak_army_loses_but_leaves_a_dent(ground):
    s = begin(world(ground, fallen=(0, 0)))
    s.parties = team = [Party(1, 3)]
    before = s.true_need(4)
    assert not fight(s, 4, team)[-1]
    assert 4 not in s.mine and team[0].land == 3 and s.true_need(4) < before


def test_soldiers_of_a_dead_leader_wait(ground):
    s = begin(world(ground, fallen=(1, 1)))
    s.parties = team = [Party(500, 3)]
    fight(s, 4, team)
    assert not s.parties and s.waiting[4] > 300


def test_recruits_arrive_next_month_and_find_a_leader(ground):
    s, rules = begin(world(ground)), Rules()
    before = s.parties[0].men
    close(s, {3: 10})
    assert s.waiting == {3: 10} and s.month == 2
    rules.muster(s)
    assert not s.waiting and s.parties[0].men == before + 10


def test_plans_never_use_a_party_or_a_land_twice(ground):
    s = begin(world(ground))
    s.parties += [Party(40, 3), Party(60, 3)]
    rules = Rules(groups="all")
    paper.scout(s)
    rules.spend(s)
    for _, plays, busy, lands in rules.plans(s):
        assert len(lands) == len(plays) and len(busy) == sum(len(p[3]) for p in plays)


def test_dreams_look_like_what_was_seen(ground):
    s = begin(world(ground))
    s.month = 2
    paper.scout(s)
    seen, unseen = 4, 38
    needs = [dream(s, i) for i in range(5)]
    assert len({w.need[seen] for w in needs}) == 5                           # not the truth
    for w in needs:
        t = s.copy()
        t.world = w
        assert Rules().need(t, seen) == pytest.approx(Rules().need(s, seen))
        assert w.need[unseen] != s.world.need[unseen]


def test_planning_ahead_learns_no_secrets(ground):
    """What we cannot see may change without changing a single order."""
    a, b = world(ground, 3), world(ground, 3)
    for n in b.need:                                                        # the same reports about another garrison
        b.need[n] *= 2
        b.hidden[n] -= 0.6931471805599453
    for rules in (Rules(), Ahead(depth=2, tries=3, dreams=2)):
        moves = []
        for w in (a, b):
            s = begin(w)
            s.month = 2
            paper.scout(s)
            s.parties.append(Party(30, 3))
            rules.muster(s)
            rules.spend(s)
            rules.orders(s)
            moves.append(([(land, len(team)) for land, team, _ in s.claims], [p.land for p in s.parties]))
        assert moves[0] == moves[1]


def test_a_perfect_model_of_fights_knows_all_but_luck(ground):
    w = world(ground, 3, matchup=.5, orders=.4)
    s = begin(w)
    s.month = 2
    paper.scout(s)
    land = s.prey(3)[0]
    counted, whom, all_ = (Rules(exact=True, knows=k).need(s, land) for k in (0, 1, 2))
    assert counted == s.true_need(land) and whom == pytest.approx(counted * s.surprise(land, False)) and all_ == pytest.approx(counted * s.surprise(land))
    assert len({counted, whom, all_}) == 3
    assert dream(s, 1).matchup != w.matchup                                  # who plans ahead does not find out this way


def test_forts_come_when_told(ground):
    built = lambda **k: [r["forts"] for r in play(world(ground, 4, income=2000), Rules(**k)).rows]              # noqa: E731
    assert not any(built(forts=0)) and any(built(forts=1, fort_month=3, fort_lands=99))
