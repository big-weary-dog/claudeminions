"""Fights that nobody picked: random armies, drawn up at random, against garrisons and against each other. The game fights every one.

    lot = draw(random.Random(1), 400)               # Bouts
    spar(Path("out/Forge_Test"), lot, book, times=2)
    for s in read(book): print(s.bout, s.won)       # Sparred

A row of the book says who fell in which round, when commanders fell, and what each type did to each other, so that a rule can be checked and
not only the winner. `fight_collection.py` draws fights that part the causes.

A forecast that was fitted to armies we would send may know nothing about others. The bot tries out all sorts of armies in its head, so
it has to be right about those as well. Each fight is fought more than once: how often it ends the same way says how much can be foretold.
"""
from __future__ import annotations

import gzip
import json
import math
import random
from collections import Counter
from collections.abc import Iterator, Sequence
from dataclasses import asdict, dataclass, replace
from functools import lru_cache
from pathlib import Path

from ..battles import battle_ledger, matchups, quick_battle, staged_battles
from ..battles.staged_battles import LEFT, Fight, Squad, Stage
from ..dominions import game_tables, order_codes
from . import army_drills

NATIONS = (50, 51, 52, 53, 56, 57, 58, 60, 61, 62, 63, 64, 66, 67, 68, 69, 70, 71, 72, 75, 76, 80, 81)
GOLD = 80, 900                  # what an army costs, from a first party to a late one
UNEVEN = 0.7                    # how far apart the two sides are, as the spread of a logarithm
GARRISONS = 0.6                 # so many of the foes are garrisons that were met in games, the others are random too
MOST = 80                       # soldiers of one type
LEADS = 50                      # soldiers that one of our commanders can lead
SHOOTING = 0.7                  # of the squads that can shoot, so many are told to
WET = {"aquatic", "amphibian only"}
MARCH = "attack", "hold and attack"
AIMS = "closest", "closest", "closest", "rearmost", "commanders", "archers", "cavalry"
CAPTAIN = 34


@dataclass(frozen=True)
class Bout:
    ours: tuple[Squad, ...]
    leaders: int
    theirs: tuple[tuple[int, int], ...]             # type and number
    chiefs: tuple[int, ...]
    captains: tuple[int, ...] = ()                  # the types of ours who lead, in place of so many plain ones
    front: int = 0                                  # so many of them, the last ones, fight in front
    group: str = "any orders"

    def fight(self) -> Fight:
        return Fight(list(self.ours), [Squad(k, n) for k, n in self.theirs], wild=True, chiefs=list(self.chiefs), leaders=self.leaders,
                     captains=list(self.captains), front=self.front)

    def sides(self) -> tuple[list[quick_battle.Group], list[quick_battle.Group]]:
        """As the fight model wants them."""
        foes = [quick_battle.wild(k, n) for k, n in self.theirs] + [quick_battle.chief(k, n) for k, n in Counter(self.chiefs).items()]
        return forces(self.ours, self.leaders), foes


@dataclass(frozen=True)
class Sparred:
    number: int                 # the same for the same fight, fought again
    bout: Bout
    won: bool
    kept: float                 # the share of our gold that lived
    dominion: bool = True      # whether the land had ours


def forces(squads: Sequence[Squad], leaders: int) -> list[quick_battle.Group]:
    return [quick_battle.Group(s.kind, s.count, s.x, s.order, s.target) for s in squads] + [quick_battle.chief(CAPTAIN, leaders)]


@lru_cache(None)
def soldiers(nation: int) -> tuple[int, ...]:
    """Whom it can hire and send over land."""
    n = game_tables.nation(nation)
    every = dict.fromkeys([*n.troops, *n.home_troops])
    return tuple(k for k in every if game_tables.gold(k) > 0 and not WET & set(game_tables.kind(k).abilities))


def basket(dice: random.Random, gold: float, pool: Sequence[int]) -> dict[int, int]:
    """One to four types, and the gold split between them by chance."""
    kinds = dice.sample(list(pool), min(len(pool), dice.choice((1, 2, 2, 3, 3, 4))))
    parts = [dice.expovariate(1) for _ in kinds]
    return {k: min(MOST, max(1, round(gold * p / sum(parts) / game_tables.gold(k)))) for k, p in zip(kinds, parts)}


def _drawn_up(dice: random.Random, kind: int, count: int) -> Squad:
    far, flies = matchups.shoots(kind), game_tables.kind(kind).flies
    order = "fire" if far and dice.random() < SHOOTING else dice.choice((*MARCH, "fly and attack") if flies else MARCH)
    x, y = dice.randint(-12, 16), dice.randint(-order_codes.SQUAD_Y, order_codes.SQUAD_Y)
    return Squad(kind, count, dice.choice(list(order_codes.FORMATIONS)), x, y, order, dice.choice(AIMS))


