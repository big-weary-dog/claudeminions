"""How soldiers move in a battle: each one by the game's own orders, held to what the game measured.

The rules are read off the logs of real battles. Every squad has an order, and the log repeats it with the soldier they go for:
hold (they stand for two rounds and then attack), attack (walk at the nearest foe) and fire (walk until the foe is in range, then stand).
A square holds soldiers of ten points of size together, all of one side: who finds it full goes around or waits. A foe who runs away
counts as 50 squares farther, so others are gone for first. A broken squad runs for its own side. Commanders keep behind their men.
On top of that every squad is steered, gently and never faster than it can walk, to where the measured distances and landings put it.
"""
from __future__ import annotations

import numpy as np
from scipy.spatial import cKDTree

LONG, WIDE = 100, 50                    # squares of a battlefield
ATTACK, HOLD, FIRE = 12, 13, 4          # as the log numbers them
TOLD = {0: ATTACK, 1: ATTACK, 2: FIRE, 3: ATTACK, 6: HOLD, 9: FIRE, 11: HOLD}   # from the order that a squad was given in the turn file
WAIT = 15                               # the moment when those who hold may go
STEP = 0.112                            # squares a soldier covers in a moment for each point of speed
REACH = 1.2                             # how near a foe has to be to strike them
PULL, ALONE = 0.6, 0.6                  # how hard a measured distance pulls on the squads, and on the two soldiers themselves
ROOM = 10                               # points of size that fit in one square
EDGE = 0.06                             # how far inside its square a soldier stays
PARTS = 2                               # steps in a moment
STEER = 0.4                             # how much of the way to the measured place a squad makes up in a moment
RUNS = 50


