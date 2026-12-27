"""A battle walked square by square, so that everything in it could happen in the game.

The log says who struck whom, who died, who broke and whom each squad was sent at, but hardly ever where. So this plays the battle through
with the game's own rules of movement (docs/dominions/battle-rules.md), and the log's blows and deaths are appointments: soldiers of those two types
have to stand next to each other by then. Nobody is ever pulled, smoothed or put anywhere. A soldier can only step to one of the eight
squares around, at their own speed, into a square with room and no foe in it; fliers can leap. Which of several equal soldiers strikes or
falls is not in the log in a way anyone could see, so it is whoever stands right. What cannot be kept is counted, not hidden.
"""
from __future__ import annotations

from bisect import bisect_left
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from heapq import heappop, heappush

import numpy as np

from .battle_lines import FIRE, HOLD, LONG, ROOM, WAIT, WIDE, ruler

MOMENT, CLOCK = 1000, 10                # ticks
TURN = 7500                             # ticks from one blow of a soldier to the next: seen in staged duels
HASTE = 1000                            # the log tells the moment of a blow, not the tick
WAITS = 500                             # ticks until someone who stands looks around again
LATE = 3 * MOMENT                       # how long a blow may wait for the two to meet
AHEAD = 12                              # moments that soldiers know beforehand whom they will fight
PACING = 6000                           # ticks before someone steps back to where they were
LEAP = 2500                             # ticks of a flight, at most
SOON = 3                                # moments in which a blow is due soon
ROUND = 8                               # moments
CLOSE = 6                               # squares: from here on each looks for a foe of their own
AROUND = [(x, y) for x in (-1, 0, 1) for y in (-1, 0, 1) if x or y]


