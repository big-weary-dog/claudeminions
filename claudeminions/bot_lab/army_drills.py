"""Armies tried out in many small staged battles, so that recruiting and tactics are settled before a game is played.

The foes are garrisons of independents that the bots really met, kept in garrisons.json with their commanders. Every army fights the same
ones, so two armies differ only by what was changed. Each result is written to a file as it comes, and a fight that is already
there is not fought again: asking for more fights adds to what is known.

    range_ = Range(Path("out/Forge_Test"), Path("out/drills/fights.jsonl"))
    hold = Army.read("hold", "25 Spire Horn Warrior line 5 0 hold and attack/closest", nation=71)
    rear = Army.read("rear", "25 Spire Horn Warrior box 5 9 fly and attack/commanders", nation=71)
    print(versus(range_, rear, hold))
    for score in race(range_, purchases(budget(71, Path("out/Forge_Test")))): print(score)
"""
from __future__ import annotations

import json
import random
import re
import tempfile
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, replace
from functools import cached_property, partial
from itertools import combinations
from pathlib import Path
from types import SimpleNamespace
from statistics import mean, stdev

from ..battles import matchups, unit_roles
from ..battles.staged_battles import LEFT, Fight, Squad, Stage, StageError, led_by, mark, same_stage
from ..bot.questions.land_production import Means
from ..bot.decisions import formations
from ..bot.decisions.month import Month
from ..bot.questions import land_production, recruitable_units
from ..dominions import game_tables, order_codes
from ..dominions.hosted_game import Match

GARRISONS = Path(__file__).parents[1] / "battles" / "learned" / "garrisons.json"
SQUAD = re.compile(rf"(\d+) (.+?)(?: ({'|'.join(sorted(order_codes.FORMATIONS, key=len, reverse=True))}))?(?: (-?\d+) (-?\d+))?(?: ([a-z ]+)/([a-z ]+))?$")
SPLITS = (0.5,)                         # how a mixed purchase divides the money
KEEP = 0.5                              # of the armies in a race, how many go on to the next round


LED_BY = " led by "
AS_THE_BOT = " as our bot orders against "


class DrillError(Exception):
    """An army or a drill that makes no sense."""


# armies

def squads(text: str, among: Iterable[int] = ()) -> list[Squad]:
    """"20 Militia line 3 -4 hold and attack/closest, 5 419". Several types can share a name: those *among* a nation's come first, and a name that
    still fits several is refused, because they fight differently."""
    out, among = [], tuple(among)
    for part in text.split(","):
        m = SQUAD.match(part.strip())
        if not m:
            raise DrillError(f'"{part.strip()}" is not a squad. Write for example "20 Militia line".')
        number = int(m[2]) if m[2].isdigit() else _only(m[2], among)
        out.append(Squad(number, int(m[1]), m[3] or "box", int(m[4] or 0), int(m[5] or 0), m[6] or "attack", m[7] or "closest"))
    return out


def _only(name: str, among: Iterable[int]) -> int:
    fits = named(name, among) or named(name)
    if not fits:
        raise DrillError(f"No troops are called {name}.")
    if len(fits) > 1:
        raise DrillError(f"{len(fits)} types are called {name}. Write the number of the one you mean:\n" + "\n".join(f"  {described(k)}" for k in fits))
    return fits[0]


def named(name: str, among: Iterable[int] | None = None) -> list[int]:
    """The numbers of all types of that name, or of those *among* some."""
    kinds = game_tables.kinds() if among is None else map(game_tables.kind, dict.fromkeys(among))
    return [k.number for k in kinds if k.name.lower() == name.lower()]


def described(kind: int) -> str:
    """The number of a type, and what tells it from others of its name."""
    k = game_tables.kind(kind)
    return f"{k.number} {k.name}: {', '.join(k.armour) or 'no armour'}; {', '.join(k.weapons) or 'no weapon'}"


def troops_of(nation: int) -> tuple[int, ...]:
    n = game_tables.nation(nation)
    return n.home_troops + n.troops + n.open_troops


