"""How soldiers move in a battle: each one by the game's own orders, held to what the game measured.

The rules were measured in the game itself, with staged fights in which a blessing makes it print every soldier's square (see
scripts/staged.py). Squads line up in fixed patterns, square by square, in the order of their numbers. They march as one block, and only
in eight directions: straight ahead until the foe is well off to the side, then slantwise. How far a foe is, the game reckons as the squares
ahead and half the squares sideways. Every squad has an order, and the log repeats it with the soldier they go for:
hold (they stand for two rounds and then attack), attack (walk at the nearest foe) and fire (walk until the foe is in range, then stand).
A square holds soldiers of ten points of size together, all of one side: who finds it full goes around or waits. A foe who runs away
counts as 50 squares farther, so others are gone for first. A broken squad runs for its own side. Commanders keep behind their men.
On top of that every squad is steered, gently and never faster than it can walk, to where the measured distances and landings put it.
"""
from __future__ import annotations

from collections.abc import Iterator

import numpy as np
from scipy.spatial import cKDTree

LONG, WIDE = 100, 50                    # squares of a battlefield
ATTACK, HOLD, FIRE = 12, 13, 4          # as the log numbers them
TOLD = {0: ATTACK, 1: ATTACK, 2: FIRE, 3: ATTACK, 6: HOLD, 9: FIRE, 11: HOLD}   # from the order that a squad was given in the turn file
WAIT = 16                               # the moment when those who hold may go
STEP = 0.078                            # squares a soldier covers in a moment for each point of speed
REACH = 1.2                             # how near a foe has to be to strike them
PULL, ALONE = 0.4, 0.4                  # how hard a measured distance pulls on the squads, and on the two soldiers themselves
ROOM = 10                               # points of size that fit in one square
EDGE = 0.06                             # how far inside its square a soldier stays
PARTS = 2                               # steps in a moment
STEER = 0.4                             # how much of the way to the measured place a squad makes up in a moment
RUNS = 50
ASIDE = 6                               # how far from its spot a squad can start when that is crowded
SINCE, FULL = 16, 28                    # by the rules alone they are right for so long; then what was measured counts more and more
SLACK, LOOSE = 1.0, 1.5                 # squares that a measured distance, and a measured place, may be off before they pull at all
MEETS = 1.5                             # how near a foe has to be to stop those who just walk ahead
SLANT = 0.414                           # from this much sideways for each square ahead, a soldier steps slantwise


def ruler(off: np.ndarray) -> np.ndarray:
    """How far the game says it is: what lies ahead, and half of what lies sideways. (It adds 0, 1 or 2 by chance.)"""
    return np.abs(off[..., 0]) + np.abs(off[..., 1]) / 2


def pattern(formation: int, side: int = 1, odd: bool = False) -> Iterator[tuple[int, int]]:
    """The squares that a squad fills, one after the other, from its middle. 0 box, 1 line, 2 sparse line, 3 skirmish, 4 double line.

    A box winds outward, six squares deep at most and then only wider. Skirmishers use every other square of it: the *odd* ones, or the even.
    """
    yield 0, 0
    if formation in (1, 2, 4):
        if formation == 4:
            yield -side, 0
        for r in range(1, WIDE):
            step = r * 2 if formation == 2 else r
            for y in (step, -step):
                yield 0, y
                if formation == 4:
                    yield -side, y
        return
    for r in range(1, WIDE):
        if r <= 3:
            deep = 2 if r == 3 else r
            ring = [(x, -r) for x in range(1 - r, r)] + [(-r, y) for y in range(-r, r + 1)] + [(x, r) for x in range(1 - r, r)]
            ring += [(r, y) for y in range(-r, r + 1)] if deep == r else []
        else:
            ring = [(x, -r) for x in range(-3, 3)]
        yield from ((x, y) for x, y in ring if formation != 3 or (x + y) % 2 == odd)
    for r in range(4, WIDE):
        yield from ((x, r) for x in range(-3, 3) if formation != 3 or (x + r) % 2 == odd)


