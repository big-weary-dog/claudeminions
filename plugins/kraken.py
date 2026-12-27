"""Landform: a drowned god lies under the world, and the sea fills its outline.

A landform returns elevation. Only high versus low matters: the map maker picks the
sea level itself so the right share of provinces floods.
"""
import numpy as np

from claudeminions.map_maker.world.noise import Field, normalise
from claudeminions.map_maker.world.registry import landforms


@landforms.register("kraken", label="The Sleeping Kraken", water=0.30,
                    help="Eight curling arms of sea reach out from one drowned god. Everyone has a coast.")
def kraken(ctx):
    x, y = ctx.xy()
    dx, dy = (x - ctx.aspect / 2) / ctx.aspect * 1.5, y - 0.5
    r = np.hypot(dx, dy)
    curl = 0.8 * np.sin(7 * r) + 0.5 * ctx.noise("kraken-curl", 3, 3).data
    angle = np.arctan2(dy, dx) + curl
    to_arm = np.maximum(r, 0.03) * np.abs(np.sin(4 * angle)) / 4      # distance to the nearest arm
    arm_width = 0.055 * np.clip(1.15 - r / 0.75, 0.15, 1)              # arms taper towards the tips
    head = np.clip(r / 0.15, 0, 1.5)
    land = np.minimum(np.clip(to_arm / arm_width, 0, 1.5), head) + 0.22 * ctx.noise("kraken-shore", 5, 4).data
    return Field(normalise(ctx.symmetrise(Field(land, ctx.aspect)).data) * 2 - 1, ctx.aspect)
