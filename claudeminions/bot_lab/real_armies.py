"""Does the bot's stated chance hold for its own armies, on the attacks it made and on those it passed over?

    lot = pool([Path("out/expansion/nuke_27dec.json")], Path("out/mapnuke"))        # every such attack that the records tell enough about
    some = draw(random.Random(1), lot, 1000)                                        # half of them passed over, as evenly over stated chance as they allow
    for line in table(fought, "bot"): print(line)

`forecast_check.py` stages armies of one or two types and asks `KNOWN` about a garrison known to a man. In a game the bot has mixed armies and asks
`TAUGHT` about what its scouts reported. So there are two chances here, and they are never mixed: *bot* is what our bot said that month from
its reports, and *true* is what `KNOWN` says of the garrison that really stood there.

An army is known to a man only from an attack. So these are armies that attacked that month, against their own land and against every other land next
to them, and armies that did something else and attacked later with as many men. A garrison is known from the first attack on its land, which leaves
out lands that nobody ever attacked. Independents hardly ever change before that.

The rule, set before the first fight, for made and refused apart and for each of the two chances: a tenth of stated chance with 40 fights or more, and
a main type of ours, a main type of the garrison or a nation with 20 or more, is OFF if won minus said is more than 10 points beyond its margin of two
standard errors. Fights of one recorded game are drawn together for that margin.

The attacks made were won 8 points less often on the stage than in the records. What the stage did otherwise is changed in two rounds, in this order,
and the same attacks are fought again each time. Round 1 is `by_the_bot`: squads, places and orders as the bot gives them. Round 2 has two parts. First
each leader of a garrison gets a squad of his own, as in games. Up to round 1 the first of them led up to four, which cost them a point of morale: a
fault of the stage that made it easier. Then the stage also waits until our dominion has come, 4 months, after which garrisons are about as
experienced as those met in games. The rule, set before these fights, for won staged minus won in the record, attack by attack, margin two standard errors:
FOUND if what is left is less than 4 points and less than its margin, and the changes together made up more than their margin. STILL THERE if
what is left is more than its margin. Otherwise it CANNOT BE TOLD. The change of a round counts as a cause of its own only beyond its own margin.
These attacks look for a cause. They no longer judge a forecast. (FOUND, +0.6 ± 2.8 points left, but with
dominion in every land, which is too much: see below.)

**Third look, with the dominion that lands really have.** Records do not say which lands had ours. 24 saved turns do, for 882 attacks made or passed
over: 82% of the lands attacked and 59% of those refused. So every attack, made and refused, is fought twice as the bot draws it up, with our dominion
and without, both after 4 months. `weighed` then counts each of the two as often as lands of that side, that far from home and in such months had
it. The rule, set before these fights:

- The weighing is right if the attacks made come out within their margin of the record (82% won).
- Won minus said on the bot's chance, by tenth, made and refused apart, and months 1 to 4 apart, is OFF as above: more than 10 points beyond the margin.
- `BAR`: in months 1 to 3 the bot refuses what it calls less than 80% likely. All 136 such attacks in the records are fought 3 times each way. The bar
  COSTS LAND if they are won 80% of the time or more, with the margin below them still above 70%. It COSTS NONE if the margin above them stays under
  80%. Otherwise it CANNOT BE TOLD.
- Dominion alone is worth what the same attacks win more with it than without it.
- The margin is from drawing recorded games, and the nations of the saved turns, again and again.

What came of it is in docs/bot/findings.md. **The weighing was not right: the attacks made came
out 4.1 ± 2.8 points under the record.** So whatever it says of the bot's chance is what the stage says, not what games would.
"""
from __future__ import annotations

import json
import random
import re
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path

import numpy as np

from ..battles import quick_battle, unit_roles
from ..battles.battle_forecast import KNOWN, TAUGHT
from ..battles.staged_battles import CAPTAIN, HEAD, Squad, _riders, same_stage
from ..bot.bot_settings import Dials
from ..bot.questions import garrisons, scouting, unit_strength
from ..bot.questions.fight_outcome import THRONE_GUARD, UNSEEN
from ..dominions import game_tables
from ..dominions.hosted_game import Ground
from .army_drills import Army, Garrison
from .forecast_check import DRILLED, TENTHS, Line, casters, main_soldier, soldier
from .part_scores import fights
from .part_scores.stats import Cases, average

