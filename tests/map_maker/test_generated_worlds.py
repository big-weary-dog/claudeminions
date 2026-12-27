"""What every generated world must be, and what a good one looks like."""
import time

import numpy as np
import pytest
from hypothesis import HealthCheck, given, settings, strategies as st

from claudeminions.map_maker.generate.check import problems
from claudeminions.map_maker.generate.even_starts import Reach
from claudeminions.map_maker.generate.terrain import quotas
from claudeminions.map_maker.make_map import ForgeError, bootstrap, candidate_seed, forge, forge_one, mix
from claudeminions.map_maker.world import registry
from claudeminions.map_maker.world.config import ConfigError, MapConfig
from claudeminions.map_maker.world.geometry import contacts
from claudeminions.map_maker.world.graph import bfs
from claudeminions.map_maker.world.model import Border, Terrain as T

bootstrap()


def print_of(w):
    """Everything about a world that matters, as one comparable value."""
    return (w.name, w.description, [(pi, p.terrain, p.size, p.fresh_water, p.many_sites, p.warmer, p.colder, p.throne, p.start, p.name)
                                    for pi, p in w.provinces()], [sorted(p.borders.items()) for p in w.planes], w.gates)


def flat(plane):
    return [[j for j, _ in row] for row in plane.adjacency()]


# -- the same seed is the same world ----------------------------------------

@pytest.mark.parametrize("kw", [dict(), dict(underworld=True, cave_players=1, water_players=1), dict(symmetry="twin"),
                                dict(landform="uncharted", theme="mingled")])
def test_same_seed_same_world(kw):
    a, b = forge_one(MapConfig(seed=21, **kw)), forge_one(MapConfig(seed=21, **kw))
    assert print_of(a) == print_of(b)
    assert all((x.fields["labels"] == y.fields["labels"]).all() for x, y in zip(a.planes, b.planes))


def test_a_winner_can_be_rebuilt_from_its_seed():
    w = forge(MapConfig(seed=5, players=4, candidates=3))
    assert w.seed in {candidate_seed(5, k) for k in range(3)}
    assert print_of(forge_one(MapConfig(seed=w.seed, players=4))) == print_of(w)


def test_different_seeds_are_different_worlds():
    worlds = [forge_one(mix(s)) for s in range(8)]
    assert len({w.name for w in worlds}) == 8
    looks = [np.array([sum(p.terrain is t for _, p in w.provinces()) for t in T], float) for w in worlds]
    looks = [v / v.sum() for v in looks]
    gaps = [np.abs(a - b).sum() / 2 for i, a in enumerate(looks) for b in looks[:i]]
    assert np.median(gaps) > 0.2 and min(gaps) > 0.03


# -- promises about any world -----------------------------------------------

LANDFORMS, THEMES, LAYOUTS = (sorted(r.names()) for r in (registry.landforms, registry.themes, registry.layouts))


@pytest.mark.parametrize("landform", LANDFORMS)
def test_every_landform_is_playable(landform):
    w = forge_one(MapConfig(seed=31, landform=landform))
    assert problems(w) == []


@pytest.mark.parametrize("theme", THEMES)
def test_every_theme_is_playable(theme):
    assert problems(forge_one(MapConfig(seed=32, theme=theme))) == []


@pytest.mark.parametrize("layout", LAYOUTS)
@pytest.mark.parametrize("wrap", ["both", "horizontal", "none"])
def test_every_layout_is_playable_on_every_wrap(layout, wrap):
    assert problems(forge_one(MapConfig(seed=33, layout=layout, wrap=wrap))) == []


@pytest.mark.parametrize("ring", [4, 5, 6, 7])
def test_capitals_get_exactly_the_ring_asked_for(ring):
    for seed in (1, 2):
        w = forge_one(MapConfig(seed=seed, cap_ring=ring, provinces_per_player=18))
        assert [len(flat(w.planes[pi])[i]) for pi, i in w.starts()] == [ring] * 6


