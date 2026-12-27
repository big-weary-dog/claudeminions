"""Checks a finished film against what the game allows, from nothing but the film itself.

It shares no code with whoever made the film. ``judge(film)`` counts every breach: nobody may jump, slide, hurry, share a square with a foe or
with more than ten points of size, act while walking or after death, strike someone out of reach, or fall to a blow from afar.
"""
from __future__ import annotations

from base64 import b64decode
from collections import Counter, defaultdict
from zlib import decompress

import numpy as np

LONG, WIDE, ROOM, FULL_TURN = 100, 50, 10, 10000


def unpack(text: str) -> list[int]:
    return np.frombuffer(decompress(b64decode(text)), "<i4").tolist()


def ways(film: dict) -> list[list[tuple]]:
    """For each soldier: (start, end, x, y, place) of every step, beginning with one of no length when they come. Time in tens of ticks."""
    raw, out, i = unpack(film["walk"]), [], 0
    for _ in film["men"]:
        t, x, y, place, n = raw[i:i + 5]
        i += 5
        way = [(t, t, x, y, place)]
        for _ in range(n):
            wait, dx, dy, place, long = raw[i:i + 5]
            i += 5
            t, x, y = t + wait, x + dx, y + dy
            way.append((t, t + long, x, y, place))
        out.append(way)
    return out


def oddities(film: dict) -> Counter:
    """What the rules allow but looks wrong, in how many of all soldiers' steps or moments."""
    out, men, types = Counter(), film["men"], film["types"]
    path, falls = ways(film), dict(film["falls"])
    raw = unpack(film["hits"])
    fights: dict[int, list] = defaultdict(list)
    for t, a, b in zip(raw[::3], raw[1::3], raw[2::3]):
        fights[a].append(t)
        fights[b].append(t)
    last = len(film["moments"])
    side = [film["squads"][q]["side"] for q, _ in men]
    spot = np.full((last, len(men), 2), -99)
    for k, way in enumerate(path):
        for (_, _, x0, y0, _), (go, _, x1, y1, _), (then, _, x2, y2, _) in zip(way, way[1:], way[2:]):
            out["steps"] += 1
            out["straight back again"] += (x0, y0) == (x2, y2) and then - go < 300
        starts, ends = np.array([w[0] for w in way]), falls.get(k, 10 ** 9)
        for t in range(-(-way[0][0] // 100), min(last, int(min(ends, 10 ** 8) // 100) + 1)):
            _, _, x, y, _ = way[int(np.searchsorted(starts, t * 100, "right")) - 1]
            if 0 <= x < LONG:
                spot[t, k] = x, y
    left = np.array([s == "attacker" for s in side])
    beside = np.zeros((last, len(men)), bool)
    for t in range(last):
        a, b = (np.flatnonzero(left == s) for s in (True, False))
        a, b = a[spot[t, a, 0] >= 0], b[spot[t, b, 0] >= 0]
        if len(a) and len(b):
            near = np.abs(spot[t, a][:, None] - spot[t, b][None]).max(2) <= 1
            beside[t, a], beside[t, b] = near.any(1), near.any(0)
    for k in range(len(men)):
        when = np.array(sorted(fights.get(k, [])))
        for t in np.flatnonzero(beside[:, k]).tolist():
            out["moments beside a foe"] += 1
            n = int(np.searchsorted(when, t * 100))
            near = [abs(v - t * 100) for v in when[max(0, n - 1):n + 1]]
            out["beside a foe for over a round without a blow"] += not near or min(near) > 750
    return out


def judge(film: dict) -> Counter:
    bad, men, types = Counter(), film["men"], film["types"]
    path, falls = ways(film), dict(film["falls"])
    side = [film["squads"][q]["side"] for q, _ in men]
    size = [min(types[k]["size"], ROOM) for _, k in men]
    events = []                                                 # (time, order within it, soldier, from, to)
    for k, way in enumerate(path):
        kind = types[men[k][1]]
        ends = falls.get(k, 10 ** 9)
        events.append((way[0][0] or -1, 1, k, None, way[0][2:4]))
        for (_, was, x, y, _), (go, done, a, b, _) in zip(way, way[1:]):
            far = max(abs(a - x), abs(b - y))
            if go < was:
                bad["a step before the last was over"] += 1
            if far == 0:
                bad["a step to nowhere"] += 1
            if far > 1 and not kind["flies"]:
                bad["a jump"] += 1
            need = FULL_TURN / kind["pace"] * (1.5 if a != x and b != y else 1) / 10
            if far == 1 and done - go < int(need):
                bad["faster than they can walk"] += 1
            if go > ends:
                bad["a step after death"] += 1
            events.append((go, 1, k, (x, y), (a, b) if 0 <= a < LONG else None))
            if not 0 <= b < WIDE or not -1 <= a <= LONG:
                bad["outside the field"] += 1
        if way[0][0] and not film["squads"][men[k][0]]["summoned"]:
            bad["came late without being summoned"] += 1
        if k in falls:
            events.append((ends, 3, k, way[-1][2:4], None))
    raw = unpack(film["hits"])
    swings: dict[int, list] = defaultdict(list)
    for t, a in zip(raw[::3], raw[1::3]):
        swings[a].append(t)
    for times in swings.values():                               # one blow a round, with each weapon
        times.sort()
        starts = [t for t, was in zip(times, [-999, *times]) if t - was > 100]
        bad["strikes again too soon"] += sum(b - a < 650 for a, b in zip(starts, starts[1:]))
    blows = list(zip(raw[::3], raw[1::3], raw[2::3]))
    events += [(t, 2, a, None, b) for t, a, b in blows]
    here: dict[tuple, set] = defaultdict(set)
    at: dict[int, tuple] = {}
    until = [0] * len(men)
    ends_at = [{w[0]: w[1] for w in way} for way in path]
    order = sorted(events, key=lambda e: e[:2])       # at one instant: steps, then blows, then deaths
    for n, (t, sort, k, old, new) in enumerate(order):
        if not n or order[n - 1][:2] != (t, sort):              # two can change places: all set out before any arrive
            for m in range(n, len(order)):
                if order[m][:2] != (t, sort):
                    break
                if order[m][3]:
                    here[order[m][3]].discard(order[m][2])
                    if sort != 2:
                        at.pop(order[m][2], None)
        if sort == 2:
            if k not in at or new not in at:
                bad["a blow by or at someone who is gone"] += 1
            elif max(abs(at[k][0] - at[new][0]), abs(at[k][1] - at[new][1])) > 1:
                bad["a blow out of reach"] += 1
            elif side[k] == side[new]:
                bad["a blow at a friend"] += 1
            if until[k] > t:
                bad["a blow while walking"] += 1
            continue
        if new:
            if any(side[j] != side[k] for j in here[new]):
                bad["in a square with a foe"] += 1
            here[new].add(k)
            at[k] = new
            until[k] = ends_at[k].get(t, 0)
            if sum(size[j] for j in here[new]) > ROOM:
                bad["too many in a square"] += 1
    return +bad
