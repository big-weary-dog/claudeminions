"""Fights staged in the real game, to find out how it behaves.

Two armies of your choice are put into neighbouring provinces of a plain copy of a map, lined up and sent at each other, and the game hosts
the month without a window. Several fights go into one month, and several months run side by side, so dozens take seconds.

Nobody can disturb them. No way leads into the two provinces but the one between them, and nobody plays but the two nations. Two nations meet in
the first month. The game fights battles before that month's random events, so no event finds an army waiting.

**Against independents our army waits `WAIT` months first, until the land it attacks has our dominion.** Most lands that the bot attacks in a game have
it: +1 morale for us and -1 for them. A new game has no dominion anywhere, and there we win 2 to 10 attacks in 100 fewer. Whoever wants that asks for it
by name, `Stage(world, dominion=False)`. It waits as long, so that both sides have the same experience.

**Independents stand where the game puts them** (`garrison_lines.py`), since December 2026. Before, their squads were strewn over the field and their
commanders stood in the middle, and Caelum won 3 attacks in 100 more than it did against the same garrisons in games.

**Those who stand up again** (Nidbathed) get one life to spare, which a map file does not give them.

Results in a book carry `mark`, so that books of unlike stages are never joined (`same_stage`).

Priests on both sides can bless everybody after so many rounds. The game then writes down the exact square of every blessed soldier, which
it does not do otherwise; that only works on sacred troops. Stage the same fight with different rounds to see how it goes on.

    stage = Stage(Path("out/Forge_Test"))
    for result in stage.fight([Fight([Squad(65, 20, "line")], [Squad(437, 8)], bless=2)]):
        print(result.battle.winner, result.squares)
"""
from __future__ import annotations

import random
import re
import shutil
import tempfile
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path

from ..ai_wars.play import plane_files
from ..dominions import game_tables, order_codes
from ..dominions.hosted_game import Ground, Match
from . import garrison_lines, matchups
from .battle_log import TICK, Battle, read_battles
from .garrison_lines import HEAD

LEFT, RIGHT = 61, 57                    # the two nations that fight. Both like a mild climate, and that is what their gods give them
CAPTAIN = 34                            # leads whoever has no leader of their own
PRIEST, BLESSING = 4, 220               # how holy the commanders are, and the spell that reaches everyone
VERSION = 3                             # of the stage. It goes up whenever the same fight would come out otherwise than before
TRIAL = 30                              # militia, to try a province out
TRIES = 3
WAIT = 4                                # months until our dominion is everywhere, and both sides are about as experienced as garrisons in games
TAXPAYERS = 30000                       # in the land of an army that waits
AT_ONCE = 5                             # games side by side
SQUARE = re.compile(r"\(unr (\d+), hp -?\d+, lnr -?\d+ \[(\d+),(\d+)\]\)")
CLOSEST = re.compile(r"Closest enemy \(for .+, w -?\d+\) = .+, dist (\d+),")
GROUP = re.compile(r"putgrouporder (\d+) -?\d+ (-?\d+) \d+")
DROP = set("land setland commander comname units bodyguards feature knownfeature owner gate neighbourspec poptype fort temple lab unrest "
           "start neighbour population defence xp randomequip additem killfeatures clearmagic specstart batmap skybox groundcol rockcol fogcol".split())


class StageError(Exception):
    """A fight that could not be staged."""


class Upset(StageError):
    """Something happened to one army before it could march. The other fights of that month are fine."""


@dataclass(frozen=True)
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
    chiefs: list[int] = field(default_factory=list)                     # the types of the commanders of the independents
    leaders: int = 1                                                    # commanders on the left, more if its squads need them
    captains: list[int] = field(default_factory=list)                   # their types, in place of so many plain commanders
    front: int = 0                                                      # so many of the captains, the last ones, go for the closest enemy themselves
    told: Callable | None = None                                        # (view, commander, land) -> None: sorts his men and orders them, in place of
                                                                        # what the squads on the left say. Squad i goes to captain i modulo their number
    left_experience: int | Mapping[int, int] | None = None              # leaders too: one number, or by type. None is what the stage gives everybody
    right_experience: int | Mapping[int, int] | None = None

    def __post_init__(self) -> None:
        if self.wild and len(self.right) > (room := HEAD * max(1, len(self.chiefs))):
            raise StageError(f"Independents with {len(self.right)} types of troops need more leaders: these have room for {room}, {HEAD} each.")