def draw(dice: random.Random, many: int) -> list[Bout]:
    met, out = [g for g in army_drills.garrisons() if g.troops], []
    while len(out) < many:
        if dice.random() < GARRISONS:
            g = dice.choice(met)
            theirs, chiefs = tuple(g.troops), tuple(g.chiefs)
        else:
            gold = math.exp(dice.uniform(*map(math.log, GOLD)))
            theirs = tuple(basket(dice, gold, soldiers(dice.choice(NATIONS))).items())
            chiefs = (CAPTAIN,) * dice.randint(1, 3)
        worth = sum(game_tables.gold(k) * n for k, n in theirs)
        gold = min(GOLD[1] * 1.5, max(GOLD[0] / 2, worth * math.exp(dice.gauss(0, UNEVEN))))
        ours = []
        for kind, n in basket(dice, gold, soldiers(dice.choice(NATIONS))).items():
            parts = (n,) if n < 12 or n <= LEADS and dice.random() < 0.7 else (n // 2, n - n // 2)
            ours += [_drawn_up(dice, kind, p) for p in parts]
        out.append(Bout(tuple(ours), _enough(ours, dice.choice((1, 1, 2, 3))), theirs, chiefs))
    return out


def _enough(squads: Sequence[Squad], leaders: int) -> int:
    """So many commanders, or as many more as it takes to lead everybody. The squads are shared out as staged_battles.py does it."""
    def led(n: int) -> bool:
        return all(sum(s.count for s in squads[i::n]) <= LEADS and len(squads[i::n]) <= staged_battles.HEAD for i in range(n))
    return next(n for n in range(leaders, leaders + len(squads) + 1) if led(n))


def spar(world: Path, bouts: Sequence[Bout], book: Path, times: int = 1, workers: int = 3, dominion: bool = True) -> Iterator[int]:
    """Fight whatever is not in the *book* yet, and say after every month how many are done. Logs are kept beside the book. *dominion*: whether the lands
    have ours; a book holds only one of the two."""
    logs = book.with_suffix("")
    logs.mkdir(parents=True, exist_ok=True)
    places = logs / f"{world.name}.places"
    stage = Stage(world, exact=False, pairs=json.loads(places.read_text("utf-8")) if places.exists() else None, dominion=dominion)
    places.write_text(json.dumps(stage.pairs), "utf-8")
    staged_battles.same_stage(_rows(book), dominion)
    done = {(r["number"], r["time"]) for r in _rows(book)}
    jobs = [(i, t) for t in range(times) for i in range(len(bouts)) if (i, t) not in done]
    staged_battles.AT_ONCE, count = workers, 0
    with book.open("a", encoding="utf-8") as out:
        for month in stage.months([bouts[i].fight() for i, _ in jobs]):
            for at, result in month:
                if result is None:
                    continue
                (i, t), b = jobs[at], result.battle
                fell = [(name, side, n) for (name, side), n in b.fallen().items()]
                heads = {c.unit.number for c in b.leaders}
                falls = [Counter(f"{b.owner.get(who, '') or b.whose(name, who)}{'/chief' if who in heads else ''}/{name}" for name, who, *_ in q.deaths) for q in b.rounds]
                told = battle_ledger.ledger(b)
                name = {x["id"]: (x["side"], x["name"], bool(x["commander"])) for x in told["types"]}
                deeds = [[*name.get(d["by"], ("", "", False)), *name[d["to"]], d["how"], d["means"], d["blows"], d["hits"], d["damage"], d["kills"]] for d in told["deeds"]]
                casts = Counter(f"{name[c['by']][0]}/{c['spell']}" for c in told["casts"])
                out.write(json.dumps({"number": i, "time": t, "bout": asdict(bouts[i]), "won": b.winner == LEFT, **staged_battles.mark(stage.dominion),
                                      "start": {s: dict(c) for s, c in b.start.items()}, "fell": fell, "falls": falls,
                                      "ran": [q.routed for q in b.rounds], "deeds": deeds, "casts": casts, "sure": told["sure"]["damage"]}) + "\n")
                with gzip.open(logs / f"{i}_{t}.gz", "wt", encoding="utf-8") as z:
                    z.write("\n".join(b.lines))
                count += 1
            out.flush()
            yield count


def _rows(book: Path) -> list[dict]:
    return [json.loads(line) for line in book.read_text("utf-8").splitlines()] if book.exists() else []


def _came(squads: Sequence[Squad], start: dict[str, int]) -> tuple[Squad, ...]:
    """Those who really fought. A commander leads only so many, and whoever is over stays at home."""
    left, out = dict(start), []
    for s in squads:
        name = game_tables.kind(s.kind).name
        n = min(s.count, left.get(name, 0)) if name in start else s.count
        left[name] = left.get(name, 0) - n
        out.append(replace(s, count=n))
    return tuple(s for s in out if s.count)


def read(book: Path) -> list[Sparred]:
    out = []
    for r in _rows(book):
        b = r["bout"]
        ours = _came([Squad(**s) for s in b["ours"]], r["start"].get("attacker", {}))
        bout = Bout(ours, b["leaders"], tuple(map(tuple, b["theirs"])), tuple(b["chiefs"]), tuple(b.get("captains", ())), b.get("front", 0), b.get("group", ""))
        price = {game_tables.kind(s.kind).name: game_tables.gold(s.kind) for s in bout.ours}
        whole = sum(n * price.get(name, 0) for name, n in r["start"].get("attacker", {}).items())
        dead = sum(n * price.get(name, 0) for name, side, n in r["fell"] if side == "attacker")
        out.append(Sparred(r["number"], bout, r["won"], 1 - dead / whole if whole else 0.0, r["dominion"]))
    return out
