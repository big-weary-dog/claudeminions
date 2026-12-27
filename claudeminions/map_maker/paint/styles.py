"""Render styles. To add one: subclass Style, change colours or layers, register it.

    @styles.register("mine", label="Mine", help="What it looks like.")
    class Mine(Style):
        own = {"grass": "ff00ff"}
        saturation = 1.3
"""
from __future__ import annotations

import inspect

import numpy as np

from ..world import registry
from . import hand_drawn_layers as D, layers as L, realm_scenery
from .image_tools import F
from .palettes import merged


class Style:
    own: dict = {}              # colours this style insists on, over the theme's mood
    layers = (L.ground, L.farmland, L.mountains, L.swamp, L.embers, L.snowfall, L.sunlight, L.caverns, L.sea, L.rivers,
              L.roads, L.borders, L.flora, L.pass_marks, L.landmarks, L.lamplight, L.grade)
    # knobs the standard layers read
    relief = 1.0                # strength of light and shade
    sun, shade = "fff6e0", "a9b4d6"
    border = 1.0                # border visibility
    foam = 1.0
    tree = 0.082                # tree width in provinces
    scrub = 1.0                 # loose trees outside forests
    outline = 0.0               # ink round sprites, in sprite widths
    dead = 0.0                  # share of bare trees
    conifer_line = -0.10        # colder than this grows conifers
    landmark = 1.0
    glow = 0.40                 # light thrown by fungi and crystals
    tufts = 1.0                 # grass tufts on open plains
    sculpt = True               # carve mountains into the ground; False when peaks are drawn as symbols
    pen, peak_lum, reed_lum, coast_px, wash = 0.030, 1.0, 1.0, 3.0, 0.8      # for the drawn styles
    hush = 0.8                  # how firmly to hush the ground where the game writes names
    name_lum = 0.44             # ground brighter than this is hushed where the game writes names
    saturation, contrast, exposure, tint = 1.08, 0.16, 1.0, "ffffff"

    def colours(self, scene) -> dict:
        cache = scene.__dict__.setdefault("_colours", {})
        if type(self) not in cache:
            c = merged(self.own, scene.theme)
            cache[type(self)] = realm_scenery.colours(self, scene, c) if scene.realm else c
        return cache[type(self)]

    def paint(self, scene) -> np.ndarray:
        img = np.zeros((scene.h, scene.w, 3), F)
        for layer in realm_scenery.layers_for(self) if scene.realm else self.layers:
            img = layer(self, scene, img)
        return img


def make(name: str) -> Style:
    entry = registry.styles.get(name)
    return entry() if inspect.isclass(entry) else entry


styles = registry.styles


@styles.register("relief", label="Painted Relief", replace=True,
                 help="A living world seen from on high: carved mountains, deep forests, glittering shallows.")
class Relief(Style):
    pass


@styles.register("grim", label="Grim Dark", replace=True,
                 help="A dying world under a bruised sky. Ash, embers, dead trees and cold black water.")
class Grim(Style):
    own = {"sea0": "5a7276", "sea1": "3c5562", "sea2": "263a48", "deep": "141e2a", "kelp": "26392f", "gorge": "2a3340", "foam": "9aa09a",
           "river": "2f4450", "sand": "6f6558"}
    relief = 1.25
    sun, shade = "f4dcc0", "5f6788"
    saturation, contrast, exposure, tint = 0.62, 0.28, 0.88, "f2e8ee"
    dead, foam, border = 0.42, 0.55, 1.25


@styles.register("parchment", label="Old Parchment", replace=True,
                 help="A cartographer's treasure: brown ink and thin washes on aged vellum, with monsters in the margins.")
class Parchment(Style):
    own = {"paper": "d3bb8d", "paper2": "b4955f", "ink": "35230f", "border": "8c2f1c", "seawash": "b2d6e6", "seawash2": "86b4d0",
           "river": "6f949c", "road": "d9c394", "pass": "f0dcae", "rock": "d2bd95", "highland": "cdb684", "snow": "ece4d0", "ice": "c3cfc8",
           "leaf": ["9aa268", "a8a666", "8c9a62", "b0a86c"], "needle": ["84946a", "7a8c66", "90996c"], "palm": ["a6a465", "98a060"],
           "reed": "6f6a3a", "waste2": "c09a63", "stone": "d8c8a0", "gold": "cf9f3a", "hedge": "8a6b3c",
           "farm": ["d8b765", "cbb06a", "bfae6c", "d2a860", "b9a662", "dcc37c"],
           "wash_plains": "d9d6a0", "wash_farm": "ecd28a", "wash_forest": "a3b47c", "wash_highland": "cfae7c", "wash_mountain": "bfa78c",
           "wash_swamp": "9fae92", "wash_waste": "e8b678", "wash_cave": "cdb48c", "wash_cave_forest": "9fc0a0", "wash_cave_swamp": "9fb8c0",
           "wash_cave_waste": "e09a70", "wash_cave_highland": "c4a982", "cavelight": "fff0d8"}
    layers = (D.paper, D.washes, L.farmland, D.ink_ground, D.ink_sea, D.coast_ink, D.ink_rivers, D.ink_roads, D.ink_borders, D.curiosities,
              D.ink_flora, L.pass_marks, L.landmarks, L.grade)
    sculpt, outline, pen, tree, scrub = False, 0.045, 0.030, 0.090, 0.5
    saturation, contrast, name_lum, hush = 0.95, 0.10, 0.58, 0.32
    peak_lum, reed_lum, coast_px, wash, glow = 1.0, 0.8, 3.4, 0.85, 0.08


@styles.register("storybook", label="Storybook", replace=True,
                 help="Bright, bold and playful. Plump trees, inked peaks and candy-blue seas.")
class Storybook(Style):
    own = {"ink": "2a2438", "border": "4a3a4a", "borderline": "fff3cf", "foam": "f4fbf6", "road": "f2d9a0"}
    layers = (L.ground, L.farmland, L.swamp, L.embers, L.snowfall, L.sunlight, L.caverns, D.toon_sea, D.coast_ink, L.rivers, L.roads,
              L.borders, D.ink_flora, L.pass_marks, L.landmarks, L.lamplight, L.grade)
    sculpt, relief, outline, pen, tree = False, 0.55, 0.050, 0.036, 0.118
    saturation, contrast, exposure, border, coast_px = 1.38, 0.10, 1.05, 1.1, 3.6
    peak_lum, scrub, name_lum, hush = 1.12, 1.0, 0.50, 0.6


@styles.register("astral", label="Astral Chart", replace=True,
                 help="The world as the gods see it: glowing contours on dark glass, adrift among the stars.")
class Astral(Style):
    own = {"void": "070818", "nebula": "7a2f9c", "nebula2": "1f5fb0", "glass": "0b0f20", "shoreglow": "5fd8ff", "borderglow": "a9b6e8"}
    layers = (D.firmament, D.sea_glyphs, D.contours, D.neon_edges, D.star_sites, L.grade)
    saturation, contrast, name_lum, hush = 1.15, 0.12, 0.34, 0.7