@st.composite
def any_settings(draw):
    """The whole range the schema allows, contradictions repaired rather than avoided."""
    s = lambda *xs: draw(st.sampled_from(xs))
    n = draw(st.integers(2, 14))
    kw = dict(seed=draw(st.integers(0, 2**31 - 1)), players=n, provinces_per_player=s(8, 9, 11, 14, 16, 20, 26),
              landform=s(*LANDFORMS), layout=s(*LAYOUTS), theme=s(*THEMES), wrap=s("both", "horizontal", "none"),
              water=s(-1.0, 0.0, 0.3, 0.7), mountains=s(0.0, 1.0, 2.5), rivers=s(0.0, 1.0, 2.5), roads=s(0.0, 0.3, 2.0),
              aspect=s(0.5, 1.0, 1.6, 3.0), cap_ring=draw(st.integers(4, 8)), thrones=s(0, 1, 7, 40),
              fairness=s(0.0, 0.5, 1.0), underworld=draw(st.booleans()), underworld_size=s(0.15, 0.35, 0.8),
              symmetry=s("none", "twin") if n % 2 == 0 else "none", team_size=2 if n % 2 == 0 and draw(st.booleans()) else 1)
    even = 2 if kw["symmetry"] == "twin" else 1
    kw["water_players"] = draw(st.integers(0, min(8, n))) // even * even
    if kw["underworld"]:
        kw["cave_players"] = draw(st.integers(0, min(8, n - 1, n - kw["water_players"]))) // even * even
    return kw


@settings(max_examples=40, deadline=None, derandomize=True,
          suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large])
@given(any_settings())
def test_any_allowed_settings_make_a_valid_world(kw):
    t = time.process_time()
    w = forge_one(MapConfig(**kw))
    assert problems(w) == [], kw
    assert time.process_time() - t < 60, "a world should take seconds"


def test_surprise_me_is_always_valid():
    for seed in range(200, 212):
        assert problems(forge_one(mix(seed))) == [], seed


def test_surprise_me_respects_what_you_fix():
    for seed in range(40):
        c = mix(seed, players=7, theme="classic")
        assert (c.players, c.theme) == (7, "classic")


def test_an_invalid_world_is_never_returned_silently(monkeypatch):
    monkeypatch.setattr("claudeminions.map_maker.make_map.problems", lambda w: ["the sky is falling"])
    with pytest.raises(ForgeError, match="sky is falling"):
        forge(MapConfig(players=2, provinces_per_player=8, candidates=1))
    assert "INVALID: the sky is falling" in forge_one(MapConfig(players=2, provinces_per_player=8)).notes


def test_validity_check_notices_broken_worlds():
    w = forge_one(MapConfig(seed=3))
    prov, cap = w.planes[0].provinces, w.starts()[0][1]
    prov[flat(w.planes[0])[cap][0]].throne = True
    assert any("throne" in p for p in problems(w))
    w = forge_one(MapConfig(seed=3))
    for k in w.planes[0].borders:
        if cap in k:
            w.planes[0].borders[k] = Border.WALL
    assert any("blocked" in p for p in problems(w)) and any("reached" in p or "cut off" in p for p in problems(w))


# -- particular rules -------------------------------------------------------

def test_quotas_are_exact():
    q = quotas({"plains": 0.5, "forest": 0.3, "swamp": 0.2}, 17)
    assert sum(q.values()) == 17 and abs(q[T.PLAINS] - 8.5) <= 1


@pytest.mark.parametrize("theme", ["classic", "golden_age", "blighted"])
def test_the_theme_decides_the_mix(theme):
    want = registry.themes.get(theme).terrain
    total = sum(want.values())
    got = {k: 0 for k in want}
    n = 0
    for s in range(4):
        land = [p for p in forge_one(MapConfig(seed=s, players=8, theme=theme)).planes[0].provinces if not p.is_water]
        n += len(land)
        for p in land:
            got[p.terrain.value] = got.get(p.terrain.value, 0) + 1
    for k, v in want.items():
        assert abs(got[k] / n - v / total) < 0.09, k


def test_twin_worlds_are_exact_twins():
    w = forge_one(MapConfig(seed=8, symmetry="twin", underworld=True, water_players=2))
    for plane in w.planes:
        prov, h = plane.provinces, len(plane.provinces) // 2
        for a, b in zip(prov[:h], prov[h:]):
            assert (a.terrain, a.size, a.throne, a.many_sites, a.start is None) == (b.terrain, b.size, b.throne, b.many_sites, b.start is None)
        for (a, b), kind in plane.borders.items():
            assert plane.border((a + h) % (2 * h), (b + h) % (2 * h)) is kind


def test_gates_and_thrones_keep_their_distance():
    for s in range(6):
        w = forge_one(MapConfig(seed=s, players=8, underworld=True, cave_players=2, water_players=1))
        ends = {(g.plane_a, g.prov_a) for g in w.gates} | {(g.plane_b, g.prov_b) for g in w.gates}
        assert len(ends) == 2 * len(w.gates) >= 4
        assert not ends & set(w.thrones())
        for pi, plane in enumerate(w.planes):
            caps = [i for q, i in w.starts() if q == pi]
            hops = bfs(flat(plane), caps) if caps else None
            assert all(hops is None or hops[i] >= 2 for q, i in w.thrones() if q == pi)