def deploy(squads: list[dict], members: list[np.ndarray], sizes: np.ndarray, first: dict[int, tuple] | None = None) -> np.ndarray:
    """Everyone's first square, as the game fills them: the commanders, and then squad after squad, man after man.

    A squad whose middle is taken starts from a free square beside it, and fills what is free around that.
    Which one is up to chance. *first* has the squad's first distance, to help tell: squad -> (soldier they go for, distance).
    """
    if first:
        guess = deploy(squads, members, sizes)
        first = {i: (guess[foe], gap) for i, (foe, gap) in first.items()}
    here = np.zeros((len(sizes), 2))
    room = np.full((LONG, WIDE), float(ROOM))                   # what is free in every square, in points of size
    held = np.zeros((LONG, WIDE))
    inside = lambda x, y: 0 <= x < LONG and 0 <= y < WIDE                                               # noqa: E731

    def put(man: int, x: int, y: int) -> None:
        room[x, y] -= sizes[man]
        turn = held[x, y] * 2.4 + x
        held[x, y] += 1
        here[man] = x + 0.5 + 0.27 * np.cos(turn), y + 0.5 + 0.27 * np.sin(turn)

    for i, (s, men) in sorted(enumerate(zip(squads, members)), key=lambda p: not p[1][0]["chief"]):
        x, y = min(max(int(s["x"]), 0), LONG - 1), min(max(int(s["y"]), 0), WIDE - 1)
        if s["chief"]:
            for man in men:
                put(man, x, y)
            continue
        if not len(men):
            continue
        need = min(sizes[men[0]], ROOM)
        if room[x, y] < need:
            free = np.argwhere(room >= need)
            far = np.abs(free - (x, y)).max(1)
            score = far * 1.0
            if first and i in first:
                foe, gap = first[i]
                score = np.where(far <= ASIDE, far * 0.6 + np.abs(ruler(free + 0.5 - foe) - gap), 99 + far)
            x, y = free[score.argmin()].tolist()
        form, left = s["formation"], list(men)
        odd = (x + y) % 2 == 0
        if form == 3 and odd:                                   # the first stands in the middle, the others on the squares between
            put(left.pop(0), x, y)
        for n, (a, b) in enumerate(pattern(form, s["side"], odd)):
            at = x + a, min(max(y + b, 0), WIDE - 1) if form == 2 else y + b
            if form == 3 and odd and not n:
                continue
            while left and inside(*at) and room[at] >= min(sizes[left[0]], ROOM):
                put(left.pop(0), *at)
            if not left:
                break
        while left:                                             # more than the field is wide: wherever there is room
            free = np.argwhere(room >= min(sizes[left[0]], ROOM))
            put(left.pop(0), *free[(np.abs(free - (x, y)) * (4, 1)).sum(1).argmin()])
    return here


def _beyond(off: np.ndarray, slack: float) -> np.ndarray:
    """What is left of a way when *slack* squares of it do not matter."""
    far = float(np.hypot(*off))
    return off * max(0.0, far - slack) / max(far, 1e-6)


