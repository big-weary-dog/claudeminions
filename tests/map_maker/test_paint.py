"""The painter: right size, same picture every time, seamless, and never pure white."""
from functools import lru_cache
from types import SimpleNamespace

import numpy as np
import pytest

from claudeminions.map_maker.startup import bootstrap

bootstrap()

from claudeminions.map_maker import paint as R  # noqa: E402
from claudeminions.map_maker.make_map import forge_one  # noqa: E402
from claudeminions.map_maker.paint import palettes  # noqa: E402
from claudeminions.map_maker.paint.image_tools import mix, noise, resize, smooth, tiled  # noqa: E402
from claudeminions.map_maker.paint.scene import Scene  # noqa: E402
from claudeminions.map_maker.world import registry  # noqa: E402
from claudeminions.map_maker.world.config import MapConfig  # noqa: E402

STYLES = ["relief", "grim", "parchment", "storybook", "astral"]
W = 360


@lru_cache(maxsize=None)
def world(**kw):
    return forge_one(MapConfig(**{"seed": 5, "players": 3, "provinces_per_player": 12, **kw}))


def caves():
    return world(underworld=True, cave_players=1)


def seam_ratio(img, axis):
    """Step across the wrapped edge, relative to an ordinary step between neighbouring lines."""
    a = np.moveaxis(img.astype(float), axis, 0)
    inside = np.abs(np.diff(a, axis=0)).mean(axis=(1, 2))
    return np.abs(a[0] - a[-1]).mean() / np.percentile(inside, 90)


def test_five_styles_are_registered():
    assert set(STYLES) <= set(registry.styles)


@pytest.mark.parametrize("plane", [0, 1])
@pytest.mark.parametrize("style", STYLES)
def test_every_style_paints_every_plane(style, plane):
    w = caves()
    for winter in (False, True):
        img = R.render(w, plane=plane, winter=winter, width=W, style=style)
        assert img.dtype == np.uint8 and img.shape == (round(W / w.planes[plane].partition.aspect), W, 3)
        assert img.max() <= 253
        assert img.std() > 12, "looks blank"


@pytest.mark.parametrize("style", STYLES)
def test_same_world_same_picture(style):
    w = world()
    assert np.array_equal(R.render(w, width=W, style=style), R.render(w, width=W, style=style))


@pytest.mark.parametrize("style", STYLES)
def test_wrapped_edges_are_seamless(style):
    img = R.render(world(), width=600, style=style)
    for axis in (0, 1):
        assert seam_ratio(img, axis) < 1.6


def test_seam_check_notices_a_real_seam():
    img = R.render(world(), width=600)
    assert seam_ratio(img[:200], 0) > 1.6


@pytest.mark.parametrize("wrap", ["horizontal", "none"])
def test_unwrapped_maps_paint(wrap):
    img = R.render(world(wrap=wrap), width=W)
    assert img.shape[1] == W and img.max() <= 253


def test_image_size_follows_detail_within_limits():
    w = world()
    h, wd = R.image_size(w)
    assert h >= 256 and wd <= 4000
    assert abs(wd / h - w.planes[0].partition.aspect) < 0.02
    assert abs(w.planes[0].partition.spacing * h - w.config.province_px) < 3 or h == 256 or wd >= 3990
    big = R.image_size(world(province_px=260))
    assert big[0] > h


def test_exact_size_on_request():
    assert R.render(world(), width=320, height=256).shape == (256, 320, 3)
    assert R.render(world(), height=256).shape[0] == 256


def test_winter_is_whiter():
    w = world()
    grey = lambda im: (im.min(axis=2) > 130).mean()
    assert grey(R.render(w, winter=True, width=W)) > grey(R.render(w, width=W)) + 0.1