def test_the_underworld_never_wraps():
    """The game does not wrap cave planes, whatever the surface does."""
    w = forge_one(MapConfig(seed=4, wrap="both", underworld=True, cave_players=2))
    top, deep = (p.partition for p in w.planes)
    assert top.wrap_x and top.wrap_y and not deep.wrap_x and not deep.wrap_y


def test_sea_and_cave_nations_have_thrones_of_their_own():
    w = forge_one(MapConfig(seed=2, players=8, underworld=True, cave_players=2, water_players=2))
    seats = [w.planes[pi].provinces[i] for pi, i in w.thrones()]
    assert sum(p.is_water for p in seats) == 2 and sum(p.terrain.is_cave for p in seats) == 2


def test_fairness_evens_out_what_nations_can_reach():
    def gap(f):
        return np.median([Reach(w.planes, w.gates).unevenness() for w in
                          (forge_one(MapConfig(seed=s, fairness=f)) for s in range(50, 58))])
    assert gap(1.0) < 0.55 * gap(0.0)


def test_provinces_beside_peaks_are_tagged_and_exported():
    from claudeminions.dominions import constants as K
    from claudeminions.dominions.map_writer import province_mask
    w = forge_one(MapConfig(seed=3, mountains=2.0))
    plane = w.planes[0]
    rocky = {i for k, b in plane.borders.items() if b in (Border.PASS, Border.WALL) for i in k}
    tagged = {p.index for p in plane.provinces if "mountainous" in p.tags}
    assert rocky and tagged <= rocky and len(tagged) >= 0.8 * len({i for i in rocky if not plane.provinces[i].is_water})
    for i in tagged:
        assert province_mask(plane.provinces[i], False) & K.MOUNTAINS


# -- looks ------------------------------------------------------------------

def straight_runs(part, px=48):
    """Longest near-straight stretch of each substantial border, in province widths."""
    h = int(px / part.spacing)
    lab = part.rasterise(h, int(h * part.aspect))
    s = part.spacing * h
    pts = {}
    for ax in (0, 1):
        other = np.roll(lab, -1, ax)
        cut = lab != other
        cut[-1 if ax == 0 else (slice(None), -1)] = False
        r, c = np.nonzero(cut)
        for a, b, y, x in zip(lab[r, c].tolist(), other[r, c].tolist(), (r + 0.5 * (ax == 0)).tolist(), (c + 0.5 * (ax == 1)).tolist()):
            pts.setdefault((min(a, b), max(a, b)), []).append((y, x))
    out = []
    for p in map(np.array, pts.values()):
        q = p - p.mean(0)
        t = q @ np.linalg.svd(q, full_matrices=False)[2][0]
        if not 0.45 * s <= np.ptp(t) <= 2 * s:
            continue
        q, best = q[np.argsort(t)], 0.0
        for i in range(0, len(q), 4):
            for j in range(i + 4, len(q) + 1, 4):
                d = q[i:j] - q[i:j].mean(0)
                v = np.linalg.svd(d, full_matrices=False)[2]
                if np.abs(d @ v[1]).max() > 0.035 * s:
                    break
                best = max(best, float(np.ptp(d @ v[0])))
        out.append(best / s)
    return np.array(out)


def test_borders_look_like_coastlines_not_polygons():
    """The first draft scored 0.66 / 0.86 here: whole sides were ruler-straight."""
    runs = np.concatenate([straight_runs(forge_one(MapConfig(seed=s)).planes[0].partition) for s in (3, 7)])
    assert np.median(runs) < 0.52 and np.percentile(runs, 90) < 0.70


def test_the_full_size_picture_shows_the_same_neighbours():
    wrong = total = 0
    for s in range(6):
        w = forge_one(mix(s + 300))
        for plane in w.planes:
            part = plane.partition
            h = int(100 / part.spacing)
            seen = contacts(part.rasterise(h, int(h * part.aspect)), part.wrap_x, part.wrap_y)
            size = part.spacing * h
            total += len(plane.borders)
            wrong += sum(k not in seen for k in plane.borders)
            wrong += sum(n > 0.35 * size and k not in plane.borders for k, n in seen.items())
    assert wrong <= 0.004 * total


def test_names_are_plain_unique_and_the_story_is_told():
    w = forge_one(MapConfig(seed=6, players=10, theme="mingled"))
    names = [p.name for _, p in w.provinces()]
    assert len(set(names)) == len(names) and all(n.isascii() and n.strip() for n in names)
    assert w.name and len(w.description) > 40
    assert forge_one(MapConfig(seed=6, name="My Map")).name == "My Map"
