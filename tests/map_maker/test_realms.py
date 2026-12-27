"""Planes beyond the world: fair to reach, different every time, and safe whatever the recipe says."""
import copy
import json
import re
from functools import lru_cache

import numpy as np
import pytest

from claudeminions.map_maker.startup import bootstrap

bootstrap()

from claudeminions.dominions import export, install, lint, run_game  # noqa: E402
from claudeminions.map_maker import paint as R  # noqa: E402
from claudeminions.map_maker.generate import realms as G  # noqa: E402
from claudeminions.map_maker.generate.check import problems  # noqa: E402
from claudeminions.map_maker.generate.realm_recipes import TWISTS, RecipeError, check, ingredients, load_realms  # noqa: E402
from claudeminions.map_maker.judge import evaluate  # noqa: E402
from claudeminions.map_maker.judge.context import EvalContext  # noqa: E402
from claudeminions.map_maker.judge.realms import views  # noqa: E402
from claudeminions.map_maker.make_map import forge_one, mix  # noqa: E402
from claudeminions.map_maker.world import registry  # noqa: E402
from claudeminions.map_maker.world.config import ConfigError, MapConfig  # noqa: E402
from claudeminions.map_maker.world.graph import bfs, components  # noqa: E402
from claudeminions.map_maker.world.model import Border, Terrain as T  # noqa: E402

ALL = ["hell", "void", "otherworld", "sky"]


@lru_cache(maxsize=None)
def world(seed=7, realms=("hell", "void"), **kw):
    return forge_one(MapConfig(**{"seed": seed, "players": 4, "realms": list(realms), **kw}))


def planes(w):
    return {p.realm["key"]: p for p in w.planes if p.realm}


def mine(**changes):
    return {**copy.deepcopy(registry.realms.get("hell")), **changes}


# -- what we ship ---------------------------------------------------------------------

def test_shipped_realms_are_registered():
    assert set(ALL) <= set(registry.realms.names())


@pytest.mark.parametrize("key", ALL)
def test_shipped_recipe_survives_its_own_check(key):
    spec = registry.realms.get(key)
    assert check(spec, key) == spec


# -- the ground -------------------------------------------------------------------------

@pytest.mark.parametrize("depth", ["subtle", "rich", "wild"])
@pytest.mark.parametrize("key", ALL)
def test_realm_is_one_connected_place(key, depth):
    w = world(realms=(key,), realm_depth=depth)
    p = planes(w)[key]
    assert not problems(w)
    op = {q.index for q in p.provinces if q.passable}
    adj = [[j for j, k in row if k is not Border.WALL] for row in p.adjacency()]
    hops = bfs(adj, [min(op)])
    assert all(np.isfinite(hops[i]) and hops[i] >= 0 for i in op)
    assert all(q.terrain is T.CAVE_WALL and not q.garrison and not q.sites for q in p.provinces if q.index not in op)
    assert all(q.start is None and q.no_start for q in p.provinces)
    assert len(p.realm["twists"]) <= {"subtle": 0, "rich": 1, "wild": 2}[depth]


@pytest.mark.parametrize("sym", ["none", "twin"])
@pytest.mark.parametrize("key", ["void", "sky"])
def test_crossings_are_islands_joined_by_bridges(key, sym):
    for seed in range(4):
        p = planes(world(seed=seed, realms=(key,), symmetry=sym)).get(key)
        if p is None:
            continue
        op, spans = {q.index for q in p.provinces if q.passable}, set(p.fields["spans"])
        assert spans and all(p.borders[k] is Border.OPEN for k in spans)
        dry = [[j for j, k in row if k is not Border.WALL and tuple(sorted((i, j))) not in spans] for i, row in enumerate(p.adjacency())]
        assert len(components(dry, op)) >= 3


@pytest.mark.parametrize("key", ALL)
def test_every_open_border_looks_open(key):
    from claudeminions.map_maker.paint.realm_scenery import crossings
    from claudeminions.map_maker.paint.scene import Scene
    for seed in range(3):
        w = world(seed=seed, realms=(key,))
        if key not in planes(w):
            continue
        p = planes(w)[key]
        sc = Scene(w, len(w.planes) - 1, 400, round(400 * p.partition.aspect))
        drawn = set(crossings(sc))
        for k, kind in p.borders.items():
            if kind is not Border.WALL and k not in drawn:
                x, y = sc.meeting[k]
                assert sc.shore[min(int(y), sc.h - 1), min(int(x), sc.w - 1)] < 0.02


def test_half_of_all_hells_are_fire():
    pals = registry.realms.get("hell")["palettes"]
    fire = sum(p["weight"] for p in pals if p["name"] in ("ember", "cinder"))
    assert 0.4 < fire / sum(p["weight"] for p in pals) < 0.6


def test_everyday_world_does_not_change():
    a, b = world(realms=()), world()
    look = lambda p: [(q.terrain, q.size, q.throne, q.start) for q in p.provinces]
    assert look(a.planes[0]) == look(b.planes[0])
    assert a.gates == [g for g in b.gates if not b.planes[g.plane_b].realm]