Who = tuple[str, int, int]                                              # "left" or "right", which squad, which man of it


@dataclass
class Result:
    battle: Battle
    squares: list[tuple[Who, int, int, int]] = field(default_factory=list)       # who, moment, x, y
    distances: list[tuple[Who, Who, int, int]] = field(default_factory=list)     # who, whom, moment, how far the game says it is
    fought: dict[str, Counter] = field(default_factory=dict)            # "left" and "right": how many of each type took part, leaders too
    missing: dict[str, Counter] = field(default_factory=dict)           # who was ordered and did not
    strangers: dict[str, Counter] = field(default_factory=dict)         # who was not ordered and did

    @property
    def spoiled(self) -> str:
        """What else than the fight that was ordered took place, or nothing."""
        if not self.fought:
            return "a nation held the land" if self.battle.defender else "nobody could be told"
        return " and ".join(f"{what} on the {side}" for what, who in (("strangers", self.strangers), ("men missing", self.missing))
                            for side in ("left", "right") if who[side])


def bare(world: Path, new: Path, joined: Iterable[tuple[int, int]] = ()) -> Path:
    """A copy of a map under the name of the folder *new*, with nobody and nothing in it. Its main plane is all plains and sea, and there is
    no way from one province to another except between those *joined*.

    Every plane's file has to name its picture anew. A plane whose picture is missing gets no lands, and the game then lays its ground,
    rock walls and all, over the lands of the main plane, where nobody can go any more."""
    old = plane_files(world)[0].stem
    shutil.copytree(world, new)
    for file in list(new.iterdir()):
        file.rename(file.with_name(file.name.replace(old, new.name)))
    for i, file in enumerate(plane_files(new)):
        text = file.read_text("utf-8").replace(old, new.name)
        text = "\n".join(line for line in text.split("\n") if not (line.startswith("#") and line[1:].split(" ")[0] in DROP))
        if not i:
            text = re.sub(r"^#terrain (\d+) (\d+)", lambda m: f"#terrain {m[1]} {int(m[2]) & 4}", text, flags=re.M)
            text = "\n".join([text.rstrip("\n"), *(f"#neighbour {a} {b}" for a, b in joined), ""])
        file.write_text(text, "utf-8")
    return new


