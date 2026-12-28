"""Armies and gods at their real homes, sent through a row of garrisons, one land a month: who gets how far, and at what cost?

`battles/staged_battles.py` stages single fights of one nation with the usual god. Here up to `SEATS` nations share a game, each with a god of your own
design, and each with neighbours that only it can reach. So a blessing counts as it does in a game, and so does what the last fight cost.

    party = Party((606, Build(6, 1, 1, wakes=2, paths={"earth": 4, "nature": 4}, blessing=("Unbreakable",))), foes=(33, 135),
                  squads=(Squad(65, 12, "box", 5, 0, "hold and attack"),), captain=54, priest=60)
    for land in march(Path("out/bench/bench_a"), {57: party})[57].lands:
        print(land.won, land.dead, land.blessed)

A party without squads and captain is a god who walks alone; he has to be awake. With both, the god stays at home.
"""
from __future__ import annotations

import random
import re
import shutil
import tempfile
from collections import Counter
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path

from ..battles.staged_battles import Squad, Stage, bare
from ..dominions import game_tables, order_codes, pretender
from ..dominions.hosted_game import Ground, Match, MatchError
from .army_drills import Garrison, garrisons

BLESSING, DIVINE_BLESSING = 200, 220    # the spell of any priest, for a few squares, and that of priests of level 3, for everybody
SEATS = 16                              # nations in a game
WAIT = 4                                # months until our dominion has reached the neighbours and everybody has some experience, as in `Stage`
AT_ONCE = 3                             # games side by side
TRIES, PATIENCE = 8, 20                 # now and then the game hangs while it makes a map: after so many seconds another seed is tried
WET, NO_WAY = 4, 512 | 4096             # bits of the terrain: sea; caves and the like
SHAKEN = "the army was not whole when it set out"
LEADERLESS = "nobody is left to lead them"
REACHED = re.compile(r"eff_ben .* on (.+) \(unr (\d+), hp (-?\d+)")
CAST = re.compile(r"castspell: cnr\d+ spl(?:200|220) .* x(\d+) y")       # a blessing, and how far across the field its caster stands
MIDDLE = 50                             # of the field; whoever attacks stands before it
HEALTH = re.compile(r"\s*leftplayer teamhp (-?\d+)(?:-\d+)? max (\d+)")


class MarchError(Exception):
    """A march that makes no sense, or that the game would not start."""


@dataclass(frozen=True)
class Party:
    god: tuple[int, pretender.Build]    # the number of his form, and what he gives
    foes: tuple[int, ...]               # the places of the garrisons in `army_drills.garrisons()`, nearest first
    squads: tuple[Squad, ...] = ()
    captain: int = 0                    # the type of who leads them all
    priest: int = 0                     # the type of who blesses them, from right behind them
    holy: int = 0                       # raises the priest to this level, as a prophet has 3
    script: tuple = ()                  # his first five rounds; without one he casts the best blessing he can
    place: tuple[int, int] = (0, 0)     # where he stands

    def __post_init__(self) -> None:
        if bool(self.squads) != bool(self.captain):
            raise MarchError("Squads need a captain, and a captain needs squads.")
        if self.priest and not self.captain or self.priest and self.priest == self.captain:
            raise MarchError("A priest walks with a captain of another type.")
        if len(self.squads) > 4:
            raise MarchError("One captain leads at most 4 squads here.")

    @property
    def steps(self) -> tuple:
        level = max(self.holy, game_tables.kind(self.priest).priest) if self.priest else 0
        return self.script or (DIVINE_BLESSING if level >= 3 else BLESSING,) * 5

    @property
    def gold(self) -> int:
        return (sum(s.count * game_tables.gold(s.kind) for s in self.squads)
                + sum(game_tables.gold(k, True) for k in (self.captain, self.priest) if k))


@dataclass
class Land:
    """One month of a march."""
    foe: int
    won: bool
    dead: int                           # gold of ours that died, leaders too
    fallen: dict[int, int]              # type -> how many of ours
    left: dict[int, int]                # type -> how many of ours stand there afterwards
    rounds: int
    ours: bool                          # whether the land had our dominion
    blessed: int = 0                    # how many different soldiers the priest reached
    first: int = 0                      # and how many of them with his first spell
    health: list[int] = field(default_factory=list)       # of all who still fight for us, round by round
    lines: list[str] = field(default_factory=list, repr=False)       # the game's log, if asked for


@dataclass
class March:
    nation: int
    party: Party
    lands: list[Land] = field(default_factory=list)
    stopped: str = ""                   # why it ended before its last land. Lost fights are no reason to give

    @property
    def fair(self) -> bool:
        """Whether nothing but the fights decided it. An army whose captain fell stays where it is, and that is the fight's doing."""
        return self.stopped in ("", LEADERLESS)

    @property
    def won(self) -> int:
        return sum(x.won for x in self.lands)

    @property
    def dead(self) -> int:
        return sum(x.dead for x in self.lands)