def test_same_seed_same_realm():
    kw = dict(seed=21, players=4, realms=ALL, realm_depth="wild")
    a, b = forge_one(MapConfig(**kw)), forge_one(MapConfig(**kw))
    see = lambda w: [(p.realm, [(q.name, q.terrain, q.garrison, q.sites, q.wealth) for q in p.provinces]) for p in w.planes[1:]]
    assert see(a) == see(b) and a.gates == b.gates


def test_different_seeds_are_different_realms():
    seen = [planes(world(seed=s, realms=("hell",), realm_depth="wild"))["hell"].realm for s in range(12)]
    plans = {(r["shape"], r["pattern"], tuple(r["twists"]), tuple(r["hosts"]), r["colours"]["name"]) for r in seen}
    assert len(plans) >= 10 and len({r["shape"] for r in seen}) >= 3


def test_guardian_names_are_unique_creatures_only_once():
    """The game moves a unique creature instead of making a second one."""
    assert not {"Arch Devil", "Ice Devil", "Lord of Hell", "Void Flame", "Fay"} & set(ingredients()["units"])


# -- fairness ------------------------------------------------------------------------------

@pytest.mark.parametrize("seed", range(6))
def test_nations_are_equally_far_and_meet_equal_guards(seed):
    w = world(seed=seed, players=2 + seed, realm_depth="wild")
    for v in views(EvalContext(w)):
        assert np.isfinite(v.reach).all() and np.ptp(v.reach) <= 3.5
        assert len({round(sum(s.power for s in v.plane.provinces[q].garrison), 1) for _, q in v.gates}) == 1


def test_danger_makes_guards_stronger():
    power = [sum(s.power for p in planes(world(realm_danger=d))["hell"].provinces for s in p.garrison) for d in ("uneasy", "deadly", "doomed")]
    assert power[0] < power[1] < power[2]


def test_guards_are_as_strong_as_asked():
    """Squads are capped, so a host of small creatures must call up something bigger instead of falling short."""
    rng = np.random.default_rng(1)
    for key in ALL:
        for host in registry.realms.get(key)["rosters"]:
            for want in (30, 100, 200, 400):
                got = np.mean([G.muster(host, 2, want, rng)[0].power for _ in range(8)])
                assert 0.6 * want < got < 1.4 * want, (host["name"], want, got)


def test_hell_grows_worse_with_depth():
    p = planes(world())["hell"]
    by = {k: [sum(s.power for s in p.provinces[i].garrison) for i, t in p.realm["tiers"].items() if int(t) == k] for k in (0, 3)}
    assert not by[0] or np.mean(by[3]) > 2 * np.mean(by[0])


def test_void_shortcuts_are_shorter_than_walking():
    saved = [views(EvalContext(world(seed=s, realms=("void",))))[0].saved for s in range(6)]
    assert np.mean([s.mean() for s in saved]) > 1.5
    assert np.mean(np.concatenate(saved) > 0.5) > 0.8


def test_twin_halves_match():
    w = world(realms=("hell", "void"), symmetry="twin", realm_depth="wild")
    for p in planes(w).values():
        h = len(p.provinces) // 2
        for a, b in zip(p.provinces[:h], p.provinces[h:]):
            assert (a.terrain, a.size, a.wealth, a.sites, a.throne) == (b.terrain, b.size, b.wealth, b.sites, b.throne)
            assert [s.units for s in a.garrison] == [s.units for s in b.garrison]


def test_evaluator_reports_on_realms():
    keys = {m.key for m in evaluate(world()).metrics}
    assert {"realm_access_hell", "realm_access_void", "realm_shortcut_void", "realm_prize_hell"} <= keys
    assert not {k for k in {m.key for m in evaluate(world(realms=())).metrics} if k.startswith("realm")}


# -- recipes ---------------------------------------------------------------------------------

@pytest.mark.parametrize("change, words", [
    (dict(gulf="custard"), "gulf must be one of"),
    (dict(shapes={"blob": 1}), "'blob' not known"),
    (dict(twists={"long_bridge": 1}), "'long_bridge' not known"),
    (dict(label='Say "hi"'), "double quotes"),
    (dict(size=["a", 1]), "size needs a number"),
    (dict(extra=1), "unknown entry 'extra'"),
    (dict(rosters=[{"name": "x", "units": ["Impp"], "leaders": ["Imp"]}]), "'Impp' is not in the ingredient list"),
    (dict(story=["{name.__class__}"]), "may only use"),
    (dict(sites={"cellar": []}), "sites may have"),
])
def test_mistakes_are_explained(change, words):
    with pytest.raises(RecipeError, match=re.escape(words)):
        check(mine(**change), "mine")


def test_missing_part_and_wrong_shape():
    spec = mine()
    del spec["gulf"]
    with pytest.raises(RecipeError, match="'gulf' is missing"):
        check(spec, "mine")
    with pytest.raises(RecipeError, match="JSON object"):
        check(["hell"], "mine")
    with pytest.raises(RecipeError, match="known realms are"):
        check({"based_on": "nowhere"}, "mine")


