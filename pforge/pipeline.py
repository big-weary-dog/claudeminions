"""From settings to a finished world: run the stages, judge the results, keep the best."""
from __future__ import annotations

import importlib.util
from typing import Callable

from .bootstrap import bootstrap
from .core import registry
from .core.config import MapConfig
from .core.field import rng_for
from .core.model import World
from .gen.check import problems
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


class ForgeError(RuntimeError):
    """No valid world came out. The message says why, in words a player can act on."""


def mix(seed: int, **fixed) -> MapConfig:
    """'Surprise me': a varied, playable set of settings from a seed. Anything passed
    in *fixed* (players, theme, ...) is kept as given."""
    bootstrap()
    rng = rng_for(seed, "mix")
    pick = lambda xs, p=None: xs[int(rng.choice(len(xs), p=p))]
    c: dict = {"seed": int(seed)}
    c["players"] = pick([2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 14, 16], [.05, .05, .11, .09, .16, .08, .15, .06, .1, .08, .04, .03])
    c["provinces_per_player"] = int(rng.integers(11, 21))
    known = registry.landforms.names()
    c["landform"] = "uncharted" if rng.random() < 0.45 else pick(known)
    c["layout"] = pick(registry.layouts.names())
    c["theme"] = "mingled" if rng.random() < 0.35 else pick(registry.themes.names())
    c["style"] = pick(registry.styles.names())
    c["wrap"] = pick(["both", "horizontal", "none"], [.7, .15, .15])
    c["mountains"], c["rivers"] = round(float(rng.uniform(0.4, 1.9)), 1), round(float(rng.uniform(0.3, 2.0)), 1)
    c["roads"], c["aspect"] = round(float(rng.uniform(0, 1.0)), 1), round(float(rng.uniform(1.2, 2.1)), 1)
    c["underworld"] = bool(rng.random() < 0.35)
    c["underworld_size"] = round(float(rng.uniform(0.2, 0.55)), 2)
    c["cap_ring"] = pick([5, 6], [.8, .2])
    c.update(fixed)
    n = c["players"]
    if "symmetry" not in fixed:
        c["symmetry"] = "twin" if n % 2 == 0 and rng.random() < 0.15 and not any(
            fixed.get(k, 0) % 2 for k in ("water_players", "cave_players")) and not fixed.get("nations") else "none"
    even = 2 if c["symmetry"] == "twin" else 1
    if not c.get("nations"):
        if "water_players" not in fixed:
            c["water_players"] = int(rng.integers(0, n // 4 + 1)) // even * even
        if "cave_players" not in fixed:
            c["cave_players"] = int(rng.integers(0, n // 5 + 1)) // even * even if c["underworld"] else 0
    if "team_size" not in fixed and n >= 4 and n % 2 == 0 and rng.random() < 0.12:
        c["team_size"] = 2
    # Rolled last, so that worlds without realms come out as they did before there were any.
    if "realms" not in fixed:
        pool = registry.realms.names()
        c["realms"] = sorted(rng.choice(pool, int(rng.integers(1, min(3, len(pool)) + 1)), replace=False).tolist(), key=pool.index) if rng.random() < 0.4 else []
    for k, xs, p in (("realm_danger", ["uneasy", "deadly", "doomed"], [.3, .55, .15]), ("realm_depth", ["subtle", "rich", "wild"], [.15, .5, .35])):
        if k not in fixed:
            c[k] = pick(xs, p)
    return MapConfig.from_dict(c).validate()


def forge_one(config: MapConfig, seed: int | None = None) -> World:
    """Exactly the world this seed makes, unscored. Any fault is listed in its notes."""
    bootstrap()
    config = resolve(config.validate()).validate()
    world = _run(config, config.seed if seed is None else seed)
    world.notes += [f"INVALID: {p}" for p in problems(world)]
    return world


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
    best, best_rank, faults = None, None, []
    k = 0
    # Invalid worlds never count. If a whole batch fails, keep trying a little longer.
    while k < config.candidates or (best is None and k < config.candidates + 12):
        say(min(k / config.candidates, 0.99), f"Forging world {min(k + 1, config.candidates)} of {config.candidates}")
        world = _run(config, candidate_seed(config.seed, k))
        k += 1
        wrong = problems(world)
        if wrong:
            faults.append(wrong)
            continue
        rank = _judge(world)
        if best_rank is None or rank > best_rank:
            best, best_rank = world, rank
    if best is None:
        usual = max({f for w in faults for f in w}, key=lambda f: (sum(f in w for w in faults), f))
        raise ForgeError(f"No playable world fits these settings after {k} tries. The usual trouble: {usual}. "
                         "More provinces per player, a smaller ring or less water will help.")
    if sum(len(p.provinces) for p in best.planes) > 800:
        best.notes.append("Over 800 provinces: bigger than maps known to have been tried in the game.")
    say(1.0, f"Kept {best.name}")
    return best