def rows(ground: Ground, count: int, length: int) -> list[list[int]]:
    """So many paths of neighbouring lands that share none, the home first, each with *length* lands after it."""
    free = {p for p, bits in ground.terrain.items() if not bits & (WET | NO_WAY)}
    out = []

    def ways(p: int) -> list[int]:
        return [q for q in ground.links.get(p, []) if q in free]

    while len(out) < count:
        for start in sorted(free, key=lambda p: (len(ways(p)), p)):         # corners first, or they are left over
            path = [start]
            while len(path) <= length and (on := [q for q in ways(path[-1]) if q not in path]):
                path.append(min(on, key=lambda q: (len(ways(q)), q)))
            if len(path) > length:
                break
        else:
            raise MarchError(f"The map has room for {len(out)} rows of {length} lands, not for {count}.")
        free -= set(path)
        out.append(path)
    return out


def _lines(nation: int, party: Party, row: Sequence[int], foes: Sequence[Garrison]) -> list[str]:
    out = [f"#specstart {nation} {row[0]}"]
    if party.captain:
        out += [f"#land {row[0]}", f"#commander {party.captain}"]
        count: Counter = Counter()
        for s in party.squads:
            count[s.kind] += s.count
        out += [f"#units {n} {kind}" for kind, n in count.items()]
        if party.priest:
            out += [f"#commander {party.priest}"] + [f"#mag_priest {party.holy}"] * bool(party.holy)
    for land, number in zip(row[1:], party.foes):
        foe = foes[number]
        out += Stage._army(land, None, [Squad(k, n) for k, n in foe.troops], None, chiefs=foe.chiefs)
    return out


def begin(world: Path, parties: Mapping[int, Party], folder: Path, seed: int = 0) -> tuple[Match, dict[int, list[int]]]:
    """A new game with these parties at their homes, and the lands of each, its home first."""
    if not 1 < len(parties) <= SEATS:
        raise MarchError(f"A game takes 2 to {SEATS} nations.")
    foes, dice, last = garrisons(), random.Random(seed), None
    ways = dict(zip(parties, rows(Ground.read(world), len(parties), max(len(p.foes) for p in parties.values()))))
    for attempt in range(TRIES):
        root = Path(tempfile.mkdtemp(prefix="march_", dir=folder))
        new = bare(world, root / "Marches", [(a, b) for n, r in ways.items() for a, b in zip(r, r[1:len(parties[n].foes) + 1])])
        file = new / "Marches.map"
        text = re.sub(r"^#start .*\n", "", file.read_text("utf-8"), flags=re.M)
        text = "\n".join([text, *(f"#start {r[0]}" for r in ways.values()), *(x for n, r in ways.items() for x in _lines(n, parties[n], r, foes)), ""])
        file.write_text(text, "utf-8")
        try:
            return Match.create(root / "game", new, seats=list(parties), seed=dice.randrange(1, 9999), god="imprisoned",
                                gods={n: p.god for n, p in parties.items()}, diplomacy=False, timeout=PATIENCE), ways
        except MatchError as exc:
            shutil.rmtree(root, ignore_errors=True)
            if "refused these gods" in str(exc) or "No player could" in str(exc):
                raise                                                       # another seed does not help him
            last = exc
    raise MarchError(f"The game did not start in {TRIES} tries: {last}")


def march(world: Path, parties: Mapping[int, Party], seed: int = 0, wait: int = WAIT, lines: bool = False, folder: Path | None = None,
          ready: Callable[[Match, dict[int, list[int]]], None] | None = None) -> dict[int, March]:
    """Send all of them through their rows, each until it has lost, or is through. *ready* gets the game and the rows once the waiting is over, to set up
    what a map file cannot say, as where the garrisons stand."""
    match, ways = begin(world, parties, folder, seed)
    try:
        for _ in range(wait):
            match.host(replays=False)
        if ready:
            ready(match, ways)
        out = {n: March(n, p) for n, p in parties.items()}
        for step in range(max(len(p.foes) for p in parties.values())):
            on, ours = [], {}
            for n, m in out.items():
                if step >= len(m.party.foes) or m.stopped or len(m.lands) < step or m.lands and not m.lands[-1].won:
                    continue
                view = match.view(n)
                if why := _set_out(view, m.party, ways[n][step], ways[n][step + 1], whole=not step):
                    m.stopped = why
                    continue
                seen = view.reports[ways[n][step + 1]]
                ours[n] = seen.faith == n and bool(seen.strength)
                match.save(view)
                on.append(n)
            if not on:
                break
            hosted = match.host(replays=False)
            for n in on:
                land = ways[n][step + 1]
                battle = next((b for b in hosted.battles if b.province == land and b.attacker == n), None)
                if battle is None:
                    out[n].stopped = f"nobody fought: {hosted.refused.get(n)}"
                    continue
                went = out[n].lands[-1].left if out[n].lands else None
                out[n].lands.append(_land(battle, match.view(n), n, out[n].party, step, land, ours[n], went, lines))
        return out
    finally:
        shutil.rmtree(match.folder.parent, ignore_errors=True)


