"""One battle of soldier_battle.py: everybody walks, strikes, shoots and loses heart, one deed after the other."""
from __future__ import annotations

import heapq
from collections.abc import Sequence

from ..dominions import game_tables
from . import battle_lines
from .soldier_battle_men import BLOW, DEAD, Body, Dice, Half, Man, Rules, Spot, Squad

LONG, WIDE, ROOM = battle_lines.LONG, battle_lines.WIDE, battle_lines.ROOM
LOOSED = 30000                      # and when those of them who have met nobody yet take to their bows
TOLD = 1250                         # how often a squad is told anew whom to go for
PATIENCE = 1000                     # until somebody in a crowd tries again
HORSE = 0.25                        # how much the health of a mount counts towards that of its side
CLOSE = 6                           # squares: from here on everybody picks a foe of their own
HARD = 14                           # what courage has to beat, dice on both sides
# what the first blow of a lance does on top: one that is kept, and one for a single charge; from 2,000 logged fights
CHARGE = 4, 9.5
# with less than half of its health left every squad has a worry more, with less than a quarter the army runs
HALF, BEATEN = 0.5, 0.25
ASTRAY = 1.25                       # how far shots stray, by the manual
WEARY = 100                         # so tired that one falls over
LONGEST = 60                        # rounds, after which the attacker goes home
PLACES = 10, 50, 20, 20             # how often in a hundred a blow meets the head, chest, arms and legs,
FROM_ABOVE = 20, 50, 20, 10         # and when the one who strikes is two sizes larger
MOUNT_FIRST = {3: 0.25, 4: 0.5}     # so much larger than its rider, a mount is met first so often; 0.75 if larger still
RUNNING = 4                         # so much worse is the defence of who runs
PURSUIT = 12                        # rounds in which a beaten army of ours is followed
WARDED = 2                          # who has just warded somebody off does it worse next time
AROUND = [(x, y) for x in (-1, 0, 1) for y in (-1, 0, 1) if x or y]


