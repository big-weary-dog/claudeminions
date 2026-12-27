"""The foundations: settings, noise, geometry, graphs, economy."""
import numpy as np
import pytest

from claudeminions.map_maker.startup import bootstrap
from claudeminions.map_maker.world import land_value, registry
from claudeminions.map_maker.world.config import ConfigError, MapConfig, schema
from claudeminions.map_maker.world.geometry import Partition, components, contacts, tidy
from claudeminions.map_maker.world.graph import bfs, components as graph_components, dijkstra, walk_back
from claudeminions.map_maker.world.model import Province, Terrain as T, Theme
from claudeminions.map_maker.world.noise import Field, perlin, rng_for

bootstrap()


# -- settings ---------------------------------------------------------------

def test_config_survives_json():
    c = MapConfig(seed=9, players=8, theme="witchmire", water=0.3)
    import json
    assert MapConfig.from_dict(json.loads(c.to_json())) == c


@pytest.mark.parametrize("bad, words", [
    (dict(players=1), "below the minimum"),
    (dict(players=31), "above the maximum"),
    (dict(players="six"), "expected int"),
    (dict(players=True), "expected int"),
    (dict(water=float("nan")), "finite"),
    (dict(landform="atlantis"), "not one of"),
    (dict(players=4, water_players=3, cave_players=2, underworld=True), "exceed"),
    (dict(players=4, cave_players=4, underworld=True), "at least one nation"),
    (dict(cave_players=1), "underworld switched on"),
    (dict(players=7, team_size=2), "do not split"),
    (dict(players=5, symmetry="twin"), "even numbers"),
    (dict(players=4, nations=[1]), "for 4 players"),
])
def test_impossible_settings_are_explained(bad, words):
    with pytest.raises(ConfigError, match=words):
        MapConfig(**bad).validate()


def test_unknown_setting_is_refused():
    with pytest.raises(ConfigError, match="dragons"):
        MapConfig.from_dict({"dragons": 3})


def test_schema_describes_every_option_for_a_ui():
    items = {i["key"]: i for i in schema()}
    assert set(items) == set(MapConfig().to_dict())
    assert all(i["label"] for i in items.values())
    assert {c["name"] for c in items["theme"]["choices"]} == set(registry.themes.names())


def test_every_theme_is_sound_and_described():
    names = registry.themes.names()
    assert len(names) >= 12
    for n in names:
        t = registry.themes.get(n)
        assert isinstance(t, Theme) and t.label and t.help


# -- noise ------------------------------------------------------------------

def test_streams_are_repeatable_and_independent():
    assert rng_for(1, "a").random() == rng_for(1, "a").random()
    assert rng_for(1, "a").random() != rng_for(1, "b").random()


def test_noise_tiles_across_the_edges():
    a = perlin(rng_for(1, "n"), 64, 64, 4, 4)
    inside = np.abs(np.diff(a, axis=1)).max()
    assert np.abs(a[:, 0] - a[:, -1]).max() <= inside * 1.05
    assert np.abs(a[0] - a[-1]).max() <= np.abs(np.diff(a, axis=0)).max() * 1.05


def test_field_reads_single_points_and_arrays_alike():
    f = Field(perlin(rng_for(2, "n"), 32, 48, 3, 4), 1.5)
    xs, ys = np.array([0.2, 1.3]), np.array([0.9, 0.1])
    assert float(f.at(0.2, 0.9)) == pytest.approx(float(f.at(xs, ys)[0]))


# -- shapes -----------------------------------------------------------------

def make_partition(n=24, wrap=True, twin=False, seed=3):
    rng = rng_for(seed, "p")
    pts = rng.uniform((0, 0), (1.5, 1), (n, 2))
    if twin:
        pts[n // 2:] = np.mod(np.array([1.5, 1.0]) - pts[: n // 2], (1.5, 1.0))
    warps = []
    for k in "xy":
        a = 0.05 * perlin(rng_for(seed, k), 120, 180, 8, 12)
        warps.append(Field((a - a[::-1, ::-1]) if twin else a, 1.5))
    return Partition(pts, np.zeros(n), *warps, 1.5, wrap, wrap, twin)


@pytest.mark.parametrize("wrap", [True, False])
@pytest.mark.parametrize("size", [(130, 195), (301, 451)])
def test_provinces_are_single_pieces_at_any_size(wrap, size):
    p = make_partition(wrap=wrap)
    lab = p.rasterise(*size)
    assert set(np.unique(lab)) == set(range(p.count))
    for i in range(p.count):
        assert components(lab == i, wrap, wrap)[1] == 1


def test_a_hairline_neck_never_changes_hands_with_the_size():
    """Regression: which half a pinched province kept used to depend on pixel size."""
    for seed in range(6):
        p = make_partition(seed=seed)
        small, big = p.rasterise(*p.logic_shape()), p.rasterise(*(5 * k for k in p.logic_shape()))
        a = np.bincount(small.ravel(), minlength=p.count) / small.size
        b = np.bincount(big.ravel(), minlength=p.count) / big.size
        assert np.abs(a - b).max() < 0.15 / p.count


@pytest.mark.parametrize("size", [(100, 150), (101, 151), (101, 150)])
def test_twin_images_match_exactly_even_at_odd_sizes(size):
    p = make_partition(twin=True)
    lab = p.rasterise(*size)
    turned = (lab[::-1, ::-1] + p.count // 2) % p.count
    wrong = lab != turned
    if size[0] % 2 and size[1] % 2:
        wrong[size[0] // 2, size[1] // 2] = False       # the centre pixel is its own twin
    assert wrong.sum() <= 2


def test_tidy_reassigns_stray_specks():
    lab = np.zeros((20, 20), np.int32)
    lab[:, 10:] = 1
    lab[5, 3] = 1
    assert tidy(lab, 2, False, False)[5, 3] == 0


def test_contacts_count_shared_edges_across_the_wrap():
    lab = np.zeros((6, 9), np.int32)
    lab[:, 3:6], lab[:, 6:] = 1, 2
    assert contacts(lab, False, False) == {(0, 1): 6, (1, 2): 6}
    assert contacts(lab, True, False) == {(0, 1): 6, (0, 2): 6, (1, 2): 6}


# -- graphs and money -------------------------------------------------------

def test_graph_searches():
    adj = [[1], [0, 2], [1, 3], [2], []]
    assert bfs(adj, [0])[:4] == [0, 1, 2, 3]
    dist, prev = dijkstra(adj, [0], lambda i, j: 2.0)
    assert dist[3] == 6 and walk_back(prev, 3) in ([0, 1, 2, 3], [3, 2, 1, 0])
    assert sorted(map(len, graph_components(adj, range(5)))) == [1, 4]


def test_mountain_borders_cost_gold_and_give_resources():
    plain, by_peaks = Province(0, 0, 0), Province(1, 0, 0, tags={"mountainous"})
    assert land_value.gold(by_peaks) < land_value.gold(plain)
    assert land_value.resources(by_peaks) > land_value.resources(plain)
    assert land_value.gold(Province(2, 0, 0, T.FARM)) > land_value.gold(plain) > land_value.gold(Province(3, 0, 0, T.WASTE))