def test_styles_and_moods_look_different():
    w = world()
    pics = [R.render(w, width=W, style=s).astype(float) for s in STYLES]
    for i, a in enumerate(pics):
        for b in pics[i + 1:]:
            assert np.abs(a - b).mean() > 8
    moods = [R.render(world(theme=t), width=W).reshape(-1, 3).mean(0) for t in ("classic", "cinderlands", "burning_sands")]
    assert np.abs(moods[0] - moods[1]).max() > 6 and np.abs(moods[0] - moods[2]).max() > 6


@pytest.mark.parametrize("theme", sorted(registry.themes))
def test_every_theme_paints(theme):
    assert R.render(world(theme=theme), width=300).std() > 12


@pytest.mark.parametrize("landform", sorted(registry.landforms))
def test_every_landform_paints(landform):
    assert R.render(world(landform=landform, theme="mingled"), width=300).std() > 12


def test_twin_halves_match():
    w = world(symmetry="twin", players=4)
    img = R.render(w, width=600).astype(float)
    sc = Scene(w, 0, *img.shape[:2])
    n = sc.n
    tone = np.stack([np.bincount(sc.lab.ravel(), img[..., k].ravel(), n) for k in range(3)], 1) / np.bincount(sc.lab.ravel(), minlength=n)[:, None]
    gap = np.abs(tone - np.roll(tone, n // 2, 0)).mean()
    other = np.abs(tone - np.roll(tone, n // 4, 0)).mean()
    assert gap < 12 and gap < 0.6 * other


def test_blended_palettes():
    theme = lambda pal: SimpleNamespace(palette=pal)
    a = palettes.merged({}, theme({"mood": "temperate", "blend": ["classic", "burning_sands"]}))
    plain = palettes.merged({}, theme({"mood": "temperate"}))
    assert a["grass"] != plain["grass"] and set(palettes.BASE) <= set(a)
    assert palettes.merged({}, theme({"blend": ["no such theme"]})) == palettes.BASE
    assert palettes.merged({}, theme({})) == palettes.BASE
    assert palettes.merged({}, theme({"colours": {"grass": "010203"}}))["grass"] == "010203"


def test_a_custom_style_needs_only_a_few_lines():
    class Pink(R.Style):
        own = {"grass": "ff66aa", "grass2": "ff66aa"}
    a, b = R.render(world(), width=W, style=Pink()), R.render(world(), width=W, style="relief")
    assert a[..., 0].mean() > b[..., 0].mean()


def test_overlays():
    w = world()
    img = R.render(w, width=W)
    before = img.copy()
    for layer in R.OVERLAYS:
        out = R.overlay(w, img, [layer])
        assert out.shape == img.shape and out.max() <= 253
        assert not np.array_equal(out, img), layer
    assert np.array_equal(img, before), "overlay must not touch the original"
    assert np.array_equal(R.overlay(w, img, []), img)
    with pytest.raises(ValueError, match="unknown overlay"):
        R.overlay(w, img, ["nope"])


def test_banded_maths_equals_plain_maths():
    rng = np.random.default_rng(1)
    a, t = rng.random((700, 500, 3), np.float32), rng.random((700, 500), np.float32)
    b = np.array([0.1, 0.5, 0.9], np.float32)
    assert np.array_equal(mix(a, b, t), a + (b - a) * t[..., None])
    x = np.clip((t - 0.2) / 0.5, 0, 1)
    assert np.allclose(smooth(t, 0.2, 0.7), x * x * (3 - 2 * x), atol=1e-6)
    assert np.array_equal(tiled(np.add, a, b), a + b)


def test_noise_and_resize_wrap():
    n = noise(np.random.default_rng(3), 200, 320, 4, 4)
    assert n.shape == (200, 320) and np.abs(n).max() < 1.6
    assert np.abs(n[0] - n[-1]).mean() < 2 * np.abs(np.diff(n, axis=0)).mean()
    up = resize(n[::4, ::4], 200, 320)
    assert np.abs(up[:, 0] - up[:, -1]).mean() < 0.1