class Field:
    """One battle. Side 0 attacks, side 1 defends and acts first."""

    def __init__(self, plan: Sequence, dice: Dice, rules: Rules):
        self.dice, self.rules, self.now = dice, rules, 0
        self.squads = [Squad(*s) for s, _ in plan]
        self.grid: dict[tuple[int, int], list[Man]] = {}
        self.columns = [[0] * (battle_lines.LONG + 2) for _ in range(2)]       # how many of each side stand so far along the field
        self.queue: list = []
        self.looked, self.rows = [-1, -1], [[], []]                     # the enemies of each side, those in front first, and when
        self.dead = 0.0                                                 # gold of ours
        for own, (_, places) in zip(self.squads, plan):
            squad = own if own.mate is None else self.squads[own.mate]
            squad.mixed = squad is not own
            late = dice.random.randrange(1000)
            for at in places:
                man = Man(squad, at, own)
                squad.men.append(man)
                self.grid.setdefault(at, []).append(man)
                self.columns[man.side][man.x] += 1
                self.queue.append((late + (0 if squad.side else 1), len(self.queue), man))
            squad.many = len(squad.men)
        self.squads = [s for s in self.squads if s.mate is None]
        heapq.heapify(self.queue)
        self.count = len(self.queue)
        self.whole = [self._health(side) for side in (0, 1)]

    # the course of it

    def run(self) -> tuple[bool, int, bool]:
        """Whether the first side wins, after how many rounds, and whether it ran for want of a leader."""
        for n in range(1, LONGEST):
            self._round(n)
            for side in (1, 0):
                share = self._health(side) / self.whole[side]
                self._nerves(side, share < HALF)
                share = self._health(side) / self.whole[side]
                led = any(m.up and not m.runs for s in self.squads if s.side == side and s.chief for m in s.men)
                if share < BEATEN or not led:
                    if side == 0 and self.rules.flight:
                        self._pursued(n)
                    return side == 1, n, side == 0 and share >= HALF * 0.5 and not led
        return False, LONGEST, False

    def _round(self, n: int) -> None:
        queue, end = self.queue, n * BLOW
        while queue and queue[0][0] < end:
            self.now, _, man = heapq.heappop(queue)
            if man.up:
                self.count += 1
                heapq.heappush(queue, (self.now + max(10, int(self._act(man))), self.count, man))

    def _pursued(self, n: int) -> None:
        """Our army has run in round *n*: who of them gets away?"""
        men = [m for s in self.squads if s.side == 0 for m in s.men if m.up]
        for m in men:
            m.runs = True
        for more in range(1, PURSUIT):
            if any(m.up for m in men):
                self._round(n + more)

    def _health(self, side: int) -> float:
        total = 0.0
        for s in self.squads:
            if s.side == side:
                for m in s.men:
                    if m.up and not m.runs:
                        for i, h in enumerate(m.health):
                            if h > 0:
                                total += h * HORSE if i == 1 else h
        return total

    def _nerves(self, side: int, half: bool) -> None:
        for s in self.squads:
            if s.side != side:
                continue
            up = [m for m in s.men if m.up and not m.runs]
            if up and s.mixed:
                s.morale = s.average(up)
            if up and s.morale < 29:
                if s.tested(len(up), DEAD, half) if self.rules.hearts else s.tested(len(up)) or half and (len(up) == 1 or s.chief):
                    cheer = int(5 * len(up) / len(s.men) + 0.5)
                    if s.morale + cheer + self.dice.gap() < HARD:
                        for m in up:
                            m.runs = self.rules.flight
                            if not m.runs:
                                self._leave(m)
                        up = []
            s.fell, s.hurt = 0, 0

    def _leave(self, man: Man) -> None:
        man.up = False
        self.columns[man.side][man.x] -= 1
        here = self.grid[man.x, man.y]
        here.remove(man)
        if not here:
            del self.grid[man.x, man.y]

    # what one of them does; each gives the ticks until the next deed

    def _act(self, man: Man) -> float:
        body, squad = man.body, man.squad
        if man.runs:
            return self._run_away(man)
        if man.tired >= WEARY:
            man.tired -= 5
            return BLOW
        stays = squad.stays
        if body.crew and self.now >= man.threw + BLOW:
            self._throw(man)
            if not man.up:                      # an arrow of his own crew fell on him
                return BLOW
        if body.tramples and man.health[1 if len(man.health) > 1 else 0] > 0 and not stays:
            waits = squad.order == "hold and attack" and self.now < self.rules.hold and man.foe is not None
            if not waits and (prey := self._beside(man, body.size)):
                return self._tread(man, prey)
        if man.aloft:
            man.aloft = False
            if foe := man.foe:
                man.foe = None
                self._land(man, foe)        # all of them round the one they set out for, though he be dead by now
                if not self._beside(man):
                    return BLOW             # who comes down out of reach has spent the round
                if self.rules.landed and squad.target != "closest":
                    squad.target, squad.aim = "closest", None
        x, theirs = man.x, self.columns[1 - man.side]
        if (theirs[x] or theirs[x + 1] or theirs[x - 1]) and (near := self._beside(man)):
            foe = near if near.up else None
            self._strike(man, foe)
            return BLOW
        if stays:
            return self._follow(man)
        if squad.holds and self.now < self.rules.hold:
            return PATIENCE
        foe = self._goal(man)
        if foe is None:
            return BLOW
        if body.bows and any(man.shots) and (squad.fires or not self.rules.ordered or squad.holds and self.now >= LOOSED):
            mark = self._mark(man)
            far = max(abs((mark or foe).x - man.x), abs((mark or foe).y - man.y))
            for i, bow in enumerate(body.bows):
                if man.shots[i] > 0 and far <= bow.reach:
                    man.shots[i] -= 1
                    self._shoot(body.precision, bow, mark or self._nearest(man, [foe.squad]) or foe, far)
                    return BLOW / min(1, bow.pace)
        if man.soars and max(abs(foe.x - man.x), abs(foe.y - man.y)) > 2:
            man.aloft, man.foe = True, foe  # they strike the moment they land, a round later
            return BLOW
        return self._walk(man, foe)

    def _run_away(self, man: Man) -> float:
        """Back to the edge that he came from, and off the field."""
        edge = LONG - 1 if man.side else 0
        if man.x == edge:
            self._leave(man)
            return BLOW
        return self._walk(man, Spot(edge, man.y))

    def _follow(self, man: Man) -> float:
        """A commander keeps right behind one squad of his own. One who casts spells stays where he is."""
        squad = man.squad
        if squad.behind is None and not squad.body.casts:
            own = [s for s in self.squads if s.side == man.side and not s.chief and any(m.up and not m.runs for m in s.men)]
            squad.behind = own[int(self.dice.random.random() * len(own))] if own else None
        many = across = 0
        back, last = (1, -1) if man.side else (-1, LONG)
        for m in squad.behind.men if squad.behind else ():
            if m.up and not m.runs:
                many, across = many + 1, across + m.y
                if (m.x - last) * back > 0:
                    last = m.x
        if not many:
            squad.behind = None
            return 2 * PATIENCE
        spot = Spot(back + last, round(across / many))
        if back * (man.x - spot.x) <= 0 and abs(man.y - spot.y) <= 1:
            return PATIENCE
        return self._walk(man, spot)

    def _beside(self, man: Man, under: int = 0) -> Man | None:
        """An enemy within reach, one of those next to him by chance. With *under*, only one small enough to walk over."""
        x, y, side, get = man.x, man.y, man.side, self.grid.get
        theirs = self.columns[1 - side]
        if not (theirs[x] or theirs[x + 1] or theirs[x - 1]):       # most of the time everybody is still on the way
            return None
        found = []
        for a, b in AROUND:
            here = get((x + a, y + b))
            if here and here[0].side != side and (not under or max(m.body.size for m in here) < under):
                found += here
        if not found:
            return None
        if man.foe in found:
            return man.foe
        return found[int(self.dice.random.random() * len(found))]

    def _goal(self, man: Man) -> Man | None:
        """The squad goes for one enemy, by the game's rules (*herd*) to the end; by the others whoever comes close looks for one of their own."""
        squad = man.squad
        if self.rules.herd and not squad.chief:
            if self.now >= squad.told + TOLD or squad.aim is None or not squad.aim.up:
                squad.told, squad.aim = self.now, self._pick(squad, next(m for m in squad.men if m.up))
            return squad.aim
        if squad.aim is None or not squad.aim.up:
            squad.aim = self._pick(squad, man)
        aim = squad.aim
        if aim is None:
            return None
        if man.foe is not None and man.foe.up:
            return man.foe
        if abs(aim.x - man.x) + abs(aim.y - man.y) / 2 > CLOSE or squad.target != "closest":
            return aim
        man.foe = self._nearest(man, [s for s in self.squads if s.side != man.side])
        return man.foe

    def _mark(self, man: Man) -> Man | None:
        """The enemy nearest to somebody who shoots, for those who pick their own. The others shoot at the squad they go for."""
        if not self.rules.own or man.squad.target != "closest":
            return None
        x, y, side, chance = man.x, man.y, man.side, self.dice.random.random
        if self.looked[side] != self.now:                           # a squad shoots at one moment, so it is worth putting them in a row
            self.looked[side], ahead = self.now, -1 if side else 1
            self.rows[side] = sorted((ahead * m.x, i, m) for i, m in enumerate(m for s in self.squads if s.side != side for m in s.men if m.up))
        best, least, here = None, 1e9, -x if side else x
        for at, _, m in self.rows[side]:
            if at - here > least:
                break                                               # all the others are further ahead
            if m.up:
                a, b = m.x - x, m.y - y
                far = (a if a > 0 else -a) + (b if b > 0 else -b) / 2 + 2 * chance()
                if far < least:
                    best, least = m, far
        return best

    def _nearest(self, man: Man, squads: list[Squad]) -> Man | None:
        best, least = None, 1e9
        x, y, chance = man.x, man.y, self.dice.random.random
        for s in squads:
            for m in s.men:
                if m.up:
                    a, b = m.x - x, m.y - y
                    far = (a if a > 0 else -a) + (b if b > 0 else -b) / 2 + 2 * chance()
                    if far < least:
                        best, least = m, far
        return best

    def _pick(self, squad: Squad, man: Man) -> Man | None:
        foes = [s for s in self.squads if s.side != squad.side and any(m.up for m in s.men)]
        wanted = {"commanders": lambda s: s.chief, "archers": lambda s: s.body.bows and not s.chief,
                  "cavalry": lambda s: len(s.body.halves) > 1,
                  "fliers": lambda s: s.body.flies, "large monsters": lambda s: s.body.size >= 6}.get(squad.target)
        if wanted:
            foes = [s for s in foes if wanted(s) and any(m.up for m in s.men)] or foes
        elif squad.target == "rearmost":
            back = 1 if squad.side == 0 else -1
            behind = [(back * next(m.x for m in s.men if m.up), i) for i, s in enumerate(foes) if any(m.up for m in s.men)]
            foes = [foes[max(behind)[1]]] if behind else foes
        return self._nearest(man, foes)

    # moving

    def _room(self, at: tuple[int, int], man: Man) -> bool:
        if not (0 <= at[0] < LONG and 0 <= at[1] < WIDE):
            return False
        here = self.grid.get(at)
        if not here:
            return True
        if here[0].side != man.side:
            return False
        full = man.body.size
        for m in here:
            full += m.body.size
        return full <= ROOM

    def _put(self, man: Man, at: tuple[int, int]) -> None:
        grid = self.grid
        here = grid[man.x, man.y]
        here.remove(man)
        if not here:
            del grid[man.x, man.y]
        columns = self.columns[man.side]
        columns[man.x] -= 1
        columns[at[0]] += 1
        man.x, man.y = at
        there = grid.get(at)
        if there is None:
            grid[at] = [man]
        else:
            there.append(man)

    def _walk(self, man: Man, foe: Man) -> float:
        dx, dy = foe.x - man.x, foe.y - man.y
        a, b = (dx > 0) - (dx < 0), (dy > 0) - (dy < 0)
        if a and b and abs(dy) * 3 > abs(dx):
            tries = ((a, b), (a, 0), (0, b), (a, -b))
        elif a:
            c = b or (1 if self.dice.random.random() < 0.5 else -1)
            tries = ((a, 0), (a, c), (a, -c), (0, c))
        else:
            tries = ((0, b), (1, b), (-1, b))
        x, y, get = man.x, man.y, self.grid.get
        for u, v in tries:
            at = p, q = x + u, y + v
            if self._room(at, man) if get(at) else 0 <= p < LONG and 0 <= q < WIDE:     # most squares are empty
                self._put(man, at)
                return man.body.slant if u and v else man.body.step
        man.foe = None
        return PATIENCE

    def _land(self, man: Man, foe: Man) -> None:
        for r in range(1, 9):
            spots = [(foe.x + a, foe.y + b) for a in range(-r, r + 1) for b in range(-r, r + 1) if max(abs(a), abs(b)) == r]
            free = [at for at in spots if self._room(at, man)]
            if free:
                self._put(man, free[int(self.dice.random.random() * len(free))])
                return

    def _tread(self, man: Man, prey: Man) -> float:
        """Walk over everybody in a square, and push them out of it."""
        at, body, dice = (prey.x, prey.y), man.body, self.dice.random
        slant = at[0] != man.x and at[1] != man.y
        for foe in list(self.grid[at]):
            i = 1 if len(foe.health) > 1 and foe.health[1] > 0 else foe.first()
            half = foe.body.halves[i]
            if dice.randint(1, 6) + dice.randint(1, 6) + dice.randint(1, 6) <= half.nimble - foe.tired / 10:
                hurt = 1
            else:
                hurt = max(1, 7 + body.size - half.armour / 2 + self.dice.gap())
            self._wound(foe, i, hurt)
            if foe.up:
                spots = [(at[0] + a, at[1] + b) for a, b in AROUND]
                dice.shuffle(spots)
                self._put(foe, next((s for s in spots if self._room(s, foe)), spots[0] if self._ours(spots[0], foe) else at))
        self._tire(man, body.halves[1 if len(body.halves) > 1 else 0])
        if at not in self.grid:
            self._put(man, at)
        if self.now >= man.struck + BLOW and (near := self._beside(man)):
            self._strike(man, near)
        return (body.slant if slant else body.step) + self.rules.tread * body.step

    def _throw(self, man: Man) -> None:
        """The crew shoots while the beast walks."""
        foe = self._goal(man)
        mark = foe and self._mark(man)
        foe = mark or foe
        far = foe and max(abs(foe.x - man.x), abs(foe.y - man.y))
        for i, (precision, bow) in enumerate(man.body.crew):
            if foe and foe.up and man.health[2 + i] > 0 and man.darts[i] > 0 and 1 < far <= bow.reach:
                man.darts[i] -= 1
                man.threw = self.now
                self._shoot(precision, bow, mark or self._nearest(man, [foe.squad]) or foe, far)

    def _ours(self, at: tuple[int, int], man: Man) -> bool:
        here = self.grid.get(at)
        return 0 <= at[0] < battle_lines.LONG and 0 <= at[1] < battle_lines.WIDE and (not here or here[0].side == man.side)

    # hurting

    def _wound(self, man: Man, half: int, hurt: float) -> None:
        led = man.health[0] > 0
        man.health[half] -= max(1, round(hurt))
        if led and man.health[0] <= 0 and man.body.stands_up and not man.rose:
            man.health[0], man.rose = man.body.halves[0].health, True
        if 0 < man.health[half] <= 0.8 * man.body.halves[half].health:
            man.squad.hurt += 1
        if led and man.health[0] <= 0 and man.side == 0 and not man.squad.chief:
            self.dead += man.body.gold
        if man.first() < 0:
            self._leave(man)
            man.squad.fell += 1

    def _tire(self, man: Man, half: Half) -> None:
        man.tired += half.tiring if self.rules.places else half.burden + self.rules.breath

    def _strike(self, man: Man, foe: Man) -> None:
        gap, chance, places = self.dice.gap, self.dice.random.random, self.rules.places
        for i, half in enumerate(man.body.halves):
            if man.health[i] <= 0:
                continue
            for arm in half.arms:
                if arm.once and not man.fresh:
                    continue
                strikes = int(arm.pace + chance())
                for _ in range(strikes):
                    if not (foe.up and man.up and man.health[i] > 0):
                        break
                    j = foe.first()
                    if len(foe.health) > 1 and foe.health[1] > 0 and chance() < (
                            _meets_mount(foe.body, half, arm) if places else _low(foe.body.halves[1], arm)):
                        j = 1
                    other = foe.body.halves[j]
                    if self._held_off(man, i, arm, foe, other):
                        continue
                    k = j if places else 0
                    press = self._pressed(foe, k)
                    foe.pressed[k], foe.since[k] = press + 1, self.now
                    edge = half.attack + arm.attack + self.rules.favour * man.side - man.tired / 20
                    if places and arm.both and i != 1 and len(man.health) > 1:
                        edge -= 3                               # both hands on a weapon, and none for the reins
                    edge += press + gap() - other.nimble + foe.tired / 10 + RUNNING * foe.runs
                    if foe.tired >= WEARY:
                        edge += 10
                    if edge <= 0 or other.ethereal and chance() < 0.75:
                        continue
                    self._cut(foe, j, other, arm, shield=edge <= other.parry, more=CHARGE[arm.once] if arm.charges and man.fresh else 0,
                              by=(half.size + _reach(half, arm), man.body.size))
            self._tire(man, half) if i == 0 else None
        man.fresh, man.struck = False, self.now

    def _pressed(self, man: Man, half: int) -> float:
        return self._eased(man.pressed[half], man.since[half])

    def _eased(self, much: float, since: int) -> float:
        return much * self.rules.easing ** ((self.now - since) / BLOW) if much else 0.0

    def _held_off(self, man: Man, i: int, arm: game_tables.Arm, foe: Man, other: Half) -> bool:
        """Whether a longer weapon keeps him away: it has to hit, and then he has to lose his nerve."""
        half = man.body.halves[i]
        length = _reach(half, arm)
        longest = max((a for a in other.arms if not a.once), key=lambda a: a.length, default=None)
        if longest is None or foe.tired >= WEARY or longest.length + (other.size >= 6) <= length or man.body.morale >= 30:
            return False
        by = other.attack + longest.attack - half.nimble - foe.tired / 20 + self.dice.gap()
        if self.rules.places:
            told = self._eased(foe.warded, foe.warding)
            foe.warded, foe.warding = told + WARDED, self.now
            by += man.tired / 10 - told
        longer = longest.length + (other.size >= 6) - length
        if by <= 0 or man.body.morale - longer + self.dice.gap() < 10 + by / 2:
            return by > 0
        if self.rules.places and longest.damage + self.dice.gap() > half.armour:
            self._wound(man, i, 1)                              # he comes through, but not unhurt
        return man.health[i] <= 0

    def _place(self, reach: int, size: int, other: Half) -> int:
        """Which place of the body a blow meets, of those within reach: the head, chest, arms or legs."""
        odds = [n if reach >= other.size - low else 0 for low, n in zip((0, 1, 2, 99), FROM_ABOVE if size >= other.size + 2 else PLACES)]
        return self.dice.random.choices(range(4), odds)[0]

    def _pierce(self, foe: Man, j: int, other: Half, arm: game_tables.Arm, shield: bool, more: float, by: tuple[int, int]) -> None:
        """A blow or shot that hits, as the manual tells it. *by* is how far up it reaches, and the size of who strikes, or of his mount."""
        dice, place = self.dice, self._place(*by, other)
        sort = dice.random.choices(("stab", "cut", "crush", ""), (arm.stabs, arm.cuts, arm.crushes, 1 - arm.stabs - arm.cuts - arm.crushes + 1e-9))[0]
        blow = arm.damage + more + 0.25 * arm.both + dice.roll()
        solid = other.covered[place] + (int(other.guard * foe.shield) if shield else 0)
        solid *= (0 if arm.negates else 0.5 if arm.pierces else 1) - 0.15 * (sort == "stab" and not arm.negates)
        if shield and other.guard:
            # a weapon that can cut counts so with every blow, whichever sort was drawn: 1,846 logged hits of weapons that stab and cut
            force = blow * (1.5 if arm.cuts else 1.25 if arm.crushes else 1) / other.guard
            if force >= 5 or force >= 3 and foe.shield < 1 and dice.random.random() < 0.25:
                foe.shield = 0.5
            elif force >= 3:
                foe.shield = min(foe.shield, 0.8)
        luck = dice.roll()
        if luck <= 2 + (foe.tired >= 50) + (foe.tired >= WEARY):
            solid *= 0.75                                       # the armour gives way
        hurt = blow * (1.25 if sort == "crush" and place == 0 else 1) - solid - luck
        if hurt > 0:
            hurt *= 1.25 if sort == "cut" else 1
            self._wound(foe, j, min(hurt, max(1, other.health // 2)) if place > 1 else hurt)

    def _cut(self, foe: Man, j: int, other: Half, arm: game_tables.Arm, shield: bool, more: float = 0, by: tuple[int, int] = (99, 0)) -> None:
        if self.rules.places:
            return self._pierce(foe, j, other, arm, shield, more, by)
        part = (0 if arm.negates else 0.5 if arm.pierces else 1) * (1 - 0.15 * arm.stabs)
        hurt = arm.damage + more + 0.25 * arm.both - (other.armour + (other.guard if shield else 0)) * part + self.dice.gap()
        if hurt > 0:
            self._wound(foe, j, hurt * (1 + 0.25 * arm.cuts + 0.05 * arm.crushes))

    def _shoot(self, precision: int, bow: game_tables.Arm, foe: Man, far: int) -> None:
        """It comes down somewhere near, and takes whom it finds there, friend or foe."""
        skill = precision + bow.attack
        skill = max(1, skill + max(0, skill - 10))
        wide = 0.0 if far <= skill / 2 - 2 else far * (ASTRAY if self.rules.places else self.rules.stray) / skill
        for _ in range(max(1, round(bow.pace))):
            at = foe.x, foe.y
            if wide:
                at = round(foe.x + self.dice.random.gauss(0, wide)), round(foe.y + self.dice.random.gauss(0, wide))
            here = self.grid.get(at)
            if not here:
                continue
            whom = self.dice.random.choices(here, [m.body.size for m in here])[0]
            j = 1 if len(whom.health) > 1 and whom.health[1] > 0 and self.dice.random.random() < (0.5 if self.rules.places else 0.6) else whom.first()
            half = whom.body.halves[j]
            edge = sum(m.body.size for m in here) / 2 + whom.tired / 20 + self.dice.gap()
            if edge > 0 and not (half.ethereal and self.dice.random.random() < 0.75):
                self._cut(whom, j, half, bow, shield=edge <= 2 * half.parry)


def _reach(half: Half, arm: game_tables.Arm) -> int:
    """How long a weapon is in these hands: giants have longer ones."""
    return arm.length + (half.size >= 6)


def _meets_mount(foe: Body, half: Half, arm: game_tables.Arm) -> float:
    """How often a blow at somebody mounted meets the mount, by its size, that of the rider, and how far up the weapon reaches."""
    rider, mount, reach = foe.halves[0].size, foe.halves[1].size, half.size + _reach(half, arm)
    first = 0 if mount - rider < 3 else MOUNT_FIRST.get(mount - rider, 0.75)
    return first + (1 - first) * (1 if mount - reach >= 2 else min(1, max(0.1, 0.3 + 0.1 * mount - 0.1 * reach)))


def _low(mount: Half, arm: game_tables.Arm) -> float:
    """How often a blow at somebody mounted meets the mount: it is large, or the weapon short."""
    return min(0.95, max(0.1, 0.3 + 0.1 * mount.size - 0.1 * arm.length))