def slots(count: int, size: float, formation: int) -> np.ndarray:
    """Places in a squad, (ahead, across) from its middle, the front rank first."""
    room = 0.36 + 0.1 * size                                    # a square holds about three men
    if formation in (1, 2, 4):                                  # lines
        room, ranks = room * (1.5 if formation == 2 else 1), 4 if formation == 4 else 2
        wide = min(max(1, -(-count // ranks)), int(30 / room))
    else:
        room *= 1.7 if formation == 3 else 1
        wide = max(1, round((count * 1.3) ** 0.5))
    rank, place = np.divmod(np.arange(count), wide)
    last = np.where(rank == rank.max(), count - rank.max() * wide, wide)
    out = np.c_[-rank * room, (place - (last - 1) / 2) * room]
    out[:, 0] -= out[:, 0].mean()
    return out


def deploy(squads: list[dict], members: list[np.ndarray], sizes: np.ndarray, dies: np.ndarray) -> np.ndarray:
    """Everyone's first place. Squads told to stand on one spot do not stand side by side: they fill the free squares around it."""
    here = np.zeros((len(sizes), 2))
    room = np.full((LONG, WIDE), float(ROOM))                   # what is free in every square, in points of size
    xs, ys = np.meshgrid(np.arange(LONG) + 0.5, np.arange(WIDE) + 0.5, indexing="ij")
    held = np.zeros((LONG, WIDE))
    for s, men in sorted(zip(squads, members), key=lambda p: bool(p[0]["chief"])):
        order = men[np.argsort(dies[men], kind="stable")]       # those who fall first stood in front
        spots = slots(len(men), s["size"], s["formation"]) * (s["side"], 1) + (s["x"], s["y"])
        for man, (x, y) in zip(order, spots):
            far = (xs - x) ** 2 + (ys - y) ** 2 + np.where(room >= min(sizes[man], ROOM), 0, 1e6)
            at = np.unravel_index(far.argmin(), far.shape)
            room[at] -= sizes[man]
            turn = held[at] * 2.4 + at[0]
            held[at] += 1
            here[man] = xs[at] + 0.27 * np.cos(turn), ys[at] + 0.27 * np.sin(turn)
    return here


def _enter(here: np.ndarray, goal: np.ndarray, live: np.ndarray, side: np.ndarray, sizes: np.ndarray, near: np.ndarray) -> list[int]:
    """Move everyone from *here* towards *goal* by the rule of squares, and say who had to stop.

    A square holds soldiers of ten points of size together, and never both sides. Who finds one full goes around, or waits.
    """
    was, to = np.floor(here).astype(int), np.floor(goal).astype(int)
    full: dict[tuple, float] = {}
    owner: dict[tuple, int] = {}
    head: dict[tuple, int] = {}
    for k in live.tolist():
        at = was[k, 0], was[k, 1]
        full[at] = full.get(at, 0) + sizes[k]
        head[at] = head.get(at, 0) + 1
        owner[at] = side[k]
    moves = (was[live] != to[live]).any(1)
    here[live[~moves]] = goal[live[~moves]]
    movers, stopped = live[moves], []
    for k in movers[np.argsort(near[movers], kind="stable")].tolist():      # those in front first, so that the next can follow
        old, (gx, gy) = (int(was[k, 0]), int(was[k, 1])), goal[k].tolist()
        ways = []
        for cx in (old[0] - 1, old[0], old[0] + 1):
            for cy in (old[1] - 1, old[1], old[1] + 1):
                if 0 <= cy < WIDE:
                    nx, ny = min(max(gx, cx + EDGE), cx + 1 - EDGE), min(max(gy, cy + EDGE), cy + 1 - EDGE)
                    ways.append(((nx - gx) ** 2 + (ny - gy) ** 2, cx, cy, nx, ny))
        for _, cx, cy, nx, ny in sorted(ways):
            at = cx, cy
            if at != old:
                if head.get(at, 0) and (owner[at] != side[k] or full[at] + sizes[k] > ROOM):
                    continue
                full[old] -= sizes[k]
                head[old] -= 1
                full[at] = full.get(at, 0) + sizes[k]
                head[at] = head.get(at, 0) + 1
                owner[at] = side[k]
            here[k] = nx, ny
            if at != (to[k, 0], to[k, 1]):
                stopped.append(k)
            break
    return stopped


def _settle(out: np.ndarray, start: np.ndarray, dies: np.ndarray, side: np.ndarray, sizes: np.ndarray) -> np.ndarray:
    """The same paths, walked again by the rule of squares: smoothing them has put some soldiers into full ones."""
    here = start.copy()
    done = np.empty_like(out)
    for t in range(len(out)):
        live = np.flatnonzero(dies >= t)
        for _ in range(2):
            off = out[t] - here
            far = np.hypot(off[:, 0], off[:, 1])
            _enter(here, here + off * np.minimum(1, 0.95 / np.maximum(far, 1e-6))[:, None], live, side, sizes, far)
        cell = np.floor(here)
        done[t] = np.clip(here, cell + EDGE, cell + 1 - EDGE)
    return done


def march(squads: list[dict], squad_of: np.ndarray, dies: np.ndarray, orders: list[dict], ways: np.ndarray | None,
          speeds: np.ndarray, sizes: np.ndarray, start: np.ndarray,
          gaps: list | None = None, seed: int = 7,
          steer: float | None = None) -> np.ndarray:
    """Where every soldier is at every moment: (moments, soldiers, 2).

    *squads* have side (1 walks right, -1 left), told, broke, chief and range. *orders* has for each moment
    squad -> (order, squad they go for). *ways* is where the measurements put the middle of each squad, if there are any.
    """
    dice = np.random.default_rng(seed)
    many, last = len(squad_of), len(orders)
    side = np.array([s["side"] for s in squads])[squad_of]
    steer = STEER if steer is None else steer
    speed = speeds * STEP * dice.uniform(0.94, 1.06, many)
    chief = np.array([bool(s["chief"]) for s in squads])
    broke = np.array([last + 9 if s["broke"] is None else s["broke"] for s in squads])
    members = [np.flatnonzero(squad_of == i) for i in range(len(squads))]
    here = start.copy()
    now = np.array([TOLD.get(s["told"], ATTACK) for s in squads])
    goes, since = np.full(len(squads), -1), np.full(len(squads), -99)
    out = np.empty((last, many, 2), np.float32)
    pace = np.zeros((many, 2))
    late = dice.uniform(0, 3, many)                             # not all turn to run at once
    for t in range(last):
        out[t] = here
        for i, (order, foe) in orders[t].items():
            now[i], goes[i], since[i] = order, foe, t
        alive = dies > t
        if not alive.any():
            continue
        running = broke[squad_of] + late <= t
        firm = alive & ~running
        for _ in range(PARTS):
            want = np.zeros((many, 2))
            near = np.full(many, np.inf)
            aim = here.copy()
            for way in (1, -1):                                 # the nearest foe, those who still fight before those who run
                mine, foes = np.flatnonzero(firm & (side == way)), np.flatnonzero(alive & (side == -way))
                stand = foes[~running[foes]]
                pool = stand if len(stand) else foes
                if len(mine) and len(pool):
                    far, who = cKDTree(here[pool]).query(here[mine])
                    near[mine], aim[mine] = far, here[pool[who]]
            for i, men in enumerate(members):
                men = men[firm[men]]
                if not len(men) or chief[i]:
                    continue
                order = now[i] if not (now[i] == HOLD and t >= WAIT) else ATTACK
                if order == HOLD:
                    continue
                goal, foe = aim[men], goes[i]
                if foe >= 0 and t - since[i] <= 12:             # sent at a squad: that one, not whoever is nearest
                    them = members[foe][alive[members[foe]]]
                    if len(them):
                        goal = here[them][cKDTree(here[them]).query(here[men])[1]]
                off = goal - here[men]
                gap = np.hypot(off[:, 0], off[:, 1])
                if order == FIRE and gap.min() <= squads[i]["range"]:
                    continue
                if foe >= 0 and gap.min() > 6:                  # still marching: all together, towards the squad they were sent at
                    them = members[foe][alive[members[foe]]]
                    if len(them):
                        lead = here[them].mean(0) - here[men].mean(0)
                    else:
                        lead = off.mean(0)
                    want[men] = lead / max(np.hypot(*lead), 0.1)
                elif gap.min() > 6:
                    lead = off[gap.argmin()]
                    want[men] = lead / max(np.hypot(*lead), 0.1)
                else:                                           # each for themselves, until a foe is within reach
                    push = np.clip((np.minimum(gap, near[men]) - REACH) / 1.5, 0, 1)
                    want[men] = off / np.maximum(gap, 0.1)[:, None] * push[:, None]
            want *= speed[:, None]
            if ways is not None:                                # towards the place that was measured
                for i, men in enumerate(members):
                    men = men[alive[men] & ~running[men]]
                    if len(men):
                        want[men] += np.clip((ways[t, i] - here[men].mean(0)) * steer, -0.8, 0.8) * (1 + (now[i] == FIRE) * 0.5)
            run = alive & running
            want[run, 0] = -side[run] * speed[run]
            want[run, 1] = 0
            if ways is not None:
                for i in np.flatnonzero(broke <= t):
                    men = members[i][run[members[i]]]
                    if len(men):
                        want[men] += np.clip((ways[t, i] - here[men].mean(0)) * steer * 0.6, -0.7, 0.7)
            fast = np.hypot(want[:, 0], want[:, 1])
            want *= np.minimum(1, speed * 1.25 / np.maximum(fast, 1e-6))[:, None]
            if ways is not None and gaps[t]:                    # the two soldiers whose distance was measured, and their squads with them
                pull, count, own = np.zeros((len(squads), 2)), np.zeros(len(squads)), np.zeros((many, 2))
                for one, other, i, j, gap in gaps[t]:
                    if one < 0 or not alive[one]:
                        men = members[i][alive[members[i]]]
                        if not len(men):
                            continue
                        one = men[len(men) // 2]
                    if other < 0 or not alive[other]:
                        men = members[j][alive[members[j]]]
                        if not len(men):
                            continue
                        other = men[np.hypot(*(here[men] - here[one]).T).argmin()]
                    line = here[other] - here[one]
                    long = max(float(np.hypot(*line)), 0.2)
                    move = line / long * np.clip(long - gap, -8, 8)
                    pull[i] += move
                    pull[j] -= move
                    count[i] += 1
                    count[j] += 1
                    own[one] = move * ALONE
                    own[other] = -move * ALONE
                pull = np.clip(pull / np.maximum(count, 1)[:, None] * PULL, -1.2, 1.2)
                want += (pull[squad_of] + own) * alive[:, None]
                fast = np.hypot(want[:, 0], want[:, 1])
                want *= np.minimum(1, speed * 1.6 / np.maximum(fast, 1e-6))[:, None]
            pace += (want - pace) * 0.45                        # nobody starts or stops on the spot
            goal = here + np.where(alive[:, None], pace / PARTS, 0)
            live = np.flatnonzero(alive)
            pairs = cKDTree(here[live]).query_pairs(0.5, output_type="ndarray")
            if len(pairs):                                      # those in one square keep apart
                a, b = live[pairs[:, 0]], live[pairs[:, 1]]
                off = here[a] - here[b]
                gap = np.maximum(np.hypot(off[:, 0], off[:, 1]), 0.02)
                push = off / gap[:, None] * ((0.5 - gap) * 0.18)[:, None]
                shove = np.zeros_like(here)
                np.add.at(shove, a, push)
                np.add.at(shove, b, -push)
                goal += np.clip(shove, -0.12, 0.12)
            goal[:, 1] = np.clip(goal[:, 1], 0.5, WIDE - 0.5)
            stopped = _enter(here, goal, live, side, sizes, near)
            pace[stopped] *= 0.4
    if ways is not None:                                        # take out the small back and forth of being pulled
        for _ in range(3):
            out[1:-1] = (out[:-2] + 2 * out[1:-1] + out[2:]) / 4
        out = _settle(out, start, dies, side, sizes)
        for man in np.flatnonzero(dies < last):                 # the dead lie still
            out[dies[man]:, man] = out[dies[man], man]
    return out
