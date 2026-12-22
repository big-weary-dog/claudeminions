"""From settings to a finished world: run the stages, judge the results, keep the best."""
from __future__ import annotations

import importlib.util
from typing import Callable

from .bootstrap import bootstrap
from .core import registry
from .core.config import MapConfig
from .core.field import rng_for
from .core.model import World
from .gen.context import Context
from .gen.slots import resolve

Progress = Callable[[float, str], None]


def candidate_seed(seed: int, k: int) -> int:
    """Candidate 0 is the seed itself, so a winner can be reproduced with candidates=1."""
    return seed if k == 0 else int(rng_for(seed, "candidate", k).integers(0, 2**31 - 1))


def ordered_stages() -> list[tuple[str, Callable]]:
    reg = registry.stages
    return [(n, reg.get(n)) for n in sorted(reg.names(), key=lambda n: (reg.info(n).get("order", 100), n))]


def _run(config: MapConfig, seed: int) -> World:
    ctx = Context.create(config, seed)
    for _, stage in ordered_stages():
        stage(ctx)
    return ctx.world()


def forge_one(config: MapConfig, seed: int | None = None) -> World:
    """One world from one seed, unscored."""
    bootstrap()
    config = resolve(config.validate()).validate()
    return _run(config, config.seed if seed is None else seed)


def _judge(world: World) -> tuple:
    if importlib.util.find_spec("pforge.evaluate") is None:
        return (0, 0.0)
    from .evaluate import evaluate
    world.scores = evaluate(world)
    return (-len(world.scores.hard_failures), world.scores.total)


def forge(config: MapConfig, progress: Progress | None = None) -> World:
    """Forge ``config.candidates`` worlds and return the best one, scored."""
    bootstrap()
    config = resolve(config.validate()).validate()
    say = progress or (lambda fraction, text: None)
    best, best_rank = None, None
    for k in range(config.candidates):
        say(k / config.candidates, f"Forging world {k + 1} of {config.candidates}")
        world = _run(config, candidate_seed(config.seed, k))
        rank = _judge(world)
        if best_rank is None or rank > best_rank:
            best, best_rank = world, rank
    say(1.0, f"Kept {best.name}")
    return best