def _heading(off: np.ndarray) -> np.ndarray:
    """One of the eight ways that a soldier can step."""
    far = np.abs(off)
    way = np.sign(off) * (far > SLANT * far.max(-1, keepdims=True))
    return way / np.maximum(np.hypot(way[..., 0], way[..., 1]), 1)[..., None]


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
          gaps: list | None = None, seed: int = 7, steer: float | None = None,
          casts: np.ndarray | None = None, seen: list | None = None) -> np.ndarray:
    """Where every soldier is at every moment: (moments, soldiers, 2).

    *squads* have side (1 walks right, -1 left), told, broke, chief and range. *orders* has for each moment
    squad -> (order, squad they go for). *casts* has how near a squad's commander wants to be to cast, and *seen* the soldiers whose exact
    square the game told. *ways* is where the measurements put the middle of each squad, if there are any.
    """
    dice = np.random.default_rng(seed)
    many, last = len(squad_of), len(orders)
    side = np.array([s["side"] for s in squads])[squad_of]
    steer = STEER if steer is None else steer
    casts = np.zeros((last, len(squads))) if casts is None else casts
    speed = speeds * STEP
    chief = np.array([bool(s["chief"]) for s in squads])
    broke = np.array([last + 9 if s["broke"] is None else s["broke"] for s in squads])
    members = [np.flatnonzero(squad_of == i) for i in range(len(squads))]
    here = start.copy()
    now = np.array([TOLD.get(s["told"], ATTACK) for s in squads])
    goes, since = np.full(len(squads), -1), np.full(len(squads), -99)
    out = np.empty((last, many, 2), np.float32)
    pace = np.zeros((many, 2))
    aimed = {i for m in orders for i in m}                      # the others just walk ahead, and fight whom they meet
    late = dice.uniform(0, 3, many)                             # not all turn to run at once
    for t in range(last):
        out[t] = here
        for i, (order, foe) in orders[t].items():
            now[i], goes[i], since[i] = order, foe, t
        trust = min(1.0, max(0.0, (t - SINCE) / (FULL - SINCE)))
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
                way = squads[i]["side"]
                ahead = here[alive & (side == -way), 0] * way
                if i not in aimed and not squads[i]["guard"] and len(ahead) and ahead.max() > here[men[0], 0] * way:
                    want[men, 0] = way * (near[men] > MEETS)      # straight on, past whoever is not in the way
                elif gap.min() > 6:                             # still marching: all together, as the first of them goes at his foe
                    them = here[members[foe][alive[members[foe]]]] if foe >= 0 else here[:0]
                    lead = off[0]
                    if len(them):
                        lead = (them - here[men[0]])[ruler(them - here[men[0]]).argmin()]
                    want[men] = _heading(lead)
                else:                                           # each for themselves, until a foe is within reach
                    push = np.clip((np.minimum(gap, near[men]) - REACH) / 1.5, 0, 1)
                    want[men] = off / np.maximum(gap, 0.1)[:, None] * push[:, None]
            for i, near_to in enumerate(casts[t]):              # who has a spell to cast walks up until it reaches
                if near_to and len(men := members[i][firm[members[i]]]) and near[men[0]] > near_to:
                    want[men] = _heading(aim[men] - here[men])
            want *= speed[:, None]
            if ways is not None:                                # towards the place that was measured
                for i, men in enumerate(members):
                    men = men[alive[men] & ~running[men]]
                    if len(men) and not (now[i] == HOLD and t < WAIT):
                        want[men] += np.clip(_beyond(ways[t, i] - here[men].mean(0), LOOSE) * steer * trust, -0.8, 0.8)
            run = alive & running
            want[run, 0] = -side[run] * speed[run]
            want[run, 1] = 0
            if ways is not None:
                for i in np.flatnonzero(broke <= t):
                    men = members[i][run[members[i]]]
                    if len(men):
                        want[men] += np.clip(_beyond(ways[t, i] - here[men].mean(0), LOOSE) * steer * trust * 0.6, -0.7, 0.7)
            fast = np.hypot(want[:, 0], want[:, 1])
            want *= np.minimum(1, speed * 1.25 / np.maximum(fast, 1e-6))[:, None]
            if ways is not None and trust and gaps[t]:                    # the two soldiers whose distance was measured, and their squads with them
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
                        other = men[ruler(here[men] - here[one]).argmin()]
                    line = here[other] - here[one]
                    long = max(float(ruler(line)), 0.2)
                    off = np.clip(long - gap, -8, 8)
                    move = line / long * np.sign(off) * max(0.0, abs(off) - SLACK) * trust
                    pull[i] += move
                    pull[j] -= move
                    count[i] += 1
                    count[j] += 1
                    own[one] = move * ALONE
                    own[other] = -move * ALONE
                pull = np.clip(pull / np.maximum(count, 1)[:, None] * PULL, -1.2, 1.2)
                if t < WAIT:
                    pull[(now == HOLD) | chief] = 0
                    own[((now == HOLD) | chief)[squad_of]] = 0
                want += (pull[squad_of] + own) * alive[:, None]
                fast = np.hypot(want[:, 0], want[:, 1])
                want *= np.minimum(1, speed * 1.6 / np.maximum(fast, 1e-6))[:, None]
            if seen is not None:                                # the game told exactly where they are
                for man, x, y in seen[t]:
                    off = np.array((x, y)) - here[man]
                    want[man] = off * min(1, 1.5 / max(float(np.hypot(*off)), 0.1))
            pace += (want - pace) * 0.7                         # nobody starts or stops on the spot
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