def test_numbers_are_pulled_into_a_safe_range():
    got = check(mine(size=[-5, 900], wealth=1e9, guard=[0, 99]), "mine")
    assert got["size"] == [0.10, 0.60] and got["wealth"] == [1.5, 1.5] and got["guard"] == [0.4, 1.6]


def test_sites_forgive_a_missing_article():
    got = check({"based_on": "sky", "sites": {"heart": ["doom cloud"]}}, "mine")
    assert got["sites"]["heart"] == ["The Doom Cloud"]


def test_greedy_recipe_stays_fair_and_shares_the_map_with_its_parent():
    recipe = {"based_on": "hell", "label": "Greed", "size": [9, 9], "wealth": [50, 50], "guard": [0, 0]}
    w = forge_one(MapConfig(seed=4, players=5, realms=["hell"], realm_recipe=recipe))
    assert set(planes(w)) == {"hell", "custom"}
    for v in views(EvalContext(w)):
        assert np.ptp(v.reach) <= 3.5
    assert planes(w)["hell"].realm["colours"] != planes(w)["custom"].realm["colours"]


def test_documented_recipe_works():
    from pathlib import Path
    text = (Path(__file__).parents[2] / "docs" / "map-maker" / "realms.md").read_text(encoding="utf-8")
    recipe = json.loads(re.search(r"```json\n(.*?)```", text, re.S)[1])
    w = forge_one(MapConfig(seed=6, players=3, realm_recipe=recipe))
    assert planes(w)["custom"].realm["label"] == "The Drowned Hell" and set(TWISTS) <= set(re.findall(r"`(\w+)`", text))


def test_config_refuses_bad_realms():
    for bad in (dict(realms=["narnia"]), dict(realms="hell"), dict(realm_recipe={"based_on": "nowhere"})):
        with pytest.raises(ConfigError):
            MapConfig(**bad).validate()


def test_a_realm_plugin_is_one_json_file(tmp_path):
    (tmp_path / "test_frost.json").write_text(json.dumps({"based_on": "hell", "label": "Frost"}))
    try:
        assert load_realms(tmp_path) == ["test_frost"]
        assert "test_frost" in planes(world(realms=("test_frost",)))
    finally:
        registry.realms._items.pop("test_frost", None), registry.realms._info.pop("test_frost", None)
    (tmp_path / "test_frost.json").write_text('{"label": "half"}')
    with pytest.raises(RuntimeError, match="test_frost.json is not valid"):
        load_realms(tmp_path)


def test_surprise_worlds_use_realms_sometimes():
    got = [mix(s).realms for s in range(60)]
    assert 8 < sum(map(bool, got)) < 45


# -- painting ----------------------------------------------------------------------------------

@pytest.mark.parametrize("style", ["relief", "grim", "parchment", "storybook", "astral"])
@pytest.mark.parametrize("gulf", ["lava", "stars", "clouds", "mist", "water"])
def test_every_gulf_in_every_style(gulf, style):
    w = copy.copy(world(realms=("hell",)))
    p = copy.copy(w.planes[-1])
    p.realm = {**p.realm, "gulf": gulf}
    w.planes = [*w.planes[:-1], p]
    img = R.render(w, plane=len(w.planes) - 1, winter=False, width=300, style=style)
    assert img.shape[1] == 300 and img.max() <= 253 and img.std() > 12


# -- the game's files ------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def folder(tmp_path_factory):
    w = world(realms=tuple(ALL), province_px=90, winter=False, realm_depth="wild")
    return export(w, tmp_path_factory.mktemp("realms"), name="Realms").folder


def test_export_is_clean(folder):
    assert [str(p) for p in lint(folder)] == []


def test_orders_match_the_world(folder):
    w = world(realms=tuple(ALL), province_px=90, winter=False, realm_depth="wild")
    for n, p in enumerate(w.planes[1:], 2):
        text = (folder / f"Realms_plane{n}.map").read_text()
        assert text.count("\n#commander ") == sum(len(q.garrison) for q in p.provinces)
        assert text.count("\n#knownfeature ") == sum(len(q.sites) for q in p.provinces)


@pytest.mark.parametrize("old, new, code", [
    (r"\n#land \d+", "\n#land 999", "land-range"),
    (r"\n#population \d+", "\n#population 60000", "population-range"),
    (r"\n#units \d+", "\n#units 900", "squad-size"),
    (r"\n#comname \"[^\"]+\"", "\n#comname \"" + "x" * 40 + "\"", "long-name"),
])
def test_linter_catches_bad_orders(folder, tmp_path, old, new, code):
    import shutil
    d = tmp_path / "Realms"
    shutil.copytree(folder, d)
    f = d / "Realms_plane2.map"
    text = f.read_text()
    assert re.search(old, text)
    f.write_text(re.sub(old, new, text, count=1), newline="\n")
    assert code in {p.code for p in lint(d)}


@pytest.mark.game
@pytest.mark.skipif(install.find_install() is None, reason="Dominions 6 is not installed")
@pytest.mark.skipif(not run_game.pretender_files(), reason="no saved pretender to play with")
def test_real_game_plays_a_map_with_realms(folder):
    r = run_game.check_in_game(folder, turns=1, players=4)
    assert r.ok and r.stage_reached == "hosted", r.reason