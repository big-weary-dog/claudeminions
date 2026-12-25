"""Fights staged in the real game, to find out how it behaves.

Two armies of your choice are put into neighbouring provinces of a plain copy of a map, lined up and sent at each other, and the game hosts
the month without a window. Several fights go into one month, and several months run side by side, so dozens take seconds.

Priests on both sides can bless everybody after so many rounds. The game then writes down the exact square of every blessed soldier, which
it does not do otherwise; that only works on sacred troops. Stage the same fight with different rounds to see how it goes on.

    stage = Stage(Path("out/Forge_Test"))
    for result in stage.fight([Fight([Squad(65, 20, "line")], [Squad(437, 8)], bless=2)]):
        print(result.battle.winner, result.squares)
"""
from __future__ import annotations

import re
import shutil
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from . import codes
from .battle import TICK, Battle, read_battles
from .match import Ground, Match
from .orders import MOVE

LEFT, RIGHT = 61, 57                    # the two nations that fight; any two would do
OTHERS = 50, 51                         # they get the other starting places, so that nobody starts among the armies
PRIEST, BLESSING = 4, 220               # how holy the commanders are, and the spell that reaches everyone
TRIAL = 30                              # militia, to try a province out
HEAD = 5                                # squads to a commander
TRIES = 3
AT_ONCE = 5                             # games side by side
SQUARE = re.compile(r"\(unr (\d+), hp -?\d+, lnr -?\d+ \[(\d+),(\d+)\]\)")
CLOSEST = re.compile(r"Closest enemy \(for .+, w -?\d+\) = .+, dist (\d+),")
GROUP = re.compile(r"putgrouporder (\d+) -?\d+ (-?\d+) \d+")
DROP = set("land setland commander comname units bodyguards feature knownfeature owner gate neighbourspec poptype fort temple lab unrest "
           "population defence xp randomequip additem killfeatures clearmagic specstart batmap skybox groundcol rockcol fogcol".split())


class StageError(Exception):
    """A fight that could not be staged."""


@dataclass
class Squad:
    kind: int
    count: int
    formation: str = "box"
    x: int = 0                                                          # towards the foe
    y: int = 0
    order: str = "attack"
    target: str = "closest"


@dataclass
class Fight:
    left: list[Squad]                                                   # they march in from the left
    right: list[Squad]
    guards: int = 0                                                     # province defence on the right
    wild: bool = False                                                  # the right side are independents, who line up in their own way
    bless: int | None = None                                            # after how many rounds (0 to 4) the squares are written down


Who = tuple[str, int, int]                                              # "left" or "right", which squad, which man of it


@dataclass
class Result:
    battle: Battle
    squares: list[tuple[Who, int, int, int]] = field(default_factory=list)       # who, moment, x, y
    distances: list[tuple[Who, Who, int, int]] = field(default_factory=list)     # who, whom, moment, how far the game says it is


