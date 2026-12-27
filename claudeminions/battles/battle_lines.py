"""How the two armies line up, and what the orders mean.

The rules were measured in the game itself, with staged fights in which a blessing makes it print every soldier's square (see
scripts/stage_battle.py). Squads line up in fixed patterns, square by square, in the order of their numbers. How far a foe is, the game reckons as
the squares ahead and half the squares sideways. A square holds soldiers of ten points of size together, all of one side. How they walk from
there is in walked_battle.py.
"""
from __future__ import annotations

from collections.abc import Iterator

import numpy as np

LONG, WIDE = 100, 50                    # squares of a battlefield
ATTACK, HOLD, FIRE = 12, 13, 4          # as the log numbers them
TOLD = {0: ATTACK, 1: ATTACK, 2: FIRE, 3: ATTACK, 6: HOLD, 9: FIRE, 11: HOLD}   # from the order that a squad was given in the turn file
WAIT = 16                               # the moment when those who hold may go
STEP = 0.078                            # squares a soldier covers in a moment for each point of speed, about
ROOM = 10                               # points of size that fit in one square
ASIDE = 6                               # how far from its spot a squad can start when that is crowded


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
            for man in men:                                     # those told to stand on one spot share it while there is room
                free = np.argwhere(room >= min(sizes[man], ROOM))
                put(man, *free[np.abs(free - (x, y)).max(1).argmin()].tolist())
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
