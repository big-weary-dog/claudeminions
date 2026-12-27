"""The evaluator on hand-built boards whose answers can be worked out on paper."""
import json

import numpy as np
import pytest

from claudeminions.map_maker.judge import EvalContext, Metric, evaluate
from claudeminions.map_maker.judge.report import cv, ramp, tent
from claudeminions.map_maker.world.config import MapConfig
from claudeminions.map_maker.world.model import Border, Gate, Plane, Province, Terrain as T, World
from claudeminions.map_maker.world.registry import metrics

W, H = 12, 6


def board(caps=((2, 2), (8, 2)), thrones=((5, 5), (11, 5)), w=W, h=H, wrap=True, **cfg):
    """Plains on a triangular grid (six neighbours each), wrapping by default."""
    at = lambda x, y: (y % h) * w + x % w
    prov = [Province(at(x, y), x / w, y / h) for y in range(h) for x in range(w)]
    borders = {}
    for y in range(h):
        for x in range(w):
            for dx, dy in ((1, 0), (0, 1), (1, 1)):
                if wrap or (x + dx < w and y + dy < h):
                    a, b = at(x, y), at(x + dx, y + dy)
                    borders[(min(a, b), max(a, b))] = Border.OPEN
    for k, (x, y) in enumerate(caps):
        prov[at(x, y)].start = k
    for x, y in thrones:
        prov[at(x, y)].throne = True
    settings = dict(players=len(caps), provinces_per_player=w * h // len(caps), cap_ring=6, thrones=len(thrones))
    return World(MapConfig(**{**settings, **cfg}), "Board", [Plane("Surface", None, prov, borders)])


def cell(world, x, y, w=W, h=H):
    return world.planes[0].provinces[(y % h) * w + x % w]


def test_curves():
    assert ramp(5, 0, 10) == 0.5 and ramp(5, 10, 0) == 0.5 and ramp(-3, 0, 10) == 0 and ramp(99, 0, 10) == 1
    assert tent(2, 0, 4, 6, 10) == 0.5 and tent(5, 0, 4, 6, 10) == 1 and tent(8, 0, 4, 6, 10) == 0.5
    assert cv([3, 3, 3]) == 0 and cv([]) == 0 and cv([1, 3]) == pytest.approx(0.5)


def test_mirrored_board_is_perfectly_even():
    r = evaluate(board())
    assert r.hard_failures == []
    for key in ("ring_gold", "ring_resources", "territory_value", "territory_size", "early_reach"):
        assert r.metric(key).value == pytest.approx(0, abs=1e-9), key
        assert r.metric(key).score == 1
    assert r.metric("ring_size").value == 6
    assert sum(p["territory"] for p in r.players) == pytest.approx(W * H)


def test_fair_but_featureless_board_is_dull():
    r = evaluate(board())
    assert r.balance > 80 and r.interest < 35


def test_step_costs_follow_terrain_and_borders():
    world = board()
    a, b = cell(world, 4, 2), cell(world, 5, 2)
    key = (a.index, b.index)
    cost = lambda: EvalContext(world).step[a.index][b.index]
    assert cost() == 1.0
    b.terrain = T.FOREST
    assert cost() == pytest.approx((3 + 5) / 6)
    b.terrain = T.PLAINS
    seen = {}
    for kind in (Border.ROAD, Border.PASS, Border.RIVER, Border.BRIDGE):
        world.planes[0].borders[key] = kind
        seen[kind] = cost()
    assert seen[Border.ROAD] < seen[Border.BRIDGE] == 1.0 < seen[Border.PASS] < seen[Border.RIVER]
    a.colder = b.colder = True
    world.planes[0].borders[key] = Border.RIVER
    assert cost() < seen[Border.RIVER]
    world.planes[0].borders[key] = Border.WALL
    assert b.index not in EvalContext(world).adj[a.index]


def test_entering_the_sea_is_dear_for_land_armies_only():
    world = board()
    cell(world, 5, 2).terrain = T.SEA
    ctx = EvalContext(world)
    a, b = cell(world, 4, 2).index, cell(world, 5, 2).index
    assert ctx.cost_for(False)(a, b) == pytest.approx(2.6 * ctx.cost_for(True)(a, b))


def test_gates_join_planes():
    world = board()
    cave = [Province(0, 0, 0, T.CAVE), Province(1, 0, 0, T.CAVE)]
    world.planes.append(Plane("Below", None, cave, {(0, 1): Border.OPEN}, is_cave=True))
    assert np.isinf(EvalContext(world).dist[0][W * H + 1])
    world.gates.append(Gate(0, cell(world, 4, 4).index, 1, 0))
    d = EvalContext(world).dist[0]
    assert np.isfinite(d[W * H]) and d[W * H + 1] > d[W * H]


def test_ties_are_shared():
    s = EvalContext(board()).share
    assert set(np.round(s.sum(0), 6)) == {1.0}
    assert np.any(np.isclose(s, 0.5))


def test_simulation_is_even_grows_and_repeats():
    a, b = EvalContext(board()).expansion, EvalContext(board()).expansion
    assert np.array_equal(a.provinces, b.provinces)
    assert (np.diff(a.provinces, axis=1) >= 0).all()
    assert a.provinces[0, -1] == pytest.approx(a.provinces[1, -1], rel=0.08)
    assert 10 <= a.provinces.mean(0)[-1] <= 28       # a believable opening, not a crawl or a flood


def test_contested_thrones_beat_private_ones():
    contested = evaluate(board()).metric("throne_contest")
    private = evaluate(board(thrones=((2, 4), (8, 4)))).metric("throne_contest")
    assert contested.score > 0.8 and private.score < 0.3


def test_overlapping_rings_and_close_capitals_fail():
    r = evaluate(board(caps=((2, 2), (4, 2)), thrones=((8, 4), (9, 0))))
    text = " ".join(r.hard_failures)
    assert "share" in text and "apart" in text
    assert r.balance <= 40


def test_allies_may_share_a_ring():
    w = board(caps=((1, 2), (3, 2), (7, 2), (9, 2)), thrones=((5, 5), (11, 5)), team_size=2)
    assert not any("share" in f for f in evaluate(w).hard_failures)


def test_no_capitals_and_no_thrones_do_not_crash():
    r = evaluate(board(thrones=()))
    assert any("no thrones" in f for f in r.hard_failures)
    empty = board()
    for p in empty.planes[0].provinces:
        p.start = None
    r = evaluate(empty)
    assert r.balance == 0 and r.hard_failures


def test_report_is_json_safe_and_consistent():
    world = board()
    cell(world, 0, 0).terrain = T.SEA
    r = evaluate(world)
    d = json.loads(json.dumps(r.to_dict(), allow_nan=False))
    assert d["total"] == pytest.approx(0.65 * r.balance + 0.35 * r.interest, abs=0.01)
    for m in d["metrics"]:
        assert 0 <= m["score"] <= 1 and m["status"] in ("good", "ok", "poor", "fail")
        assert m["axis"] in ("balance", "interest") and m["label"] and m["group"] and m["detail"]
    assert len({m["key"] for m in d["metrics"]}) == len(d["metrics"])


def test_plugins_can_add_metrics():
    plain = evaluate(board()).balance

    @metrics.register("always_half", group="Test")
    def always_half(ctx):
        return Metric("always_half", "Half", "Test", 1, 0.5, 50, detail="x")
    try:
        world = board()
        assert evaluate(world).metric("always_half").status == "ok"
        assert evaluate(world).balance < plain - 15   # heavy weight drags the score toward a half
    finally:
        del metrics._items["always_half"], metrics._info["always_half"]