NEXT_DOOR = 50                  # how far off a report from next door may be, in percent
LATER = 3                       # months in which an army that did not attack may do so and show who it is
HELPERS = 2                     # plain captains that an army of many types may get beside its own
TENTH, GROUP = 40, 20           # fights without which nothing is said about a tenth, and about any other group
MADE, REFUSED = "made", "refused"
BAR = "not likely enough for the first months"          # why something was refused, see `_why`
FAR = 3                         # lands from home, and more
SEASONS = 3, 5                  # months after which another one begins
DRAWS = 2000


@dataclass(frozen=True)
class Attack:
    """One that our bot made or could have made."""
    army: str                   # as in `Army.key`
    foe: str                    # as in `Garrison.key`
    bot: float                  # the chance that the bot saw, from its scout report
    true: float                 # the chance that `KNOWN` gives against who really stood there
    side: str                   # `MADE` or `REFUSED`
    why: str                    # why it was refused
    noted: bool                 # whether the record says the bot's chance and why, or both are worked out again from what it says
    helpers: int                # plain captains whom only the stage needed: neither chance knows of them
    game: str
    nation: int
    month: int
    land: int
    won_then: bool | None       # how it ended in the game, if it was made
    told: Sequence = field(default=(), compare=False)       # whom the bot reckoned with, as (type, number, whether a leader)