def cost(speed: float, slant: bool = False) -> int:
    """Ticks that one step takes."""
    ticks = max(CLOCK, 10000 // max(1, int(speed)))
    return -(-(ticks * 3 // 2 if slant else ticks) // CLOCK) * CLOCK


@dataclass
class Act:
    """Something the log tells: a blow, and who fell by it; or, without a striker, a death by other means."""
    when: int
    who: str = ""
    whom: str = ""
    how: str = ""
    dead: list = field(default_factory=list)        # groups of soldiers, one of each falls
    swing: int = 0                                  # blows with several weapons at once share this


@dataclass
class Walked:
    steps: list                                     # (tick, soldier, x, y, slot, ticks it takes, leap)
    hits: list                                      # (tick, striker, struck)
    falls: dict                                     # soldier -> tick
    left: dict                                      # soldier -> tick they were off the field
    born: dict                                      # soldier -> tick they came into the battle, for those who were not there from the start
    squares: np.ndarray                             # (moments, soldiers, 2)
    first: dict                                     # soldier -> the square where they came
    slots: list                                     # everyone's first place within their square
    missed: Counter


def walk(squads: list[dict], squad_of: np.ndarray, called: list[set], sizes: np.ndarray, speeds: np.ndarray, flies: np.ndarray,
         start: np.ndarray, orders: list[dict], acts: list[list[Act]], casts: np.ndarray, comes: dict[int, tuple], seed: int = 1) -> Walked:
    """Play it once. *squads* have side (1 walks right, -1 left), told (an order), broke (a moment or None), chief and range.
    *comes* has the summoned: soldier -> (tick, square)."""
    dice, many, last = np.random.default_rng(seed), len(squad_of), len(orders)
    side = np.array([squads[i]["side"] for i in squad_of])
    at = np.floor(start).astype(int)
    here: dict[tuple, list[int]] = defaultdict(list)
    alive, ready, there = np.ones(many, bool), np.zeros(many, int), np.zeros(many, int)
    out = Walked([], [], {}, {}, {}, np.empty((last, many, 2), np.int16), {}, [0] * many, Counter())
    slot = out.slots
    for k in comes:
        alive[k] = False
    for k in np.flatnonzero(alive).tolist():
        slot[k] = len(here[tuple(at[k])])
        here[tuple(at[k])].append(k)
    out.slots = list(slot)
    kinds: dict[str, set] = defaultdict(set)
    for k, name in enumerate(called):
        for word in name:
            kinds[word].add(k)
    members = [np.flatnonzero(squad_of == i) for i in range(len(squads))]
    flee = np.array([10 ** 9 if squads[i]["broke"] is None else squads[i]["broke"] * MOMENT for i in squad_of]) + dice.integers(0, 1500, many)
    now, goes, mark = [s["order"] for s in squads], [-1] * len(squads), [-1] * len(squads)
    for m in reversed(orders):                                  # the first order comes a little late in the log
        for i, (_, foe, man) in m.items():
            goes[i], mark[i] = foe, man
    since = [0] * len(squads)
    meets: list[dict] = [defaultdict(set) for _ in range(last)]          # soldier type -> the types they are about to fight
    for t in range(last):
        for u in range(t, min(last, t + AHEAD)):
            for a in acts[u]:
                if a.who:
                    meets[t][a.who].add(a.whom)
    strikes, suffers = ([set() for _ in range(last)] for _ in range(2))
    for t in range(last):
        for u in range(t, min(last, t + SOON)):
            strikes[t] |= {a.who for a in acts[u] if a.who}
            suffers[t] |= {(a.whom, a.who) for a in acts[u] if a.who}
    first_of: dict[tuple, list[int]] = defaultdict(list)                 # who meets whom -> the moments of their blows
    times: dict[str, list[int]] = defaultdict(list)                     # soldier type -> the moments they are in the fight
    for t in range(last):
        for a in acts[t]:
            if a.who:
                first_of[a.who, a.whom].append(t)
                times[a.who].append(t)
                times[a.whom].append(t)
    stays: dict[str, int] = defaultdict(int)
    asked: set[int] = set()
    came: list[tuple] = [((-9, -9), 0)] * many                           # where they stepped from last, and when
    struck = np.full(many, -99999)
    swing = [0] * many
    pause = [TURN - HASTE] * many
    due: list[tuple] = []
    sent: dict[int, int] = {}                                           # soldier -> the foe they have to meet
    for i, men in enumerate(members):
        first = int(dice.integers(0, 1000))
        for k in men.tolist():
            ready[k] = -(-(first if alive[k] else comes[k][0]) // CLOCK) * CLOCK
            heappush(due, (int(ready[k]), k))

    def foes_by(k: int) -> list[int]:
        x, y = at[k]
        return [j for a in (-1, 0, 1) for b in (-1, 0, 1) for j in here.get((x + a, y + b), ()) if side[j] != side[k]]

    def fits(k: int, x: int, y: int) -> bool:
        if not (0 <= x < LONG and 0 <= y < WIDE):
            return False
        men = here.get((x, y))
        return not men or (side[men[0]] == side[k] and sum(min(sizes[j], ROOM) for j in men) + min(sizes[k], ROOM) <= ROOM)

    def move(k: int, x: int, y: int, tick: int, ticks: int, leap: bool = False) -> None:
        came[k] = tuple(at[k].tolist()), tick
        here[tuple(at[k])].remove(k)
        men = here[x, y]
        taken = {slot[j] for j in men}
        slot[k] = next(n for n in range(99) if n not in taken)
        men.append(k)
        at[k] = x, y
        out.steps.append((tick, k, x, y, slot[k], ticks, leap))
        ready[k] = there[k] = tick + ticks

    def gone(k: int) -> None:
        alive[k] = False
        here[tuple(at[k])].remove(k)

    def swap(k: int, x: int, y: int, tick: int) -> bool:
        """Change places with a friend who is not needed there: the game lets them."""
        men = here.get((x, y))
        if not men or side[men[0]] != side[k]:
            return False
        for j in men:
            if there[j] <= tick and j not in sent and sizes[j] == sizes[k] and speeds[j] and tick - struck[j] > MOMENT:
                a, b = at[k].tolist()
                slant = a != x and b != y
                here[x, y].remove(j)
                move(k, x, y, tick, cost(speeds[k], slant))
                here[x, y].append(j)
                move(j, a, b, tick, cost(speeds[j], slant))
                return True
        return False

    def step(k: int, goal: tuple, tick: int, tight: bool = False) -> bool:
        """One step as the game picks it, else whichever brings them nearer."""
        x, y = at[k]
        dx, dy = goal[0] - x, goal[1] - y
        sx, sy = int(np.sign(dx)), int(np.sign(dy))
        tries = [(sx, sy if abs(dy) > abs(dx) // 3 else 0), (sx, sy), (sx, 0), (0, sy), (sx, -sy)]
        if not tight:
            far = max(abs(dx), abs(dy))
            tries += sorted((d for d in AROUND if max(abs(dx - d[0]), abs(dy - d[1])) <= far), key=lambda d: abs(dx - d[0]) + abs(dy - d[1]))
        for a, b in tries:
            if (x + a, y + b) == came[k][0] and tick - came[k][1] < PACING and tick < flee[k]:     # nobody paces up and down
                continue
            if (a or b) and fits(k, x + a, y + b):
                move(k, x + a, y + b, tick, cost(speeds[k], bool(a and b)))
                return True
            if (a or b) and k in sent and swap(k, x + a, y + b, tick):
                return True
        return False

    def nearest(k: int, pool: np.ndarray) -> int | None:
        return int(pool[ruler(at[pool] - at[k]).argmin()]) if len(pool) else None

    def act(k: int, tick: int, t: int) -> None:
        i, x = squad_of[k], at[k, 0]
        s, ready[k] = squads[i], tick + WAITS
        by = foes_by(k)
        held = by and tick >= flee[k] and (called[k] & strikes[t] or any((a, b) in suffers[t] for a in called[k] for j in by for b in called[j]))
        if held:                                                # broken, but the log still has them in the fight
            return
        if tick >= flee[k] and k not in asked:                  # the log has some of a broken squad in the fight for longer
            asked.add(k)
            name = max(called[k], key=lambda n: len(times.get(n, ())))
            later = [u for u in times.get(name, ()) if u > t]
            if later and stays[name] < len(later) / 3:
                stays[name] += 1
                flee[k] = (later[-1] + 1) * MOMENT
        if tick >= flee[k]:                                     # for their own side, and off the field
            way = -side[k]
            if x + way in (-1, LONG):
                ticks = cost(speeds[k])
                out.steps.append((tick, k, int(x + way), int(at[k, 1]), 0, ticks, False))
                out.left[k] = tick + ticks
                gone(k)
            elif not step(k, (x + way * 20, at[k, 1]), tick, tight=True):
                ready[k] = tick + cost(speeds[k])
            return
        if by:
            return
        order = now[i] if not (now[i] == HOLD and t >= WAIT) else 12
        wanted = next((meets[t][n] for n in called[k] if n in meets[t]), None)
        foes = np.flatnonzero(alive & (side != side[k]))
        if not len(foes) or (order == HOLD and not s["chief"] and k not in sent):
            return
        stand = foes[flee[foes] > tick]
        foes = stand if len(stand) else foes
        if k in sent and alive[sent[k]]:
            pool = np.array([sent[k]])
        elif not s["chief"] and mark[i] >= 0 and alive[mark[i]] and t - since[i] <= AHEAD and np.abs(at[mark[i]] - at[k]).max() > CLOSE:
            pool = np.array([mark[i]])                          # the whole squad goes at one man, so it stays in step
            if order == FIRE and ruler(at[mark[i]] - at[k]) <= s["range"]:
                return
        elif wanted:
            these = [j for name in wanted for j in kinds.get(name, ()) if alive[j] and side[j] != side[k]]
            pool = np.array(these) if these else foes
        elif s["chief"]:
            near = casts[t][i]
            if not near or ruler(at[foes] - at[k]).min() <= near:
                return
            pool = foes
        else:
            pool = foes
            if goes[i] >= 0 and t - since[i] <= AHEAD:
                them = members[goes[i]]
                them = them[alive[them]]
                pool = them if len(them) else foes
            if order == FIRE and ruler(at[pool] - at[k]).min() <= s["range"]:
                return
        foe = nearest(k, pool)
        goal = at[foe]
        far = int(np.abs(goal - at[k]).max())
        if flies[k] and far > 3:                                # down beside the foe in one leap
            spots = [(abs(goal[0] + a - x) + abs(goal[1] + b - at[k, 1]), goal[0] + a, goal[1] + b) for a, b in AROUND if fits(k, goal[0] + a, goal[1] + b)]
            if spots:
                _, a, b = min(spots)
                move(k, int(a), int(b), tick, min(LEAP, 600 + 60 * far) // CLOCK * CLOCK, True)
                return
        if not step(k, (int(goal[0]), int(goal[1])), tick):
            ready[k] = tick + cost(speeds[k])

    def send(t: int) -> None:
        """Whoever has to meet soon and has not: the nearest two who are free go for each other."""
        sent.clear()
        holds = lambda k: now[squad_of[k]] == HOLD and t < WAIT and not squads[squad_of[k]]["chief"]      # noqa: E731
        pairs = {(a.who, a.whom): t for a in waiting}
        for pair, when in first_of.items():
            if pair not in pairs and (n := bisect_left(when, t)) < len(when):
                pairs[pair] = when[n]
        touch = {k: foes_by(k) for k in np.flatnonzero(alive).tolist()}
        met = Counter(pair for k, foes in touch.items() if foes for pair in {(a, b) for j in foes for a in called[k] for b in called[j]})
        need = Counter(pair for pair, _ in {((a.who, a.whom), a.swing) for u in range(t, min(last, t + ROUND)) for a in acts[u] if a.who})
        for (who, whom), when in sorted(pairs.items(), key=lambda p: p[1]):
            short = max(need[who, whom], 1) - met[who, whom]        # each strikes once a round: are there enough of them
            if short <= 0:
                continue
            ones = [k for k in kinds.get(who, ()) if alive[k] and not touch[k] and k not in sent and not holds(k)]
            others = [k for k in kinds.get(whom, ()) if alive[k]]
            for way in (1, -1):
                a, b = np.array([k for k in ones if side[k] == way], int), np.array([k for k in others if side[k] == -way], int)
                if len(a) and len(b):
                    far = np.abs(at[a][:, None] - at[b][None]).max(2)
                    n = int(far.argmin())
                    if when - t > AHEAD and when - t > far.flat[n] * cost(speeds[a[n // len(b)]]) / MOMENT + SOON:
                        continue
                    nearest_foe = far.argmin(1)
                    order = np.argsort(far.min(1), kind="stable")[:max(3, short + short // 2)]
                    for n in (order * len(b) + nearest_foe[order]).tolist():
                        k, j = int(a[n // len(b)]), int(b[n % len(b)])
                        sent.setdefault(k, j)
                        if not touch[j] and not holds(j):
                            sent.setdefault(j, k)

    def away(k: int) -> tuple:
        foes = np.flatnonzero(alive & (side != side[k]))
        return (int(np.abs(at[foes] - at[k]).max(1).min()) if len(foes) else 99), k

    def fall(groups: list, tick: int, whom: list[int]) -> None:
        for group in groups:
            pool = [k for k in group if alive[k]]
            if not pool:
                out.missed["nobody left to fall"] += 1
                continue
            right = [k for k in whom if k in group and alive[k]]
            k = right[0] if right else min(pool, key=away)
            if whom and not right:
                out.missed["fell to another foe beside them" if foes_by(k) else "fell with no foe beside them"] += 1
            out.falls[k] = tick
            gone(k)

    def blow(a: Act, tick: int) -> bool:
        best, pick = None, None
        for k in kinds.get(a.who, ()):
            again = swing[k] == a.swing and tick - struck[k] < MOMENT // 2
            if alive[k] and there[k] <= tick and (again or tick - struck[k] >= pause[k]):
                for j in foes_by(k):
                    if j in kinds.get(a.whom, ()):
                        good = (not a.dead or any(j in g for g in a.dead), again, tick < flee[k], -struck[k])
                        if best is None or good > best:
                            best, pick = good, (k, j)
        if pick is None:
            return False
        k, j = pick
        out.hits.append((tick, k, j))
        if swing[k] != a.swing:
            swing[k] = a.swing
            struck[k] = tick
            ready[k] = max(ready[k], tick + pause[k])
        fall(a.dead, tick, [j])
        return True

    waiting: list[Act] = []
    for t in range(last):
        out.squares[t] = at
        for i, (order, foe, man) in orders[t].items():
            now[i], goes[i], mark[i], since[i] = order, foe, man, t
        send(t)
        todo = [(t * MOMENT + (n + 1) * MOMENT // (len(acts[t]) + 1), n, a) for n, a in enumerate(acts[t])]
        todo.reverse()
        while True:
            when = todo[-1][0] if todo else (t + 1) * MOMENT
            while due and due[0][0] <= when and due[0][0] < (t + 1) * MOMENT:
                tick, k = heappop(due)
                if k in comes and k not in out.born:            # summoned: into the nearest free square
                    x, y = comes[k][1]
                    free = [(max(abs(a), abs(b)), abs(a) + abs(b), x + a, y + b) for a in range(-7, 8) for b in range(-7, 8) if fits(k, x + a, y + b)]
                    if free:
                        at[k], alive[k] = min(free)[2:], True
                        taken = {slot[j] for j in here[tuple(at[k])]}
                        slot[k] = out.slots[k] = next(n for n in range(99) if n not in taken)
                        here[tuple(at[k])].append(k)
                        out.born[k] = tick
                        out.first[k] = tuple(at[k].tolist())
                        ready[k] = there[k] = tick + WAITS
                if not alive[k]:
                    continue
                if tick < ready[k]:                             # a blow has kept them
                    heappush(due, (-(-int(ready[k]) // CLOCK) * CLOCK, k))
                    continue
                act(k, tick, t)
                if alive[k]:
                    heappush(due, (int(ready[k]), k))
            if not todo:
                break
            when, _, a = todo.pop()
            for old in list(waiting):
                if blow(old, when):
                    waiting.remove(old)
                elif when - old.when > LATE * (6 if old.dead else 1):
                    waiting.remove(old)
                    out.missed["blow without a meeting"] += 1
                    fall(old.dead, when, [-1])
            if not a.who:
                fall(a.dead, when, [])
            else:
                a.when = when
                if not blow(a, when):
                    waiting.append(a)
    for a in waiting:
        out.missed["blow without a meeting"] += 1
        fall(a.dead, last * MOMENT, [-1])
    return out