@dataclass(frozen=True)
class Army:
    name: str
    squads: tuple[Squad, ...]
    leaders: tuple[int, ...] = ()       # the types of its commanders; without any, plain ones lead
    scouted: tuple[int, ...] | None = None      # if given, the bot's own code draws it up, against these types that a scout named. Squads then only say who is there

    @classmethod
    def read(cls, name: str, text: str, nation: int = 0) -> Army:
        """Squads, and then perhaps who leads them, by number: "25 39 line led by 35+35"."""
        text, bot, seen = text.partition(AS_THE_BOT)
        men, _, heads = text.partition(LED_BY)
        if heads and not all(h.strip().isdigit() for h in heads.split("+")):
            raise DrillError(f'"{heads}" are no numbers of commanders. Write for example "25 39 led by 35+35".')
        return cls(name, tuple(squads(men, troops_of(nation) if nation else ())), tuple(int(h) for h in heads.split("+")) if heads else (),
                   tuple(map(int, filter(None, seen.split("+")))) if bot else None)

    @property
    def key(self) -> str:
        men = ", ".join(f"{s.count} {s.kind} {s.formation} {s.x} {s.y} {s.order}/{s.target}" for s in self.squads)
        return (men + (LED_BY + "+".join(map(str, self.leaders)) if self.leaders else "")
                + (AS_THE_BOT + "+".join(map(str, self.scouted)) if self.scouted is not None else ""))

    def against(self, foe: Garrison) -> Fight:
        return Fight(list(self.squads), [Squad(k, n) for k, n in foe.troops], wild=True, chiefs=list(foe.chiefs), captains=list(self.leaders),
                     told=None if self.scouted is None else partial(drawn_up_by_the_bot, self.scouted))

    @cached_property
    def gold(self) -> int:
        return sum(s.count * game_tables.gold(s.kind) for s in self.squads)

    def __add__(self, other: Army) -> Army:
        return Army(f"{self.name} + {other.name}", self.squads + other.squads, self.leaders + other.leaders)


class _Told:
    """What a player knows, but of one land only what a scout said."""

    def __init__(self, view, land: int, scouted: tuple[int, ...]):
        self._view, self.averages, self.counted, self.leaders = view, {}, {}, {}
        self.reports = {**view.reports, land: SimpleNamespace(scouted=SimpleNamespace(kinds=scouted, units=len(scouted)))}

    def __getattr__(self, name: str):
        return getattr(self._view, name)


def drawn_up_by_the_bot(scouted: tuple[int, ...], view, leader, land: int) -> None:
    """The squads, places and orders that our bot gives this commander's men on the way to *land*."""
    m = Month(_Told(view, land, scouted))
    if not m.do(*formations.FORMATION(m, leader, land), quiet=True):
        raise StageError(f"The bot could not draw up the men of {leader.name}.")


# foes

@dataclass(frozen=True)
class Garrison:
    chiefs: tuple[int, ...]             # the types of the commanders
    troops: tuple[tuple[int, int], ...] # (type, number)

    @classmethod
    def read(cls, key: str) -> Garrison:
        chiefs, _, men = key.partition(": ")
        return cls(tuple(map(int, chiefs.split("+"))), tuple((int(k), int(n)) for k, n in (part.split("x") for part in men.split())))

    @property
    def key(self) -> str:
        return "+".join(map(str, self.chiefs)) + ": " + " ".join(f"{k}x{n}" for k, n in self.troops)

    def __str__(self) -> str:
        return ", ".join([game_tables.kind(k).name for k in self.chiefs] + [f"{n} {game_tables.kind(k).name}" for k, n in self.troops])


def garrisons() -> list[Garrison]:
    return [Garrison(tuple(g["chiefs"]), tuple(map(tuple, g["troops"]))) for g in json.loads(GARRISONS.read_text("utf-8"))]


def keep(lot: list[Garrison]) -> None:
    GARRISONS.write_text("[\n" + ",\n".join(json.dumps({"chiefs": g.chiefs, "troops": g.troops}) for g in lot) + "\n]\n", "utf-8")


def collect(files: Iterable[Path], months: int = 8, most: int = 200) -> list[Garrison]:
    """The garrisons that were met in recorded games (scripts/measure_expansion.py), each once, picked without favour."""
    met = {}
    for file in files:
        for game in json.loads(Path(file).read_text("utf-8"))["games"]:
            for f in game["fights"]:
                if f["foe"] == 0 and f["month"] <= months:
                    here = Counter(matchups.dismounted({int(k): n for k, n in f["theirs"].items()}))
                    g = Garrison(tuple(f["chiefs"]), tuple(sorted((here - Counter(f["chiefs"])).items())))
                    if g.troops and g.chiefs:
                        met[g.key] = g
    lot = [met[k] for k in sorted(met)]
    return random.Random(1).sample(lot, min(most, len(lot)))


# fights

@dataclass(frozen=True)
class Bout:
    won: bool
    lost: float                         # the share of the army's gold that died

    @property
    def merit(self) -> float:
        """What an expanding party is after: to win and to be able to go on."""
        return self.won * (1 - self.lost)


