"""One square of soldiers against another, by the rules of the game: who wins, what is left, and what brought the losers down.

    matchup(fighter(40), fighter(18))                           # a full square of each
    matchup(fighter(40), fighter(18), (1, 6))                   # one man with six around him
    matchup(stronger(fighter(40), 3), fighter(18)).win          # with a buff

There is no field here and nobody walks: the two squares stand next to each other and strike until one of them is empty. The fight is played
some hundred times with dice, all of the games at once, and a pair already asked for is remembered.
The rules, and which of them were measured, are in docs/dominions/battle-rules.md and docs/bot/matchup-core.md.
"""
from __future__ import annotations

import math
from functools import lru_cache
from typing import NamedTuple

import numpy as np

from .fighter import DAMAGE, POISONS, TIRES, Body, Fighter, Weapon
from .matchups import _roll
from .soldier_battle_rules import CHARGE, FROM_ABOVE, MOUNT_FIRST, PLACES, WEARY

GAMES = 200                     # how often a pair is played
LONGEST = 100                   # rounds
IDLE = 40                       # after so many rounds without a scratch nothing will happen any more
EASING = 0.3                    # what is left of the harassment a round later: 6,000 logged strikes at one man by 1 to 12
BURST = 1 / 3                   # the part of a round in which a squad gets all its blows in
IN_THE_SADDLE = 3               # attack lost with both hands on a weapon and none for the reins
TREADS = 3                      # how often in a round somebody who tramples walks over a square: 5 kinds, 25 fights,
BESIDE = 0.2                    # over one foe each time, and how often over each of the others, who are pushed apart
TREADING = 0.5                  # and how much of his own striking is left to him
FLAILING = 2                    # a flail finds its way round a shield
NEIGHBOURS = 8                  # squares around one
ON_HORSEBACK = 3                # a rider is so much harder to hit,
UNDER_A_RIDER = 4               # and his mount so much easier
RAGE_SHIELDS = 7                # rage protects by as much as it adds to strength, but no more than this: 12 armour lasts 12, 18, 29 and 45 rounds at rage 0, 2, 5, 10
DARING = 6                      # what the courage to strike at somebody awful has to beat, before his awe: 0.70, 0.37 and 0.09 dared at awe 1, 5 and 10
FRAIL = 0.75                    # what armour is worth when it gives way
AROUND = 9                      # squares that a cloud can cover near somebody, his own among them
CLOUDY = 1, 2, 2                # what a round in a cloud of poison, heat or cold does; the first is poison, the others tire
PROOF = 5                       # resistance that makes a cloud harmless
DREAD = 0.0114, 0.6             # fear: so much of the greatest dread comes from each man who sees it, times the fear to this power,
GREATEST_DREAD = 25             # which is this many men's worth of trouble a round (all of it, the numbers below too: 60 squads of 1 to 24 men),
DREADFUL = 10                   # and so much of it puts a squad to the test
FEW, FEW_TESTED = 4, 0.5        # squads so small are tested in every other round instead
HEART_LOST = 9, 7.5             # morale that great fear takes in the end, and the fear at which it takes most of that
SINKING = 60                    # fear 60 would take it at once
STANDING, HOLDS = 5, 14         # what a whole squad adds to its morale, and what the two have to reach
FEARLESS = 30                   # morale of those who never run
CAUSES = "blows", "crowding", "tiredness", "trampling", "poison", "fear"


class Matchup(NamedTuple):
    win: float                  # the first square empties the second
    lose: float
    neither: float              # nobody is beaten: time decides
    rounds: float
    left: float                 # the share of its health the first square keeps, over all games
    their_left: float
    hurt_by: dict[str, float]   # what the first square lost its health to, as shares of all its health
    their_hurt_by: dict[str, float]

    def turned(self) -> Matchup:
        return Matchup(self.lose, self.win, self.neither, self.rounds, self.their_left, self.left, self.their_hurt_by, self.hurt_by)

    @property
    def share(self) -> float:
        return self.win + self.neither / 2

    @property
    def why(self) -> str:
        """What costs the beaten side most, or "time" if nobody is beaten. Blows that land only because he is crowded count as crowding, those that land
        only because he is tired as tiredness."""
        if self.neither > max(self.win, self.lose):
            return "time"
        hurt = self.their_hurt_by if self.win >= self.lose else self.hurt_by
        return max(hurt, key=hurt.__getitem__)