def laid_out(men: dict[int, int], leaders: Sequence[int], types: int = HEAD) -> Army | None:
    """The orders of our bot, with each squad under somebody who can lead it: squad *i* goes to leader *i* modulo their number, as the stage
    shares them out. None if they cannot lead so many, or so many *types* each."""
    places = {k: unit_roles.ORDERS[part] for part, kinds in unit_roles.parts(men).items() for k in kinds}
    room = [game_tables.kind(k).leads for k in leaders]
    under: list[list[list[int]]] = [[] for _ in leaders]                            # for each leader [type, men]
    for kind, n in sorted(men.items(), key=lambda x: -x[1]):
        while n:
            free = [i for i in range(len(leaders)) if room[i] > 0 and len(under[i]) < types]
            if not free:
                return None
            i = max(free, key=lambda i: (room[i] >= n, -len(under[i]), room[i]))
            some = min(n, room[i])
            under[i].append([kind, some])
            room[i], n = room[i] - some, n - some
    most = max(map(len, under))
    for lot in under:                                                               # nobody may have two squads fewer than another
        while len(lot) < most - 1:
            big = max(lot, key=lambda s: s[1], default=None)
            if big is None or big[1] < 2:
                return None
            lot.append([big[0], big[1] // 2])
            big[1] -= big[1] // 2
    order = sorted(range(len(leaders)), key=lambda i: -len(under[i]))
    squads = []
    for row in range(most):
        for i in order:
            if row < len(under[i]):
                (kind, n), o = under[i][row], places[under[i][row][0]]
                line = game_tables.kind(leaders[i]).leads >= DRILLED[0] and n >= DRILLED[1]
                squads.append(Squad(kind, n, o.formation if line else "box", o.x, o.y, o.order, o.target))
    return Army("", tuple(squads), tuple(leaders[i] for i in order))


def _staged(ours: list[quick_battle.Group]) -> tuple[Army | None, int]:
    """The army for the stage, and how many plain captains it got because the stage gives nobody a fifth type."""
    men = {g.kind: max(1, round(g.count / _riders(g.kind))) for g in _summed(ours, False)}
    heads = [g.kind for g in _summed(ours, True) for _ in range(round(g.count))]
    for more in range(HELPERS + 1 if men else 0):
        if army := laid_out(men, heads + [CAPTAIN] * more):
            return army, more
    return None, 0


def by_the_bot(a: Attack, scouted: Iterable[int]) -> Attack:
    """The same attack, but drawn up by the bot's own code, and without the captains whom only the stage needed."""
    army, men = Army.read("", a.army), Counter()
    for s in army.squads:
        men[s.kind] += s.count
    heads = sorted(army.leaders, key=lambda k: k != CAPTAIN)[a.helpers:]
    for more in range(HELPERS + 1):
        if again := laid_out(men, heads + [CAPTAIN] * more, types=len(men)):
            return replace(a, army=replace(again, scouted=tuple(scouted)).key, helpers=more)
    raise ValueError(f"Nobody can lead {a.army}.")


def scouted(files: Iterable[Path], lot: Iterable[Attack]) -> list[tuple[int, ...]]:
    """The types that a scout had named to the bot before each of these attacks."""
    said = {(f"{Path(file).stem} {g['map']} {g['seed']}", t["nation"], t["month"], int(land)): s["kinds"]
            for file in files for g in json.loads(Path(file).read_text("utf-8"))["games"] for t in g["trace"] for land, s in t["sight"]["near"].items()}
    return [tuple(k for name in said[a.game, a.nation, a.month, a.land] if (k := fights._by_name().get(name))) for a in lot]


def _summed(side: list[quick_battle.Group], chiefs: bool) -> list[quick_battle.Group]:
    out: Counter = Counter()
    for g in side:
        if g.chief == chiefs:
            out[g.kind] += g.count
    return [quick_battle.Group(k, n) for k, n in out.items() if n]


def _garrison(truth: list[quick_battle.Group]) -> Garrison:
    return Garrison(tuple(sorted(g.kind for g in _summed(truth, True) for _ in range(round(g.count)))),
                    tuple(sorted((g.kind, max(1, round(g.count / _riders(g.kind)))) for g in _summed(truth, False))))


def _reported(sight: dict, men: float, unsure: float) -> list[quick_battle.Group]:
    """Whom the bot reckoned with, as questions/fight_outcome.py does. Empty if the names tell nothing."""
    kinds = [fights._by_name().get(name) for name in sight["kinds"]]
    plain, dials = [k for k in kinds if k and not game_tables.kind(k).mage], Dials()
    if None in kinds or not plain:
        return []
    crowd = men * UNSEEN * (1 + dials.glance * unsure) * (THRONE_GUARD if sight["throne"] else 1) * (dials.mage_fear if len(plain) < len(kinds) else 1)
    return [quick_battle.wild(k, round(crowd * part, 1)) for k, part in scouting.shares(tuple(kinds)).items()] + [quick_battle.chief(unit_strength.LEADER, 2)]


def roads(world: Path) -> dict[int, set[int]]:
    """Which lands lie side by side, without those that a river or a mountain pass parts."""
    text, out = world.read_text("latin-1"), defaultdict(set)
    barred = {frozenset(x) for x in re.findall(r"^#neighbourspec (\d+) (\d+)", text, re.M)}
    for a, b in re.findall(r"^#neighbour (\d+) (\d+)", text, re.M):
        if frozenset((a, b)) not in barred:
            out[int(a)].add(int(b))
            out[int(b)].add(int(a))
    return out


@dataclass(frozen=True)
class _Force:
    place: int
    ours: dict
    aim: int                    # the land it attacks, or 0
    parties: list


def _forces(game: dict) -> dict[tuple[int, int], list[_Force]]:
    """By nation and month, the armies whose soldiers we know."""
    fought = {(f["nation"], f["month"], f["land"]): f for f in game["fights"]}
    out, alone = defaultdict(list), {}
    for t in game["trace"]:
        goals = defaultdict(list)
        for p in t["parties"]:
            if p["why"] == "attack":
                goals[p["goal"]].append(p)
        for land, parties in goals.items():
            f = fought.get((t["nation"], t["month"], land))
            if f and f["foe"] == 0:
                out[t["nation"], t["month"]].append(_Force(parties[0]["at"], f["ours"], land, parties))
                if len(parties) == 1:
                    alone[t["nation"], t["month"], parties[0]["who"]] = f["ours"], parties[0]["men"]
    for t in game["trace"]:
        for p in t["parties"]:
            later = next((alone[k] for i in range(1, LATER + 1) if (k := (t["nation"], t["month"] + i, p["who"])) in alone), None)
            if p["why"] != "attack" and later and later[1] == p["men"]:
                out[t["nation"], t["month"]].append(_Force(p["at"], later[0], 0, [p]))
    return out


def _why(force: _Force, land: int, chance: float, month: int, taken: bool) -> str:
    """What the bot had against it, by the order in which it decides."""
    if chance < 0.5:
        return "too weak"
    if month <= Dials().early and chance < Dials().sure:
        return BAR
    if taken:
        return "others take it"
    return "something else was worth more" if force.aim else "it went to do something else"


def _of(game: dict, name: str, roads: dict[int, set[int]], left_out: Counter) -> Iterator[Attack]:
    first, forces, reports = {}, _forces(game), defaultdict(dict)
    for f in sorted(game["fights"], key=lambda f: f["month"]):
        first.setdefault(f["land"], f)
    fought = {(f["nation"], f["month"], f["land"]): f for f in game["fights"]}
    for t in sorted(game["trace"], key=lambda t: t["month"]):
        nation, month, known = t["nation"], t["month"], {}
        for n, s in t["sight"]["near"].items():
            if s["seen"]:
                row = reports[nation][n] = garrisons.report(reports[nation].get(n), s["holder"], s["seen"], NEXT_DOOR, month)
                men, unsure = garrisons.estimate(row)
                if s["holder"] == 0 and abs(round(men) - s["guess"]) <= 1:          # else the bot knew something that the record does not tell
                    known[int(n)] = _reported(s, men, unsure)
        aims = {x.aim for x in forces[nation, month]}
        for force in forces[nation, month]:
            ours, party = fights.met({"ours": force.ours, "theirs": {}, "seen": 0}).ours, force.parties
            (army, helpers), men = _staged(ours), quick_battle.men(ours)
            for land in sorted(n for n in known if n in roads[force.place] or n == force.aim):
                made, f = land == force.aim, first.get(land)
                if not known[land] or not army:
                    left_out["report names nobody" if army else "army cannot be staged"] += 1
                    continue
                if not f or f["month"] < month or f["foe"] or not f["chiefs"] or made and f is not fought[nation, month, land]:
                    left_out["garrison not known"] += 1
                    continue
                truth = fights.met({"ours": {}, "theirs": f["theirs"], "chiefs": f["chiefs"], "seen": 0}).truth
                foe = _garrison(truth)
                if not foe.troops:
                    left_out["garrison not known"] += 1
                    continue
                told = next((p for p in party[0]["passed"] if p[0] == land and p[2] == 0 and p[3] == len(party)), None)
                if made:
                    noted, bot, why = bool(f["odds"]), TAUGHT.curve.chance(f["odds"], False, men) if f["odds"] else TAUGHT(ours, known[land]).win, ""
                elif told:
                    noted, bot, why = True, told[5], told[7]
                else:
                    noted, bot = False, TAUGHT(ours, known[land]).win
                    why = _why(force, land, bot, month, land in aims)
                yield Attack(army.key, foe.key, round(bot, 3), round(KNOWN(ours, truth).win, 3), MADE if made else REFUSED, why, noted, helpers,
                             name, nation, month, land, bool(f["won"]) if made else None, [(g.kind, g.count, g.chief) for g in known[land]])


def pool(files: Iterable[Path], maps: Path) -> tuple[list[Attack], Counter]:
    """Every attack that recorded games (scripts/measure_expansion.py) tell enough about, and why others are left out."""
    out, left_out = {}, Counter()
    for file in files:
        for g in json.loads(Path(file).read_text("utf-8"))["games"]:
            ways = roads(maps / g["map"] / f"{g['map']}.map")
            for a in _of(g, f"{Path(file).stem} {g['map']} {g['seed']}", ways, left_out):
                out.setdefault((a.army, a.foe), a)                                  # an army that waits a month could be there twice
    return list(out.values()), left_out


def tenth(chance: float) -> int:
    return min(TENTHS - 1, int(chance * TENTHS))


def draw(dice: random.Random, lot: Iterable[Attack], many: int) -> list[Attack]:
    """Half made and half refused, each spread over tenths of what the bot said: what a tenth lacks, the others give."""
    out = []
    for side in (MADE, REFUSED):
        cells = defaultdict(list)
        for a in lot:
            if a.side == side:
                cells[tenth(a.bot)].append(a)
        left, some = many // 2, sorted(cells.values(), key=len)
        for i, cell in enumerate(some):
            part = min(len(cell), round(left / (len(some) - i)))
            out += dice.sample(cell, part)
            left -= part
    dice.shuffle(out)
    return out


def repeated(dice: random.Random, lot: Iterable[Attack], many: int = 40) -> list[Attack]:
    """Some of them to be fought over and over: as many of each side from each tenth of what the bot said."""
    return draw(dice, lot, many)


def save(lot: Iterable[Attack], file: Path) -> None:
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text("".join(json.dumps(asdict(a)) + "\n" for a in lot), "utf-8")


def read(file: Path) -> list[Attack]:
    return [Attack(**json.loads(line)) for line in file.read_text("utf-8").splitlines()]


# what came of it

@dataclass(frozen=True)
class Fought:
    attack: Attack
    won: bool


def results(lot: Iterable[Attack], book: Path, dominion: bool = True) -> list[Fought]:
    """Those that the game has fought. *book* is that of an `army_drills.Range`. A StageError if it was fought on another stage."""
    rows = [json.loads(line) for line in book.read_text("utf-8").splitlines()]
    same_stage(rows, dominion)
    won = {(d["army"], d["foe"]): d["won"] for d in rows}
    return [Fought(a, won[a.army, a.foe]) for a in lot if (a.army, a.foe) in won]


GROUPS = {
    "Tenths of the stated chance": None,
    "Our main type": lambda a: soldier(_Judged(Army.read("", a.army))),
    "Main type of the garrison": lambda a: f"{main_soldier(Garrison.read(a.foe))} {game_tables.kind(main_soldier(Garrison.read(a.foe))).name}",
    "Garrison with a mage or priest": lambda a: "with" if casters(Garrison.read(a.foe)) else "without",
    "Nation": lambda a: game_tables.nation(a.nation).name,
    "Leaders": lambda a: "with captains of the stage" if a.helpers else "its own",
    "Why refused": lambda a: a.why or MADE,
}


@dataclass(frozen=True)
class _Judged:
    army: Army


def gap(lot: Sequence[Fought], before: Sequence[Fought] | None = None) -> tuple[int, float, float]:
    """How many attacks, how much more often they were won than in the record, and the margin. With *before*, than in those fights of the same."""
    of = lambda a: (a.game, a.nation, a.month, a.land)                                                  # noqa: E731
    then = {of(x.attack): x.won if before else x.attack.won_then for x in before or lot}
    some = [x for x in lot if of(x.attack) in then and x.attack.won_then is not None]
    apart = np.array([float(x.won) - float(then[of(x.attack)]) for x in some])
    return len(some), float(apart.mean()), Cases(x.attack.game for x in some).row("", "", average(apart)).unsure


@dataclass(frozen=True)
class Weighed:
    """Attacks fought with our dominion and without, counted by how often such lands had it."""
    attacks: int
    share: float                # of the lands had it
    said: float
    won: float
    margin: float               # two standard errors of won minus said
    with_: float                # won if all lands had it, and if none had
    without: float
    worth: float                # two standard errors of the difference between those two

    def __str__(self) -> str:
        return (f"{self.attacks:5}   said {self.said:4.0%}   won {self.won:4.0%}   {100 * (self.won - self.said):+4.0f} ± {100 * self.margin:.0f}   lands with it "
                f"{self.share:4.0%}   with it {self.with_:4.0%}, without {self.without:4.0%}: {100 * (self.with_ - self.without):+.0f} ± {100 * self.worth:.0f}")


def cell(side: str, hops: int, month: int) -> tuple:
    return side, min(hops, FAR), sum(month > m for m in SEASONS)


def steps(links: dict[int, Iterable[int]], start: int) -> dict[int, int]:
    """How many lands away each land is."""
    far, queue = {start: 0}, [start]
    for at in queue:
        for n in set(links.get(at, ())) - far.keys():
            far[n] = far[at] + 1
            queue.append(n)
    return far


def distances(files: Iterable[Path], maps: Path, lot: Iterable[Attack]) -> list[int]:
    """How many lands from home each of these attacks went."""
    home = {(f"{Path(file).stem} {g['map']} {g['seed']}", t["nation"]): (g["map"], t["home"])
            for file in files for g in json.loads(Path(file).read_text("utf-8"))["games"] for t in reversed(g["trace"])}        # the first month counts
    links, out, known = {}, [], {}
    for a in lot:
        name, start = home[a.game, a.nation]
        if name not in links:
            links[name] = Ground.read(maps / name).links
        if (name, start) not in known:
            known[name, start] = steps(links[name], start)
        out.append(known[name, start][a.land])
    return out


def weighed(lot: Sequence[tuple[Attack, int, float, float]], lands: Sequence[dict], some=lambda a: True, seed: int = 1) -> Weighed:
    """*lot* has each attack, its distance from home, and how often it was won with our dominion and without. *lands* are those of saved turns, each
    with *turn*, *nation*, *side*, *hops*, *month* and whether it was our *own* dominion."""
    lot = [x for x in lot if some(x[0])]
    names = sorted({cell(a.side, hops, a.month) for a, hops, *_ in lot})
    at = np.array([names.index(cell(a.side, hops, a.month)) for a, hops, *_ in lot])
    said, yes, no = (np.array([float(f(x)) for x in lot]) for f in (lambda x: x[0].bot, lambda x: x[2], lambda x: x[3]))
    starts = sorted({(r["turn"].rsplit("_", 1)[0], r["nation"]) for r in lands})
    had, of = np.zeros((len(starts), len(names))), np.zeros((len(starts), len(names)))
    for r in lands:
        if (c := cell(r["side"], r["hops"], r["month"])) in names:
            i, j = starts.index((r["turn"].rsplit("_", 1)[0], r["nation"])), names.index(c)
            had[i, j] += r["own"]
            of[i, j] += 1
    if not of.sum(0).all():
        raise ValueError(f"No saved turn has lands like {[n for n, k in zip(names, of.sum(0)) if not k]}.")
    share = had.sum(0) / of.sum(0)
    games, dice = sorted({a.game for a, *_ in lot}), np.random.default_rng(seed)
    of_game = [np.flatnonzero([a.game == g for a, *_ in lot]) for g in games]
    gaps, worths = [], []
    for _ in range(DRAWS):
        turns = dice.integers(len(starts), size=len(starts))
        count = of[turns].sum(0)
        p = np.where(count, had[turns].sum(0) / np.maximum(1, count), share)[at]
        i = np.concatenate([of_game[g] for g in dice.integers(len(games), size=len(games))])
        gaps.append((p * yes + (1 - p) * no - said)[i].mean())
        worths.append((yes - no)[i].mean())
    p = share[at]
    luck = 2 * float(np.sqrt((said * (1 - said)).sum())) / len(lot) if len(lot) < GROUP else 0.0         # a handful can agree by luck
    return Weighed(len(lot), float(p.mean()), float(said.mean()), float((p * yes + (1 - p) * no).mean()), max(luck, 2 * float(np.std(gaps))),
                   float(yes.mean()), float(no.mean()), 2 * float(np.std(worths)))


def table(lot: Sequence[Fought], chance: str, group: str) -> list[Line]:
    """Won against said for one side. *chance* is "bot" or "true", and *group* one of `GROUPS`."""
    if not lot:
        return []
    said, won = np.array([getattr(x.attack, chance) for x in lot]), np.array([float(x.won) for x in lot])
    of = GROUPS[group] or (lambda a: f"{10 * tenth(getattr(a, chance)):2} to {10 * tenth(getattr(a, chance)) + 10}%")
    names, cases, out = np.array([of(x.attack) for x in lot]), Cases(x.attack.game for x in lot), []
    for name in sorted(set(names)):
        some = names == name
        dice = 2 * float(np.sqrt((said[some] * (1 - said[some])).sum())) / int(some.sum())       # a handful of games can agree by luck
        margin = max(dice, cases.row("", "", average(won - said), among=some).unsure)
        out.append(Line(str(name), int(some.sum()), float(said[some].mean()), float(won[some].mean()), margin, GROUP if GROUPS[group] else TENTH))
    return out