class Range:
    """A place to fight, and everything that was fought there."""

    def __init__(self, world: Path, book: Path, foes: list[Garrison] | None = None, folder: Path | None = None, exact: bool = False, dominion: bool = True):
        """With *exact*, a fight counts only if everybody who was ordered took part and nobody else. For *dominion* see `Stage`. A book keeps to one of the two."""
        self.book, self.foes = Path(book), foes or garrisons()
        self.known: dict[tuple[str, str], Bout] = {}
        self.failed, self.short, self.exact = 0, 0, exact
        places = self.book.with_suffix(f".{Path(world).name}.places")
        self.stage = Stage(world, folder, exact=exact, dominion=dominion, pairs=json.loads(places.read_text()) if places.exists() else None)
        self.book.parent.mkdir(parents=True, exist_ok=True)
        if not places.exists():
            places.write_text(json.dumps(self.stage.pairs))
        if self.book.exists():
            rows = [json.loads(line) for line in self.book.read_text("utf-8").splitlines()]
            same_stage(rows, dominion)
            for d in rows:
                self.known[d["army"], d["foe"]] = Bout(d["won"], d["lost"])

    def fight(self, armies: Iterable[Army], foes: Iterable[int]) -> None:
        """Every army against each of these foes (their places in the list), leaving out what is known."""
        foes = list(foes)
        self.meet((a, self.foes[f]) for f in foes for a in armies)

    def meet(self, pairs: Iterable[tuple[Army, Garrison]]) -> None:
        """Each of these armies against its own foe, leaving out what is known."""
        jobs = {(a.key, g.key): (a, g) for a, g in pairs}
        jobs = [(key, *job) for key, job in jobs.items() if key not in self.known]
        with self.book.open("a", encoding="utf-8") as out:
            for results in self.stage.months([a.against(g) for _, a, g in jobs]):
                for i, result in results:
                    if result is None:
                        self.failed += 1
                        continue
                    key, army, foe = jobs[i]
                    if self.exact:
                        _same(result.fought, army.against(foe))
                    self.short += bool(result.missing.get("left"))
                    fell = result.battle.fallen()
                    dead = sum(min(n, fell[game_tables.kind(k).name, "attacker"]) * game_tables.gold(k) for k, n in _counts(army).items())
                    self.known[key] = bout = Bout(result.battle.winner == LEFT, round(dead / max(1, army.gold), 3))
                    out.write(json.dumps({"army": key[0], "foe": key[1], "won": bout.won, "lost": bout.lost, **mark(self.stage.dominion)}) + "\n")
                out.flush()

    def bouts(self, army: Army, foes: Iterable[int] | None = None) -> dict[int, Bout]:
        which = range(len(self.foes)) if foes is None else foes
        return {f: self.known[key] for f in which if (key := (army.key, self.foes[f].key)) in self.known}


def _same(fought: dict[str, Counter], ordered: Fight) -> None:
    for side, squads_ in (("left", ordered.left), ("right", ordered.right)):
        want = Counter(led_by(ordered, side))
        for s in squads_:
            want[s.kind] += s.count
        if fought.get(side) != want:
            raise DrillError(f"Others fought on the {side} than were ordered. Ordered: {dict(want)}. Fought: {dict(fought.get(side, {}))}.")


def _counts(army: Army) -> Counter:
    out: Counter = Counter()
    for s in army.squads:
        out[s.kind] += s.count
    return out


# what comes of it

@dataclass(frozen=True)
class Score:
    army: Army
    fights: int
    won: float
    lost: float
    merit: float

    def __str__(self) -> str:
        return f"{self.merit:5.2f}  won {self.won:4.0%}, lost {self.lost:4.0%} of its gold, {self.fights:3} fights, {self.army.gold:4} gold  {self.army.name}"


def score(place: Range, army: Army, foes: Iterable[int] | None = None) -> Score:
    b = list(place.bouts(army, foes).values())
    if not b:
        raise DrillError(f"{army.name} has not fought.")
    return Score(army, len(b), mean(x.won for x in b), mean(x.lost for x in b), mean(x.merit for x in b))


@dataclass(frozen=True)
class Versus:
    """How much better the first army does than the second against the same foes."""
    one: Score
    other: Score
    gain: float
    unsure: float                       # two standard errors

    @property
    def clear(self) -> bool:
        return abs(self.gain) > self.unsure

    def __str__(self) -> str:
        word = "no clear difference" if not self.clear else f"{self.one.army.name if self.gain > 0 else self.other.army.name} is better"
        return f"{self.one}\n{self.other}\n  difference {self.gain:+.2f} ± {self.unsure:.2f}: {word}"


def paired(place: Range, one: Army, other: Army) -> Versus:
    a, b = place.bouts(one), place.bouts(other)
    both = [f for f in a if f in b]
    if len(both) < 2:
        raise DrillError(f"{one.name} and {other.name} have met fewer than two of the same foes.")
    gaps = [a[f].merit - b[f].merit for f in both]
    return Versus(score(place, one, both), score(place, other, both), mean(gaps), 2 * stdev(gaps) / len(gaps) ** 0.5)


