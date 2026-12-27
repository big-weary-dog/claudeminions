"""Sabotage real maps and check the right metric notices, in the right direction."""
import copy
import time

import numpy as np
import pytest

from claudeminions.map_maker.judge import EvalContext, evaluate
from claudeminions.map_maker.make_map import forge_one
from claudeminions.map_maker.world.config import MapConfig
from claudeminions.map_maker.world.model import Border, Terrain as T

SEEDS = (3, 11, 27)


@pytest.fixture(scope="module", params=SEEDS)
def world(request):
    return forge_one(MapConfig(seed=request.param))


@pytest.fixture(scope="module")
def before(world):
    return evaluate(world)


def cap_and_ring(world, k=0):
    ctx = EvalContext(world)
    plane = world.planes[0]
    return plane, ctx.caps[k], sorted(ctx.rings[k])


def score(report, key):
    return report.metric(key).score


def test_ruined_ring_is_noticed_and_blamed(world, before):
    w = copy.deepcopy(world)
    plane, _, ring = cap_and_ring(w)
    for i in ring:
        plane.provinces[i].terrain, plane.provinces[i].size = T.WASTE, -1
    after = evaluate(w)
    for key in ("ring_gold", "ring_resources", "ring_adversity", "sim_income", "worst_start"):
        assert score(after, key) < score(before, key), key
    assert after.worst_player["player"] == 0 and "ring" in after.worst_player["reason"]
    assert after.balance < before.balance - 10
    assert after.hard_failures


def test_throne_in_ring_fails(world):
    w = copy.deepcopy(world)
    plane, _, ring = cap_and_ring(w)
    plane.provinces[ring[0]].throne = True
    assert any("throne" in f.lower() and "ring" in f for f in evaluate(w).hard_failures)


def test_all_thrones_by_one_player(world, before):
    w = copy.deepcopy(world)
    ctx = EvalContext(w)
    for i in ctx.thrones:
        ctx.provs[i].throne = False
    lead = ctx.dist[1:].min(0) - ctx.dist[0]
    near = [i for i in np.argsort(-lead) if ctx.hops[0][i] >= 2 and ctx.provs[i].passable][: len(ctx.thrones)]
    for i in near:
        ctx.provs[i].throne = True
    after = evaluate(w)
    for key in ("nearest_throne", "throne_access", "throne_monopoly"):
        assert score(after, key) <= score(before, key), key
    assert score(after, "throne_access") < 0.3


def test_sealed_capital(world, before):
    w = copy.deepcopy(world)
    plane, cap, ring = cap_and_ring(w)
    circle = {cap, *ring}
    for k in plane.borders:
        if len(circle & set(k)) == 1 and plane.borders[k] not in (Border.WALL, Border.RIVER):
            plane.borders[k] = Border.PASS
    after = evaluate(w)
    assert any("sealed" in f for f in after.hard_failures)
    turn12 = lambda r: r.players[0]["provinces_by_turn"][-1]       # judge the victim, not the average
    assert turn12(after) <= turn12(before)
    for k in plane.borders:
        if len(circle & set(k)) == 1:
            plane.borders[k] = Border.WALL
    walled = evaluate(w)
    assert turn12(walled) == len(circle)
    assert walled.metric("boxed_in").value > before.metric("boxed_in").value
    assert score(walled, "territory_value") < score(before, "territory_value")


def test_blocked_capital_borders(world, before):
    w = copy.deepcopy(world)
    plane, cap, _ = cap_and_ring(w)
    for k in [k for k in plane.borders if cap in k][:2]:
        plane.borders[k] = Border.RIVER
    assert score(evaluate(w), "capital_borders") < score(before, "capital_borders")


def scramble(world, seed):
    """Shuffle terrain among ordinary provinces of the same medium."""
    w = copy.deepcopy(world)
    rng = np.random.default_rng(seed)
    for wet in (False, True):
        ps = [p for p in w.planes[0].provinces if p.is_water == wet and p.start is None]
        ts = [p.terrain for p in ps]
        for p, j in zip(ps, rng.permutation(len(ts))):
            p.terrain = ts[j]
    return w


def test_random_terrain_is_less_interesting_not_more(world, before):
    after = [evaluate(scramble(world, s)) for s in range(6)]
    assert np.mean([score(a, "coherence") for a in after]) < score(before, "coherence")
    assert np.mean([score(a, "landmarks") for a in after]) < score(before, "landmarks")


def test_random_terrain_is_worse_on_average():
    """One map can be made fairer or livelier by luck; the average map cannot."""
    before, after, fun, dull = [], [], [], []
    for seed in range(8):
        w = forge_one(MapConfig(seed=seed))
        real, shuffled = evaluate(w), [evaluate(scramble(w, s)) for s in range(4)]
        before.append(real.balance)
        after += [r.balance for r in shuffled]
        fun.append(real.interest)
        dull += [r.interest for r in shuffled]
    assert np.mean(after) < np.mean(before) - 4
    assert np.mean(dull) < np.mean(fun) - 4


def test_fairness_setting_shows_up_in_the_score():
    # Measured over 40 maps: about +6 balance. Ring gold is the least noisy sign of it.
    mean = lambda f: np.mean([evaluate(forge_one(MapConfig(seed=s, fairness=f))).metric("ring_gold").value
                              for s in range(100, 112)])
    assert mean(1.0) < mean(0.0)


def test_featureless_world_is_dull(world, before):
    w = copy.deepcopy(world)
    for p in w.planes[0].provinces:
        if not p.is_water:
            p.terrain = T.PLAINS
    for k in w.planes[0].borders:
        w.planes[0].borders[k] = Border.OPEN
    assert evaluate(w).interest < before.interest - 15


def test_symmetry_alone_does_not_win_interest():
    seeds = range(4)
    twin = [evaluate(forge_one(MapConfig(seed=s, symmetry="twin"))) for s in seeds]
    free = [evaluate(forge_one(MapConfig(seed=s))) for s in seeds]
    assert np.mean([score(r, "personality") for r in twin]) < np.mean([score(r, "personality") for r in free])


def test_does_not_modify_the_world(world):
    w = copy.deepcopy(world)
    evaluate(w)
    assert [vars(p) for p in w.planes[0].provinces] == [vars(p) for p in world.planes[0].provinces]
    assert w.planes[0].borders == world.planes[0].borders


def test_fast_enough(world):
    evaluate(world)
    best = min(_timed(world) for _ in range(5))
    assert best < 0.25


def _timed(world):
    t = time.perf_counter()
    evaluate(world)
    return time.perf_counter() - t


def test_water_and_cave_nations_are_judged():
    w = forge_one(MapConfig(seed=5, players=8, water_players=2, cave_players=2, underworld=True))
    r = evaluate(w)
    assert {p["kind"] for p in r.players} == {"land", "water", "cave"}
    assert r.metric("home_medium") and r.metric("way_out")
    w.gates.clear()
    cut = evaluate(w)
    assert cut.metric("way_out").score < r.metric("way_out").score
    assert any("way out" in f for f in cut.hard_failures)


def test_nation_terrain_only_counts_when_nations_are_known(world, before):
    assert not any(m.key == "home_terrain" for m in before.metrics)