def marches(world: Path, jobs: Sequence[tuple[Mapping[int, Party], int]], wait: int = WAIT, at_once: int = AT_ONCE,
            **how) -> Iterator[tuple[int, dict[int, March] | str]]:
    """Many games, each (parties, seed): (its place in the list, what came of it), as they finish. A game that fails gives the reason instead.
    *how* goes on to `march`."""
    with ThreadPoolExecutor(at_once) as pool:
        going = {pool.submit(march, world, dict(parties), seed, wait, **how): i for i, (parties, seed) in enumerate(jobs)}
        for done in as_completed(going):
            try:
                yield going[done], done.result()
            except Exception as exc:                                        # noqa: BLE001: the others go on
                yield going[done], f"{type(exc).__name__}: {exc}"


def _men(view, here: int) -> tuple[list, list]:
    """Our leaders and our soldiers in a land. Mounts come with their riders."""
    orders = view.orders
    leaders = [c for c in orders.commanders if c.unit.province == here]
    heads = {c.unit.number for c in orders.commanders}
    return leaders, sorted((u for u in orders.units.values() if u.province == here and u.owner == orders.nation and u.number not in heads), key=lambda u: u.number)


def _set_out(view, party: Party, here: int, there: int, whole: bool) -> str:
    """Give everybody orders and send them off. Says why, if that cannot be."""
    orders, (leaders, men) = view.orders, _men(view, here)
    head = next((c for c in leaders if c.unit.kind == (party.captain or party.god[0])), None)
    if head is None:
        return SHAKEN if whole else LEADERLESS
    priest = next((c for c in leaders if party.priest and c.unit.kind == party.priest), None)
    if party.captain:
        want = Counter(kind for s in party.squads for kind in [s.kind] * s.count)
        have = Counter(u.kind for u in men)
        if whole and (any(have[k] < n for k, n in want.items()) or bool(party.priest) != (priest is not None)):
            return SHAKEN
        for i, s in enumerate(party.squads):
            lot = [u for u in men if u.kind == s.kind][:s.count]
            men = [u for u in men if u not in lot]
            if not lot:
                continue
            numbers = {u.number for u in lot}
            orders.join(head, [u for u in orders.units.values() if u.number in numbers or u.rider in numbers], i)
            orders.deploy(head, i, s.order, s.target, s.formation, s.x, s.y)
        orders.stand(head, "stay behind troops", "none", -order_codes.SQUAD_X, 0)
        if priest:
            orders.stand(priest, "stay behind troops", "none", *party.place)
            orders.script(priest, list(party.steps))
            orders.order(priest, order_codes.MOVE, there)
    else:
        orders.stand(head, "attack", "closest", order_codes.SQUAD_X, 0)
    orders.order(head, order_codes.MOVE, there)
    return ""


def _land(battle, view, nation: int, party: Party, step: int, land: int, ours: bool, went: Mapping[int, int] | None, lines: bool) -> Land:
    names = {game_tables.kind(k).name: k for k in [s.kind for s in party.squads]}
    for kind in [k for k in (party.captain, party.priest, party.god[0]) if k]:
        names.setdefault(game_tables.kind(kind).name, kind)
    leaders, men = _men(view, land)
    left = Counter(u.kind for u in men) + Counter(c.unit.kind for c in leaders)
    # the log calls leaders by their own names, so they fell if they set out and are not there. In a lost fight they may have fled, but are of no more use
    fell = Counter({names[name]: n for (name, side), n in battle.fallen().items() if side == "attacker" and name in names})
    for kind in (party.captain, party.priest):
        if kind and not left[kind] and (went is None or went.get(kind)):       # who fell in an earlier land does not fall again
            fell[kind] = 1
    dead = sum(n * game_tables.gold(k, k in (party.captain, party.priest)) for k, n in fell.items() if k != party.god[0])
    reached, first = _reached(battle.lines, names)
    return Land(party.foes[step], battle.winner == nation, dead, dict(fell), dict(left), len(battle.rounds), ours, reached, first,
                [int(h[1]) for line in battle.lines if (h := HEALTH.match(line))], list(battle.lines) if lines else [])


def _reached(lines: Sequence[str], names: Collection[str]) -> tuple[int, int]:
    """How many different soldiers of these types our priest blessed, and how many of them with his first spell. Garrisons can have a priest too."""
    reached: set[str] = set()
    spells = first = 0
    for line in lines:
        if cast := CAST.search(line):
            spells += int(cast[1]) < MIDDLE
        elif spells and (hit := REACHED.search(line)) and hit[1] in names:
            reached.add(hit[2])
            if spells == 1:
                first = len(reached)
    return len(reached), first


__all__ = ["AT_ONCE", "Land", "March", "MarchError", "Party", "begin", "march", "marches", "rows"]