def versus(place: Range, one: Army, other: Army, fights: int = 48) -> Versus:
    place.fight([one, other], range(min(fights, len(place.foes))))
    return paired(place, one, other)


def race(place: Range, armies: list[Army], first: int = 8, last: int = 48) -> list[Score]:
    """Rank many armies cheaply: all fight a few times, the better half goes on to twice as many, and so on. Best first.

    Those that fell out earlier come after those that went on, however lucky they were in their few fights."""
    left, out, n = list(armies), [], min(first, len(place.foes))
    while True:
        place.fight(left, range(n))
        ranked = sorted((score(place, a, range(n)) for a in left if place.bouts(a, range(n))), key=lambda s: -s.merit)
        if n >= min(last, len(place.foes)) or len(ranked) <= 1:
            return ranked + out
        stay = max(2, round(len(ranked) * KEEP))
        out = ranked[stay:] + out
        left, n = [s.army for s in ranked[:stay]], min(2 * n, last, len(place.foes))


# what to try

@dataclass(frozen=True)
class Budget:
    """What a nation's capital can spend in its first month."""
    nation: int
    gold: int
    means: Means
    prices: dict[int, int]


def budget(nation: int, world: Path) -> Budget:
    with tempfile.TemporaryDirectory(prefix="budget_", ignore_cleanup_errors=True) as folder:
        view = Match.create(Path(folder) / "game", world, seats=[nation], seed=1).view()
        return Budget(nation, view.orders.gold, land_production.means(view, view.home), dict(recruitable_units.hiring(view, view.home)["troops"]))


def afford(b: Budget, kind: int, share: float = 1.0, months: int = 2) -> int:
    """How many of them that share of so many months' gold, resources and recruitment points buys."""
    k = game_tables.kind(kind)
    most = [b.gold * months * share / b.prices[kind], b.means.arms * months * share / max(1, k.arms), b.means.points * months * share / max(1, k.points)]
    if k.sacred:
        most.append(b.means.holy * months / k.holy)
    if (limit := k.value(game_tables.LIMIT)) > 0:                       # it is -1 or -2 for two giants, which is no number of soldiers
        most.append(limit * months)
    return int(min(most))


def drawn_up(kind: int, count: int) -> Squad:
    """Placed and ordered the way our bot does it."""
    o = unit_roles.ORDERS[unit_roles.role(kind)]
    return Squad(kind, count, o.formation, o.x, o.y, o.order, o.target)


def purchases(b: Budget, months: int = 2, mixed: bool = True) -> list[Army]:
    """Every sort of troops alone, and every two of them together, for so many months of everything the capital brings in."""
    def lot(kind: int, share: float) -> Army | None:
        n = afford(b, kind, share, months)
        return Army(f"{n} {game_tables.kind(kind).name}", (drawn_up(kind, n),)) if n else None
    can = [k for k in b.prices if game_tables.kind(k).map_move]
    out = [a for k in can if (a := lot(k, 1.0))]
    if mixed:
        out += [one + other for p, q in combinations(can, 2) for s in SPLITS if (one := lot(p, s)) and (other := lot(q, 1 - s))]
    return out


def tactics(army: Army, which: int = 0) -> list[Army]:
    """The same army with one of its squads ordered and placed in every way worth trying."""
    def with_(name: str, **new) -> Army:
        s = replace(army.squads[which], **new)
        return Army(name, army.squads[:which] + (s,) + army.squads[which + 1:])
    out = [with_("hold, then attack the closest", order="hold and attack", target="closest", x=5, y=0, formation="line"),
           with_("attack the closest", order="attack", target="closest", x=14, y=0, formation="line"),
           with_("attack the rearmost", order="attack", target="rearmost", x=5, y=9, formation="box"),
           with_("hold, then attack the rearmost", order="hold and attack", target="rearmost", x=5, y=9, formation="box"),
           with_("attack the commanders", order="attack", target="commanders", x=5, y=9, formation="box"),
           with_("attack the archers", order="attack", target="archers", x=5, y=9, formation="box")]
    if game_tables.kind(army.squads[which].kind).flies:
        out += [with_("fly at the rearmost", order="fly and attack", target="rearmost", x=5, y=9, formation="box"),
                with_("fly at the commanders", order="fly and attack", target="commanders", x=5, y=9, formation="box")]
    return out


__all__ = ["Army", "Bout", "Budget", "DrillError", "Garrison", "Range", "Score", "StageError", "Versus", "afford", "budget", "collect", "drawn_up", "garrisons", "keep",
           "paired", "purchases", "race", "score", "squads", "tactics", "versus"]