class Stage:
    def __init__(self, world: Path, folder: Path | None = None, exact: bool = True, pairs: list[tuple[int, int]] | None = None, dominion: bool = True,
                 nations: tuple[int, int] = (LEFT, RIGHT)):
        """A fight that others joined, or that somebody missed, is refused. Without *exact*, those whom our commanders cannot lead may stay
        away. *pairs* is what an earlier stage on the same map found out, which saves it doing that again. *dominion* is whether
        the lands of independents have ours. Between two nations nobody waits and there is none.
        Only a stage of another kind has other *nations*."""
        self.dominion, self.nations = dominion, nations
        self.refused: list[Result] = []
        self.world, self.folder, self.exact = Path(world), folder, exact
        self.ground = Ground.read(self.world)
        self.map = next(self.world.glob("*.map"))
        text = self.map.read_text("utf-8")
        self.starts = [int(p) for p in re.findall(r"^#start (\d+)", text, re.M)][:2]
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

    def months(self, fights: list[Fight]) -> Iterator[list[tuple[int, Result | None]]]:
        """The same for very many: whatever is finished comes at once, as (place in the list, result). A fight that something came
        in the way of is tried again elsewhere, and gives None when that keeps happening. It does not stop the others."""
        many, left = max(1, len(self.pairs)), list(range(len(fights)))
        with ThreadPoolExecutor(AT_ONCE) as pool:
            for last in [False] * (TRIES - 1) + [True]:
                jobs = {pool.submit(self._host, [fights[i] for i in part], False): part
                        for part in (left[i:i + many] for i in range(0, len(left), many))}
                left = []
                for done in as_completed(jobs):
                    results = list(zip(jobs[done], done.result()))
                    left += [i for i, r in results if r is None]
                    yield [(i, r) for i, r in results if r or last]
                left = left[1:] + left[:1]                              # so that nobody meets the same bad place again

    # the place

    @property
    def pairs(self) -> list[tuple[int, int]]:
        """Neighbours where armies stay as they are staged. Some provinces have guards of their own, so it is tried out once."""
        if self._pairs is None:
            lines = [line for p in self.land for line in self._army(p, self.nations[1 - p % 2], [Squad(TRIAL, 1)], None)]
            match = self._game(lines, joined=())
            match.host()
            good = {}
            for n in self.nations:
                view = match.view(n)
                came = {u.province for u in view.orders.units.values() if u.owner == n and u.kind == TRIAL}
                good |= {p: n for p in self.land if p in came and p in view.mine and (p % 2 == 1) == (n == self.nations[0])}
            self._tidy(match)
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
    def _army(province: int, nation: int | None, squads: list[Squad], bless: int | None, guards: int = 0,
              chiefs: Sequence[int] = (), leaders: int = 1) -> list[str]:
        """The map lines for one army, led by *chiefs*. They go by number, for the game takes a name for the first type that has it."""
        if not nation:
            out = [f"#land {province}"]
            for k, own in garrison_lines.shared_out(chiefs or [CAPTAIN], [(s.kind, s.count) for s in squads], random.Random()):
                out += [f"#commander {k}", *(f"#units {n} {kind}" for kind, n in own)]          # several squads under one cost them morale
            return out
        out = [f"#land {province}", f"#owner {nation}", f"#defence {guards}"]
        for n, i in enumerate(range(0, max(max(leaders, len(chiefs)) * HEAD - HEAD + 1, len(squads)), HEAD)):
            out.append(f"#commander {chiefs[n] if n < len(chiefs) else CAPTAIN}")
            if bless is not None:
                out.append(f"#mag_priest {PRIEST}")
            kinds: Counter = Counter()
            for s in squads[i:i + HEAD]:
                kinds[s.kind] += s.count
            out += [f"#units {n} {kind}" for kind, n in kinds.items()]
        return out

    def _game(self, lines: list[str], joined: Iterable[tuple[int, int]] | None = None) -> Match:
        """A new game on a bare copy of the map: nothing in it but what *lines* put there, and no ways but between those *joined*, which are
        the pairs unless told otherwise. The two nations are at war from the start."""
        root = Path(tempfile.mkdtemp(prefix="staged_", dir=self.folder))
        new = bare(self.world, root / "Staged", self.pairs if joined is None else joined)
        text = (new / "Staged.map").read_text("utf-8")
        homes = [f"#specstart {n} {p}" for n, p in zip(self.nations, self.starts)]
        (new / "Staged.map").write_text("\n".join([text, *homes, "", *lines, ""]), "utf-8")
        return Match.create(root / "game", new, seats=list(self.nations), seed=3, god="imprisoned", diplomacy=False)

    # the fights

    def _month(self, fights: list[Fight]) -> list[Result]:
        for _ in range(TRIES - 1):
            try:
                return self._host(fights)
            except StageError:                                          # something happened to an army before it could march
                pass
        return self._host(fights)

    def _host(self, fights: list[Fight], strict: bool = True) -> list[Result | None]:
        """Host one month with all of them. When something came in the way of a fight, *strict* refuses the lot; otherwise it gives None."""
        if len({f.wild for f in fights}) > 1:
            raise StageError("Fights against independents and fights between nations need a stage each: only the first wait for dominion.")
        lines, squads, places, wait = [], {}, list(zip(self.pairs, fights)), WAIT if fights[0].wild else 0
        for (a, b), f in places:
            lines += self._army(a, LEFT, f.left, f.bless, chiefs=f.captains, leaders=f.leaders)
            if wait:                                                    # without forts the gold for the soldiers runs out
                lines += ["#fort 1", f"#population {TAXPAYERS}", *["#temple"] * self.dominion]
            theirs = self._army(b, None if f.wild else RIGHT, f.right, f.bless, f.guards, f.chiefs)
            squads[b] = sum(line.startswith("#units") for line in theirs)
            lines += theirs
        match = self._game([f"#dominionstr {LEFT} 10", *lines] if wait and self.dominion else lines)
        for _ in range(wait):
            match.host(replays=False)
        who: dict[int, Who] = {}
        for nation, side in ((LEFT, "left"), (RIGHT, "right")):
            if side == "right" and all(f.wild for f in fights):         # it has no army then, and perhaps nobody at all
                continue
            view = match.view(nation)
            for (a, b), f in places:
                if f.wild and side == "right":
                    continue
                try:
                    if wait and self.dominion != ("dominion" in view.reports[b].seen):
                        raise Upset(f"Province {b} should have {'our' if self.dominion else 'no'} dominion.")
                    who |= self._line_up(view, f, side, a if side == "left" else b, b)
                except Upset:
                    if strict:
                        raise
            match.save(view)
        astray = set()                                                  # lands where some independents could not be put in their places
        if any(game_tables.kind(s.kind).stands_up for _, f in places for s in f.left + f.right):
            garrison_lines.spare_lives(match.save_folder / "ftherlnd")
        veterans = {(land, owner): xp for (a, b), f in places
                    for land, owner, xp in ((a, LEFT, f.left_experience), (b, 0 if f.wild else RIGHT, f.right_experience)) if xp is not None}
        if veterans:
            garrison_lines.set_experience(match.save_folder / "ftherlnd", veterans)
        if wait:
            placed = garrison_lines.line_up(match.save_folder / "ftherlnd", {b for (_, b), _ in places}, random.Random())
            astray = {b for b, n in squads.items() if placed[b] != n}
            if astray and strict:
                raise StageError(f"Not every squad of independents was put in its place in {sorted(astray)}.")
        hosted = match.host()
        battles = {b.province: b for b in read_battles(hosted.log, {}, match.turn_file(LEFT).read_bytes(), {})}
        for b in hosted.everywhere:
            if b.province in battles:
                battles[b.province].recorded, battles[b.province].blows = b.recorded, b.blows
        missing = [b for (_, b), _ in places if b not in battles]
        if missing and strict:
            raise StageError(f"Nobody fought in {missing}.")
        results = [_read(battles[b], who, f) if b in battles and b not in astray else None for (_, b), f in places]
        self._tidy(match)
        for i, (r, f) in enumerate(zip(results, fights)):
            if r and not self._as_ordered(r, f):
                self.refused.append(r)
                results[i] = None
        if strict and None in results:
            raise StageError("Others than those ordered fought, or not all of them.")
        return results

    def _as_ordered(self, r: Result, f: Fight) -> bool:
        if not r.fought or any(r.strangers.values()) or r.missing["right"]:
            return False
        return r.missing["left"].total() <= (0 if self.exact else _unled(f))

    def _tidy(self, match: Match) -> None:
        """Throw a game away once it is read, 200 MB each. In a folder that somebody asked for, it stays."""
        if self.folder is None:
            shutil.rmtree(match.folder.parent, ignore_errors=True)

    def _line_up(self, view, f: Fight, side: str, here: int, there: int) -> dict[int, Who]:
        """Give one side its places and orders, and send the left off. Nothing has been ordered when it raises Upset."""
        orders = view.orders
        heads = {c.unit.number for c in orders.commanders}
        due, chiefs = Counter(led_by(f, side)), []
        for c in orders.commanders:                                     # only those we put there, not one who walked in
            if c.unit.province == here and due[c.unit.kind] > 0:
                due[c.unit.kind] -= 1
                chiefs.append(c)
        free = sorted((u for u in orders.units.values() if u.province == here and u.owner == (LEFT if side == "left" else RIGHT)
                       and u.number not in heads), key=lambda u: u.number)
        squads, lots = getattr(f, side), []
        if due.total():
            raise Upset(f"The commanders for province {here} did not appear.")
        for s in squads:
            men = [u for u in free if u.kind == s.kind][:s.count]
            if len(men) < s.count and self.exact:
                raise Upset(f"Only {len(men)} of {s.count} troops of type {s.kind} appeared.")
            free = [u for u in free if u not in men]
            lots.append(men)
        came = sum(map(len, lots))
        if 4 * came < 3 * sum(s.count for s in squads):
            raise Upset(f"Only {came} soldiers came to province {here}.")
        who: dict[int, Who] = {}
        if f.told:
            left = list(chiefs)
            heads = [left.pop(next(i for i, c in enumerate(left) if c.unit.kind == k)) for k in led_by(f, side)]
            for i, chief in enumerate(heads):
                men = {u.number for lot in lots[i::len(heads)] for u in lot}
                orders.join(chief, [u for u in orders.units.values() if u.number in men or u.rider in men])
            who = {u.number: (side, i, k) for i, men in enumerate(lots) for k, u in enumerate(men)}
        for i, (s, men) in enumerate(zip(squads, lots) if not f.told else ()):
            if men:
                chief, place = chiefs[i % len(chiefs)], i // len(chiefs)        # shared out, for each can lead only so many
                orders.join(chief, men, place)
                orders.deploy(chief, place, s.order, s.target, s.formation, s.x, s.y)
                who |= {u.number: (side, i, k) for k, u in enumerate(men)}
        fighters = Counter(f.captains[len(f.captains) - f.front:])
        for c in chiefs:
            if f.told:
                f.told(view, c, there)
                orders.order(c, order_codes.MOVE, there)
                continue
            if side == "left" and fighters[c.unit.kind] > 0:
                fighters[c.unit.kind] -= 1
                orders.stand(c, "attack", "closest", 5 if f.left else order_codes.SQUAD_X, 0)
            else:
                orders.stand(c, "stay behind troops", "none", -order_codes.SQUAD_X, -order_codes.SQUAD_Y)
            if f.bless is not None:
                orders.script(c, (["hold"] * f.bless + [BLESSING] * 5)[:5])
            if side == "left":
                orders.order(c, order_codes.MOVE, there)
        return who