# dice

@lru_cache(1)
def _pool() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Thrown once for all: single rolls, one roll less another, and plain chances. Everybody reads on where the last one stopped."""
    dice = np.random.default_rng(1)
    rolls = _roll()
    odds = np.array(list(rolls.values()))
    many = 1 << 18
    a, b, c = (dice.choice(np.array(list(rolls)), many, p=odds / odds.sum()).astype(float) for _ in range(3))
    return a, b - c, dice.random(many)


class _Dice:
    def __init__(self) -> None:
        self.at = [0, 0, 0]

    def _take(self, sort: int, n: int) -> np.ndarray:
        pool, at = _pool()[sort], self.at[sort]
        if at + n > len(pool):
            at = 0
        self.at[sort] = at + n
        return pool[at:at + n]

    def roll(self, n: int) -> np.ndarray:
        return self._take(0, n)

    def gap(self, n: int) -> np.ndarray:
        return self._take(1, n)

    def chance(self, n: int) -> np.ndarray:
        return self._take(2, n)


# the two sides

class _Side:
    """So many of the same kind, in all games at once. Whatever changes is an array: game, man, body."""

    def __init__(self, one: Fighter, many: int, games: int):
        self.shapes = [one]
        while self.shapes[-1].second is not None:
            self.shapes.append(self.shapes[-1].second)
        self.many, self.fits, self.width = many, one.fits, max(len(s.bodies) for s in self.shapes)
        blank = one.bodies[0]._replace(health=0)
        table = [[*s.bodies, *[blank] * (self.width - len(s.bodies))] for s in self.shapes]
        flat = [b for row in table for b in row]                # a body's place in all of these is shape x width + body
        self.clouds = np.array([(s.poison_cloud, s.heat, s.cold) for s in self.shapes])
        for word in ("health", "size", "defence", "parry", "guard", "resistance", "ethereal", "awe", "awe_of_beasts", "poison_proof",
                     "regrows", "recovers", "rage", "morale", "burns", "fire_proof", "cold_proof", "open_ground"):
            setattr(self, word, np.array([float(getattr(b, word)) for b in flat]))
        self.armour = np.array([b.armour for b in flat], float)
        self.plain_armour = np.array([b._replace(hide=max(b.hide, b.invulnerable)).armour for b in flat], float)     # against weapons without magic
        self.mounted = np.array([s.mounted for s in self.shapes])
        self.stays = np.array([s.stays for s in self.shapes])
        self.lost_lives = np.zeros((games, many))
        self.shape = np.zeros((games, many), int)
        state = games, many, self.width
        self.left = np.broadcast_to(self.health[:self.width], state).copy()
        self.tired, self.press, self.dose = (np.zeros(state) for _ in range(3))
        self.raging = np.zeros((games, many), bool)
        self.fresh = np.ones((games, many), bool)
        self.shield = np.ones((games, many))
        self.up = np.ones((games, many), bool)
        self.hurt = np.zeros((games, len(CAUSES)))
        self.whole = many * sum(b.health for b in table[0])
        self.touched = np.zeros((games, many), bool)            # wounded in this round
        self.flies = one.flies                                  # whoever comes from above leaves no room to charge at him
        self.fears = np.array([s.fear for s in self.shapes])
        self.heart = sum(b.morale for b in one.bodies) / len(one.bodies)
        self.disheartened = np.zeros(games)

    def place(self, games: np.ndarray, man: np.ndarray | int, body: np.ndarray | int) -> np.ndarray:
        """Where in the tables this body is."""
        return self.shape[games, man] * self.width + body


class _Fight:
    def __init__(self, one: Fighter, two: Fighter, many: tuple[int, int], games: int):
        self.sides = _Side(one, many[0], games), _Side(two, many[1], games)
        self.games, self.dice = games, _Dice()
        self.on = np.ones(games, bool)
        self.ended = np.full(games, float(LONGEST))
        self.quiet = 0

    def run(self) -> None:
        self._turn(0, np.arange(self.games // 2))               # in half of the games the first side begins
        for n in range(1, LONGEST + 1):
            for who in (1, 0):
                self._turn(who, np.flatnonzero(self.on))
            for side, other in (self.sides, self.sides[::-1]):
                self._breathe(side, other)
                self._frighten(side, other)
                self._pass(side)
            over = self.on & ~(self.sides[0].up.any(1) & self.sides[1].up.any(1))
            self.ended[over] = n
            self.on &= ~over
            self.quiet += 1
            if not self.on.any() or self.quiet >= IDLE:
                return

    # one side strikes

    def _turn(self, who: int, games: np.ndarray) -> None:
        me, foe = self.sides[who], self.sides[1 - who]
        between = EASING ** (BURST / me.many)
        for i in range(me.many):
            foe.press *= between
            for n, shape in enumerate(me.shapes):
                g = games[me.up[games, i] & (me.shape[games, i] == n)]
                for _ in range(1 + shape.quick):
                    if len(g):
                        self._act(who, i, n, shape, g)

    def _act(self, who: int, i: int, n: int, shape: Fighter, g: np.ndarray) -> None:
        """One man does what he does in a round: he and his mount with every weapon they have, all at the same foe."""
        me, foe = self.sides[who], self.sides[1 - who]
        g = g[me.up[g, i]]
        there = foe.up[g]
        some = there.any(1)
        g, there = g[some], there[some]
        if not len(g):
            return
        first = (i // me.fits * foe.fits) % foe.many            # each square has one of theirs before it, and goes at one man in it until he falls
        whom = (np.roll(there, -first, 1).argmax(1) + first) % foe.many
        treads = np.zeros(len(g), bool)
        if shape.tramples:
            low = foe.shape[g, whom] * foe.width
            size = np.max([foe.size[low + b] * (foe.left[g, whom, b] > 0) for b in range(foe.width)], 0)
            treads = (size < shape.size) & (me.tired[g, i, min(1, len(shape.bodies) - 1)] < WEARY)
            if treads.any():
                self._tread(me, foe, i, shape, g[treads])
        fresh = me.fresh[g, i]
        for b, body in enumerate(shape.bodies):
            able = (me.left[g, i, b] > 0) & (me.tired[g, i, b] < WEARY)
            if not able.any():
                continue
            struck = able & (~treads | (self.dice.chance(len(g)) < TREADING))
            struck &= self._dares(me, foe, i, b, n, body, g, whom)
            for weapon in body.weapons:
                sure = int(weapon.pace)
                for k in range(math.ceil(weapon.pace)):
                    now = struck & fresh if weapon.once else struck
                    if k >= sure:
                        now = now & (self.dice.chance(len(g)) < weapon.pace - sure)
                    if now.any():
                        self._strike(who, i, b, n, shape, body, weapon, g[now], whom[now], fresh[now])
            me.tired[g[struck | treads & able], i, b] += body.tiring
        me.fresh[g, i] = False

    def _dares(self, me: _Side, foe: _Side, i: int, b: int, n: int, body: Body, g: np.ndarray, whom: np.ndarray) -> np.ndarray | bool:
        """Who strikes at the awful has to pluck up courage first."""
        fearful = foe.awe + foe.awe_of_beasts * body.beast
        if not fearful.any():
            return True
        awe = fearful[foe.place(g, whom, 0)]
        return (awe <= 0) | (body.morale + self.dice.gap(len(g)) > DARING + awe)

    def _strike(self, who: int, i: int, b: int, n: int, shape: Fighter, body: Body, weapon: Weapon, g: np.ndarray, whom: np.ndarray, fresh: np.ndarray) -> None:
        me, foe, dice = self.sides[who], self.sides[1 - who], self.dice
        keep = foe.up[g, whom] & (me.left[g, i, b] > 0)
        g, whom, fresh = g[keep], whom[keep], fresh[keep]
        j = self._met(foe, g, whom, body, weapon)
        q = foe.place(g, whom, j)
        foe.press[g, whom, j] += 1
        many = len(g)
        if not many:
            return
        tired, press = foe.tired[g, whom, j], np.maximum(0, foe.press[g, whom, j] - 1 - foe.open_ground[q])
        rage = me.raging[g, i] * body.rage
        well = 1 - np.minimum(0.5, 0.25 * me.dose[g, i, b] / body.health)
        their = 1 - np.minimum(0.5, 0.25 * foe.dose[g, whom, j] / foe.health[q])
        defence = foe.defence[q] - foe.raging[g, whom] * foe.rage[q]
        if foe.width > 1:
            seated = foe.mounted[foe.shape[g, whom]] & (foe.left[g, whom, :2] > 0).all(1) & (j < 2)
            defence = defence + seated * np.where(j == 1, -UNDER_A_RIDER, ON_HORSEBACK)
        edge = ((body.attack + weapon.attack + rage) * well - np.floor(me.tired[g, i, b] / 20) - IN_THE_SADDLE * (weapon.both and b == 0 and shape.mounted)
                + dice.gap(many) - defence * their)
        if weapon.flail:
            edge += FLAILING * (foe.guard[q] > 0)
        crowded = edge + press
        if foe.burns.any():
            self._scorched(me, foe, g, i, b, q)
        final = crowded + np.floor(tired / 10)
        hits = final > 0
        if not weapon.magic:
            hits &= (foe.ethereal[q] == 0) | (dice.chance(many) < 0.25)
        if not hits.any():
            return
        cause = np.where(edge > 0, 0, np.where(crowded > 0, 1, 2))[hits]
        g, whom, j, q = g[hits], whom[hits], j[hits], q[hits]
        shielded = (final[hits] <= foe.parry[q]) & (foe.guard[q] > 0)
        more = (CHARGE[weapon.once] * fresh[hits] if weapon.charges and not foe.flies else 0.0) + rage[hits]
        wound = self._damage(foe, weapon, g, whom, q, tired[hits], shielded, more, shape.size)
        if weapon.drains:
            much = np.minimum(wound, foe.left[g, whom, j]) / 2
            me.left[g, i, b] = np.maximum(me.left[g, i, b], np.minimum(me.left[g, i, b] + much, 1.5 * body.health + 10))
            me.tired[g, i, b] = np.maximum(0, me.tired[g, i, b] - 4 * much)
        self._wound(foe, g, whom, j, wound, cause)
        effect, much, bare, always = weapon.after
        if effect:
            reached = np.ones(len(g), bool) if always else wound > 0
            if reached.any():
                self._after(foe, g[reached], whom[reached], j[reached], q[reached], effect, much, bare, cause[reached])

    def _scorched(self, me: _Side, foe: _Side, g: np.ndarray, i: int, b: int, q: np.ndarray) -> None:
        """Fire around him burns whoever strikes him, through half of the armour."""
        own = me.place(g, i, b)
        hurt = foe.burns[q] + self.dice.gap(len(g)) - me.armour[own, 1] / 2 - me.fire_proof[own]
        self._wound(me, g, np.full(len(g), i), np.full(len(g), b), np.where(foe.burns[q] > 0, np.maximum(0, np.rint(hurt)), 0), np.zeros(len(g), int))

    def _met(self, foe: _Side, g: np.ndarray, whom: np.ndarray, body: Body, weapon: Weapon) -> np.ndarray:
        """Which of those on a mount, or the mount itself, a blow is aimed at."""
        if foe.width == 1:
            return np.zeros(len(g), int)
        low = foe.shape[g, whom] * foe.width
        living = foe.left[g, whom] > 0
        rider, mount = foe.size[low], foe.size[low + 1]
        reach = body.size + weapon.length
        above = mount - rider
        first = np.where(above < 3, 0.0, np.where(above == 3, MOUNT_FIRST[3], np.where(above == 4, MOUNT_FIRST[4], 0.75)))
        then = np.where(mount - reach >= 2, 1.0, np.clip(0.3 + 0.1 * mount - 0.1 * reach, 0.1, 1))
        horse = living[:, 1] & (self.dice.chance(len(g)) < first + (1 - first) * then)
        riders = living.copy()
        riders[:, 1] = False
        horse |= ~riders.any(1)
        pick = ((self.dice.chance(len(g)) * riders.sum(1))[:, None] < riders.cumsum(1)).argmax(1)
        return np.where(horse, 1, pick)

    def _damage(self, foe: _Side, weapon: Weapon, g: np.ndarray, whom: np.ndarray, q: np.ndarray, tired: np.ndarray, shielded: np.ndarray,
                more: np.ndarray | float, size: int) -> np.ndarray:
        dice, many = self.dice, len(g)
        above = size >= foe.size[q] + 2
        draw = dice.chance(many) * 100
        place = np.where(above, np.searchsorted(np.cumsum(FROM_ABOVE), draw, "right"), np.searchsorted(np.cumsum(PLACES), draw, "right"))
        sort = dice.chance(many)
        stab, cut = sort < weapon.stabs, (sort >= weapon.stabs) & (sort < weapon.stabs + weapon.cuts)
        crush = (sort >= weapon.stabs + weapon.cuts) & (sort < weapon.stabs + weapon.cuts + weapon.crushes)
        blow, luck = weapon.damage + more + dice.roll(many), dice.roll(many)
        solid = (foe.armour if weapon.magic else foe.plain_armour)[q, place] + np.minimum(RAGE_SHIELDS, foe.rage[q]) * foe.raging[g, whom]
        if shielded.any():
            guard = foe.guard[q] * shielded
            solid = solid + np.floor(guard * foe.shield[g, whom])
            force = blow * (1.5 if weapon.cuts else 1.25 if weapon.crushes else 1) / np.maximum(1, foe.guard[q]) * shielded
            was = foe.shield[g, whom]
            broken = (force >= 5) | (force >= 3) & (was < 1) & (dice.chance(many) < 0.25)
            foe.shield[g, whom] = np.where(broken, 0.5, np.where(force >= 3, np.minimum(was, 0.8), was))
        if weapon.negates:
            solid = solid * 0
        elif weapon.pierces:
            solid = solid * 0.5
        else:
            solid = np.where(stab, np.ceil(solid * 0.85), solid)
        solid = np.where(luck <= 2 + (tired >= 50) + (tired >= WEARY), FRAIL * solid, solid)
        hurt = blow * np.where(crush & (place == 0), 1.25, 1) - solid - luck
        wound = np.where(hurt > 0, np.maximum(1, np.where(cut, np.ceil(hurt * 1.25), np.rint(hurt))), 0)
        full = foe.health[q]
        wound = np.where(place > 1, np.minimum(wound, np.maximum(1, full // 2)), wound)
        return np.where(cut & (place == 0) & (wound >= full / 2), np.maximum(wound, 9999), wound)

    def _after(self, foe: _Side, g: np.ndarray, whom: np.ndarray, j: np.ndarray, q: np.ndarray, effect: int, much: int, bare: bool, cause: np.ndarray) -> None:
        """What else a weapon does to whom it has hit: poison, tiredness, or more harm."""
        hurt = much + self.dice.gap(len(g)) - (0 if bare else foe.armour[q, 1])
        if effect == POISONS:
            hurt = hurt - foe.poison_proof[q]
        hurt = np.maximum(0, hurt)
        if effect == POISONS:
            foe.dose[g, whom, j] += hurt
        elif effect == TIRES:
            foe.tired[g, whom, j] += hurt
        elif effect == DAMAGE:
            self._wound(foe, g, whom, j, np.rint(hurt), cause)

    def _tread(self, me: _Side, foe: _Side, i: int, shape: Fighter, g: np.ndarray) -> None:
        """He walks over one after the other. Who gets out of the way still loses a point."""
        dice = self.dice
        ghost = 0.5 if shape.bodies[min(1, len(shape.bodies) - 1)].ethereal else 1.0
        for _ in range(TREADS):
            there = foe.up[g]
            under = ((dice.chance(len(g)) * there.sum(1))[:, None] < there.cumsum(1)).argmax(1)
            for m in range(foe.many):
                a = g[there[:, m] & me.up[g, i] & ((under == m) | (dice.chance(len(g)) < BESIDE))]
                if not len(a):
                    continue
                whom = np.full(len(a), m)
                j = (foe.left[a, m, 1] > 0).astype(int) if foe.width > 1 else np.zeros(len(a), int)
                q = foe.place(a, whom, j)
                three = np.floor(dice.chance(len(a)) * 6) + np.floor(dice.chance(len(a)) * 6) + np.floor(dice.chance(len(a)) * 6) + 3
                away = three <= foe.defence[q] - foe.tired[a, m, j] / 10
                hurt = (7 + shape.size) * ghost + dice.gap(len(a)) - foe.armour[q] @ (np.array(PLACES) / 100) / 2
                self._wound(foe, a, whom, j, np.where(away, 1, np.maximum(1, np.rint(hurt))), np.full(len(a), CAUSES.index("trampling")))

    # what becomes of the wounded

    def _wound(self, side: _Side, g: np.ndarray, man: np.ndarray, j: np.ndarray, much: np.ndarray, cause: np.ndarray) -> None:
        """Each game and man at most once in a call."""
        real = much > 0
        if not real.any():
            return
        g, man, j, much, cause = g[real], man[real], j[real], much[real], cause[real]
        self.quiet = 0
        was = side.left[g, man, j]
        lost = np.minimum(much, np.maximum(was, 0))
        side.left[g, man, j] = was - much
        side.hurt[g, cause] += lost
        if side.rage.any():
            q = side.place(g, man, 0)
            wild = (side.rage[q] > 0) & (side.left[g, man, j] > 0) & ~side.raging[g, man]
            side.raging[g, man] |= wild & (side.morale[q] + self.dice.gap(len(g)) >= 12)
        fallen = side.left[g, man, j] <= 0
        if fallen.any():
            self._fall(side, g[fallen], man[fallen], j[fallen])

    def _fall(self, side: _Side, g: np.ndarray, man: np.ndarray, j: np.ndarray) -> None:
        """A dead rider takes his horse out of the fight, a dead horse throws its rider. Some have a life to spare, or another shape."""
        if side.width > 1:
            shape = side.shape[g, man]
            thrown = (j == 1) & side.mounted[shape] & (side.left[g, man, 0] > 0)
            if thrown.any():
                a, m = g[thrown], man[thrown]
                q = side.place(a, m, 0)
                hard = np.maximum(0, side.size[q + 1] - side.size[q] + self.dice.gap(len(a)))
                self._wound(side, a, m, np.zeros(len(a), int), hard, np.zeros(len(a), int))
            living = side.left[g, man] > 0
            gone = ~np.where(side.stays[shape], living.any(1), living[:, 0])
        else:
            gone = np.ones(len(g), bool)
        g, man = g[gone & side.up[g, man]], man[gone & side.up[g, man]]
        if not len(g):
            return
        spare = np.array([s.lives for s in side.shapes])[side.shape[g, man]] - side.lost_lives[g, man]
        again, other = spare > 0, (spare <= 0) & (side.shape[g, man] + 1 < len(side.shapes))
        side.lost_lives[g[again], man[again]] += 1
        side.lost_lives[g[other], man[other]] = 0
        side.shape[g[other], man[other]] += 1
        stands = again | other
        side.up[g[~stands], man[~stands]] = False
        a, m = g[stands], man[stands]
        if len(a):
            low = side.shape[a, m] * side.width
            for b in range(side.width):
                side.left[a, m, b] = side.health[low + b]
                side.tired[a, m, b] = side.dose[a, m, b] = side.press[a, m, b] = 0
            side.shield[a, m], side.raging[a, m] = 1, False

    def _breathe(self, side: _Side, other: _Side) -> None:
        """Clouds that the other side gives off."""
        if not other.clouds.any():
            return
        covered = np.minimum(1, (other.clouds[other.shape] * other.up[:, :, None]).sum(1) / AROUND)      # game, sort
        q = side.shape[:, :, None] * side.width + np.arange(side.width)
        for sort, (proof, state) in enumerate(((side.poison_proof, side.dose), (side.fire_proof, side.tired), (side.cold_proof, side.tired))):
            state += CLOUDY[sort] * covered[:, sort, None, None] * (proof[q] < PROOF)

    def _frighten(self, side: _Side, other: _Side) -> None:
        """Fear wears down the courage of all who stand there, until they run together."""
        if not other.fears.any() or side.heart >= FEARLESS:
            return
        around, share = other.fears[other.shape] * other.up, side.up.mean(1)
        fear, men = around.max(1), side.up.sum(1)
        side.disheartened += np.maximum(0, HEART_LOST[0] * (1 - np.exp(-(fear / HEART_LOST[1]) ** 2)) - side.disheartened) * fear / SINKING
        dread = GREATEST_DREAD * (1 - np.exp(-DREAD[0] * men * (around ** DREAD[1]).sum(1)))
        tested = np.where(men > FEW, dread + self.dice.gap(self.games) >= DREADFUL, self.dice.chance(self.games) < FEW_TESTED) & (fear > 0) & (men > 0) & self.on
        run = np.flatnonzero(tested & (side.heart - side.disheartened + np.rint(STANDING * share) + self.dice.gap(self.games) < HOLDS))
        if len(run):
            side.hurt[run, CAUSES.index("fear")] += (np.maximum(0, side.left[run]) * side.up[run][:, :, None]).sum((1, 2))
            side.up[run] = False
            self.quiet = 0

    def _pass(self, side: _Side) -> None:
        """A round goes by."""
        side.press *= EASING ** (1 - BURST)
        asleep = side.tired >= WEARY
        if asleep.any():
            side.tired -= 5 * asleep
        q = side.shape[:, :, None] * side.width + np.arange(side.width)
        if side.recovers.any():
            side.tired = np.maximum(0, side.tired - side.recovers[q])
        if side.dose.any():
            now = np.where(side.dose > 0, np.minimum(np.ceil(side.dose * 0.1), side.dose), 0) * side.up[:, :, None] * (side.left > 0)
            side.dose -= now
            for m in range(side.many):
                for b in range(side.width):
                    g = np.flatnonzero(now[:, m, b] > 0)
                    if len(g):
                        self._wound(side, g, np.full(len(g), m), np.full(len(g), b), now[g, m, b], np.full(len(g), CAUSES.index("poison")))
        if side.regrows.any():
            full = side.health[q]
            grown = np.minimum(full, side.left + np.ceil(full * side.regrows[q]))
            side.left = np.where((side.left > 0) & side.up[:, :, None] & (side.left < full), grown, side.left)

    def told(self) -> Matchup:
        one, two = self.sides
        a, b = one.up.any(1), two.up.any(1)
        left = [float((np.maximum(0, s.left) * s.up[:, :, None]).sum() / self.games / s.whole) for s in self.sides]
        hurt = [dict(zip(CAUSES, (s.hurt.mean(0) / s.whole).tolist())) for s in self.sides]
        return Matchup(float((a & ~b).mean()), float((b & ~a).mean()), float((a == b).mean()), float(self.ended.mean()), left[0], left[1], hurt[0], hurt[1])


@lru_cache(200_000)
def matchup(one: Fighter, two: Fighter, many: tuple[int, int] | None = None, games: int = GAMES) -> Matchup:
    """What comes of it when *many* of the one and of the other meet; without it a full square of each.
    More than a square of them can stand around the foe, up to eight squares."""
    many = many or (one.fits, two.fits)
    many = min(many[0], NEIGHBOURS * one.fits), min(many[1], NEIGHBOURS * two.fits)
    fight = _Fight(one, two, many, games)
    fight.run()
    return fight.told()