class Stage:
    def __init__(self, world: Path, folder: Path | None = None, exact: bool = True, pairs: list[tuple[int, int]] | None = None):
        """With *exact*, a fight in which a soldier is missing is refused. Without, it goes on as long as most of a side came. *pairs* is
        what an earlier stage on the same map found out, which saves it doing that again."""
        self.world, self.folder, self.exact = Path(world), folder, exact
        self.ground = Ground.read(self.world)
        self.map = next(self.world.glob("*.map"))
        text = self.map.read_text("utf-8")
        self.starts = [int(p) for p in re.findall(r"^#start (\d+)", text, re.M)][:4]
        self.wet = {int(p) for p, bits in re.findall(r"^#terrain (\d+) (\d+)", text, re.M) if int(bits) & 4}
        size = max(int(p) for p in re.findall(r"^#terrain (\d+)", text, re.M))
        self.land = [p for p in range(1, size + 1) if p not in self.wet and p not in self.starts]
        self._pairs = pairs

    def fight(self, fights: list[Fight]) -> list[Result]:
        """Let the game fight all of them. The results are in the same order."""
        many = max(1, len(self.pairs))
        with ThreadPoolExecutor(AT_ONCE) as pool:
            done = pool.map(self._month, [fights[i:i + many] for i in range(0, len(fights), many)])
            return [r for month in done for r in month]

    # the place

    @property
    def pairs(self) -> list[tuple[int, int]]:
        """Neighbours where armies stay as they are staged. Some provinces have guards of their own, so it is tried out once."""
        if self._pairs is None:
            lines = [line for p in self.land for line in self._army(p, LEFT if p % 2 else RIGHT, [Squad(TRIAL, 1)], None)]
            match = self._game(lines)
            good = {}
            for n in (LEFT, RIGHT):
                view = match.view(n)
                came = {u.province for u in view.orders.units.values() if u.owner == n and u.kind == TRIAL}
                good |= {p: n for p in self.land if p in came and p in view.mine and (p % 2 == 1) == (n == LEFT)}
            links = {p: [q for q in self.ground.links.get(p, []) if q in good] for p in good}
            self._pairs, used = [], set()
            for p in sorted(links, key=lambda p: len(links[p])):        # those with the fewest neighbours first
                q = next((q for q in sorted(links[p], key=lambda q: len(links[q])) if q not in used), None)
                if p not in used and q is not None:
                    self._pairs.append((p, q))
                    used |= {p, q}
            if not self._pairs:
                raise StageError(f"No two neighbouring provinces of {self.world.name} can be used to stage a fight.")
        return self._pairs

    @staticmethod
    def _army(province: int, nation: int | None, squads: list[Squad], bless: int | None, guards: int = 0) -> list[str]:
        out = [f"#land {province}"] + ([f"#owner {nation}", f"#defence {guards}"] if nation else [])
        for i in range(0, max(1, len(squads)), HEAD):
            out.append('#commander "Commander"')
            if bless is not None:
                out.append(f"#mag_priest {PRIEST}")
            kinds: Counter = Counter()
            for s in squads[i:i + HEAD]:
                kinds[s.kind] += s.count
            out += [f"#units {n} {kind}" for kind, n in kinds.items()]
        return out

    def _game(self, lines: list[str]) -> Match:
        """A new game on a bare copy of the map: nothing in it but what *lines* put there."""
        root = Path(tempfile.mkdtemp(prefix="staged_", dir=self.folder))
        old, new = self.map.stem, root / "Staged"
        shutil.copytree(self.world, new)
        for file in list(new.iterdir()):
            file.rename(file.with_name(file.name.replace(old, "Staged")))
        text = (new / "Staged.map").read_text("utf-8").replace(old, "Staged")
        text = "\n".join(line for line in text.split("\n") if not (line.startswith("#") and line[1:].split(" ")[0] in DROP))
        text = re.sub(r"^#terrain (\d+) (\d+)", lambda m: f"#terrain {m[1]} {int(m[2]) & 4}", text, flags=re.M)
        homes = [f"#specstart {n} {p}" for n, p in zip((LEFT, RIGHT, *OTHERS), self.starts)]
        (new / "Staged.map").write_text("\n".join([text, *homes, "", *lines, ""]), "utf-8")
        match = Match.create(root / "game", new, seats=[LEFT, RIGHT], level="easy", seed=3)
        for one, other in ((LEFT, RIGHT), (RIGHT, LEFT)):
            view = match.view(one)
            view.orders.declare_war(other)
            match.save(view)
        match.host()
        return match

    # the fights

    def _month(self, fights: list[Fight]) -> list[Result]:
        for _ in range(TRIES - 1):
            try:
                return self._host(fights)
            except StageError:                                          # something happened to an army before it could march
                pass
        return self._host(fights)

    def _host(self, fights: list[Fight]) -> list[Result]:
        lines, places = [], list(zip(self.pairs, fights))
        for (a, b), f in places:
            lines += self._army(a, LEFT, f.left, f.bless) + self._army(b, None if f.wild else RIGHT, f.right, f.bless, f.guards)
        match = self._game(lines)
        who: dict[int, Who] = {}
        for nation, side in ((LEFT, "left"), (RIGHT, "right")):
            view = match.view(nation)
            orders = view.orders
            heads = {c.unit.number for c in orders.commanders}
            for (a, b), f in places:
                if f.wild and side == "right":
                    continue
                here = a if side == "left" else b
                chiefs = [c for c in orders.commanders if c.unit.province == here]
                free = [u for u in orders.units.values() if u.province == here and u.owner == nation and u.number not in heads]
                squads, came = getattr(f, side), 0
                if len(chiefs) < -(-len(squads) // HEAD):
                    raise StageError(f"The commanders for province {here} did not appear.")
                for i, s in enumerate(squads):
                    men = sorted((u for u in free if u.kind == s.kind), key=lambda u: u.number)[:s.count]
                    came += len(men)
                    if len(men) < s.count and self.exact:
                        raise StageError(f"Only {len(men)} of {s.count} troops of type {s.kind} appeared.")
                    if not men:
                        continue
                    free = [u for u in free if u not in men]
                    chief, n = chiefs[i // HEAD], i % HEAD
                    orders.join(chief, men, n)
                    orders.deploy(chief, n, s.order, s.target, s.formation, s.x, s.y)
                    who |= {u.number: (side, i, k) for k, u in enumerate(men)}
                if 4 * came < 3 * sum(s.count for s in squads):
                    raise StageError(f"Only {came} soldiers came to province {here}.")
                for c in chiefs:
                    orders.stand(c, "stay behind troops", "none", -codes.SQUAD_X, -codes.SQUAD_Y)
                    if f.bless is not None:
                        orders.script(c, (["hold"] * f.bless + [BLESSING] * 5)[:5])
                    if side == "left":
                        orders.order(c, MOVE, b)
            match.save(view)
        hosted = match.host()
        log = hosted.log
        battles = {b.province: b for b in read_battles(log, {}, match.turn_file(LEFT).read_bytes(), {})}
        for b in hosted.everywhere:
            if b.province in battles:
                battles[b.province].recorded = b.recorded
        missing = [b for (_, b), _ in places if b not in battles]
        if missing:
            raise StageError(f"Nobody fought in {missing}.")
        return [_read(battles[b], who) for (_, b), _ in places]


def _read(battle: Battle, who: dict[int, Who]) -> Result:
    out, moment, far = Result(battle), 0, None
    for line in battle.lines:
        if TICK.match(line):
            moment, far = moment + 1, None
        elif m := CLOSEST.match(line):
            far = int(m[1])
        elif m := GROUP.match(line):
            one, other = who.get(int(m[1])), who.get(int(m[2]))
            if far is not None and one and other:
                out.distances.append((one, other, moment, far))
            far = None
        for unit, x, y in SQUARE.findall(line):
            if int(unit) in who:
                out.squares.append((who[int(unit)], moment, int(x), int(y)))
    return out


def picture(result: Result) -> str:
    """The field with every soldier whose square is known: a digit for how many stand in it, or a letter for the right side."""
    first: dict[Who, tuple[int, int]] = {}
    for one, _, x, y in result.squares:
        first.setdefault(one, (x, y))
    if not first:
        return "No squares were written down. They are when the fight has bless= and the troops are sacred."
    count = Counter((x, y, one[0]) for one, (x, y) in first.items())
    xs, ys = [x for x, _ in first.values()], [y for _, y in first.values()]
    rows = []
    for y in range(min(ys), max(ys) + 1):
        row = [str(min(count[x, y, "left"], 9)) if count[x, y, "left"] else chr(64 + min(count[x, y, "right"], 26)) if count[x, y, "right"] else "."
               for x in range(min(xs), max(xs) + 1)]
        rows.append(f"{y:3} " + "".join(row))
    return f"squares {min(xs)} to {max(xs)}; 1-9 soldiers of the left, A-Z of the right\n" + "\n".join(rows)