def mark(dominion: bool = True) -> dict:
    """What every result in a book says about the stage it was fought on."""
    return {"dominion": dominion, "stage": VERSION}


def same_stage(rows: Iterable[dict], dominion: bool = True) -> None:
    """A StageError if some results were not fought on the stage of today, or not with or without our dominion as *dominion* says."""
    for r in rows:
        if any(r.get(what) != value for what, value in mark(dominion).items()):
            raise StageError(f"This book has fights of another stage: {'in' if r.get('dominion') else 'without'} our dominion, version {r.get('stage', 1)} "
                             f"where {'in' if dominion else 'without'} and version {VERSION} were asked for. They do not mix: take a new book.")


def led_by(f: Fight, side: str) -> list[int]:
    """The commanders that `Stage._army` puts there."""
    if side == "right" and f.wild:
        return list(f.chiefs) or [CAPTAIN]
    if side == "left" and f.told:                                       # further types are brought by captains who stay at home
        return list(f.captains) or [CAPTAIN]
    own, least = (f.captains, f.leaders) if side == "left" else (f.chiefs, 1)
    return [*own, *[CAPTAIN] * (max(least, len(own), -(-len(getattr(f, side)) // HEAD)) - len(own))]


def _unled(f: Fight) -> int:
    """How many soldiers on the left are more than their commander can lead, shared out as `Stage._line_up` does it."""
    heads = led_by(f, "left")
    return sum(max(0, sum(s.count for s in f.left[i::len(heads)]) - game_tables.kind(k).leads) for i, k in enumerate(heads))


def _riders(kind: int) -> int:
    """How often the game lists such a type for each one we count: two Moose Riders share a moose."""
    more = game_tables.kind(kind).abilities
    return 1 if more.get("coridermnr") else max(1, more.get("nofriders", 1))


def _bearers(there: Counter) -> Counter:
    """Mounts beyond the first under one rider, whom `dismounted` leaves over: a Mallqui is carried by four."""
    out: Counter = Counter()
    for k, n in there.items():
        kind = game_tables.kind(k)
        if kind.rides:
            out[kind.rides.number] += n * (kind.abilities.get("nofmounts", 1) - 1)
    return out


def _took_part(battle: Battle, f: Fight) -> tuple[dict[str, Counter], ...]:
    """Who fought on each side, who of those ordered did not, and who else did. Leaders too, but not province defence. Known only from a turn file."""
    if not battle.certain:
        return {}, {}, {}
    fought, missing, strangers = {}, {}, {}
    for side in ("left", "right"):
        there = Counter(matchups.dismounted(Counter(u.kind for u in battle.units if (u.owner == LEFT) == (side == "left"))))
        there = Counter({k: -(-n // _riders(k)) for k, n in there.items()})
        there -= _bearers(there)
        want = Counter(led_by(f, side))
        for s in getattr(f, side):
            want[s.kind] += s.count
        fought[side], missing[side], strangers[side] = there, want - there, there - want
    return fought, missing, strangers


def _read(battle: Battle, who: dict[int, Who], f: Fight) -> Result:
    out, moment, far = Result(battle), 0, None
    out.fought, out.missing, out.strangers = _took_part(battle, f)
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

    def sign(x: int, y: int) -> str:
        left, right = count[x, y, "left"], count[x, y, "right"]
        return str(min(left, 9)) if left else chr(64 + min(right, 26)) if right else "."

    rows = [f"{y:3} " + "".join(sign(x, y) for x in range(min(xs), max(xs) + 1)) for y in range(min(ys), max(ys) + 1)]
    return f"squares {min(xs)} to {max(xs)}; 1-9 soldiers of the left, A-Z of the right\n" + "\n".join(rows)
