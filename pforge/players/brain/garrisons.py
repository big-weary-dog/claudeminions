"""What we know about who stands in a land: from scouts' reports, and to a man from battles.

Measured against the truth in 1,281 reports: the number in a report is never further from the truth than the margin stated with it
(50% from next door, 30% with a scout inside, 10% with a spy), anything within the margin is as likely, and one month says nothing
about the error of the next. So every report draws a bottom and a top, and the truth lies between the highest bottom and the lowest top.
Independents hardly ever change: 3 in 100 do in a month, mostly because somebody fought them. A report that cannot be true
together with the older ones therefore means that things have changed, and we start again from there.
"""
from __future__ import annotations

import math
from collections import Counter
from functools import lru_cache

from .. import gamedata, matchup
from .month import Month
from .parts import Part

USUAL, SPREAD = 58, 0.5         # independent garrisons: the middle one, and how far (as a logarithm) they stray from it
ROUNDED = 5                     # reports come in tens
STEPS = 60


@lru_cache(4096)
def between(low: float, high: float, looks: int) -> tuple[float, float]:
    """The likely number of men and how unsure that is, as a share of it."""
    if high - low < 0.5:
        return (low + high) / 2, 0.0
    at = [low + (high - low) * (i + 0.5) / STEPS for i in range(STEPS)]
    chance = [x ** -(looks + 1) * math.exp(-(math.log(x / USUAL) / SPREAD) ** 2 / 2) for x in at]
    mean = sum(x * c for x, c in zip(at, chance)) / sum(chance)
    return mean, math.sqrt(sum((x - mean) ** 2 * c for x, c in zip(at, chance)) / sum(chance)) / mean


def bounds(units: int, margin: int) -> tuple[float, float]:
    if margin <= 0:                                         # scrying counts them
        return units, units
    return max(1, (units - ROUNDED) / (1 + margin / 100)), max(1, (units + ROUNDED) / (1 - margin / 100))


def report(row: dict | None, holder: int | None, units: int, margin: int, turn: int) -> dict:
    """What we know once this month's report is in. *row* is what we knew, and stays as it is."""
    low, high = bounds(units, margin)
    new = {"holder": holder, "low": low, "high": high, "looks": 1, "mean": units, "turn": turn}
    if not isinstance(row, dict) or row["holder"] != holder or (holder or 0) > 4 and turn - row["turn"] > 8:
        return new
    if row["turn"] == turn:
        return row
    if (holder or 0) <= 4:
        if max(low, row["low"]) > min(high, row["high"]) + 0.5:
            return new
        low, high = max(low, row["low"]), max(row["low"], low, min(high, row["high"]))
    looks = min(row["looks"] + 1, 6 if (holder or 0) > 4 else 99)
    return row | {"low": low, "high": high, "looks": looks, "mean": row["mean"] + (units - row["mean"]) / looks, "turn": turn}


def met(battle) -> dict | None:
    """Which independents are left after they beat us off, by type. None if the turn file does not say who took part.

    Checked against the truth: see docs/PLAYERS.md. The armies of other nations march on, so they are not worth noting."""
    foe = battle.winner
    if foe is None or not 0 <= foe <= 4 or not battle.certain:
        return None
    gone = {n for r in battle.rounds for _, n, *_ in r.deaths}
    left = [u.kind for u in battle.units if u.owner == foe and u.number not in gone]
    side = "attacker" if battle.attacker == foe else "defender"
    mounts = {gamedata.kind(k).value(gamedata.MOUNT) for k in {u.kind for u in battle.units}}
    kinds = Counter(k for k in left if k not in mounts)
    names = {gamedata.kind(k).name: k for k in kinds}
    for (name, whose), many in battle.ran.items():          # independents who run away never come back
        if whose == side and (k := names.get(name) or names.get(name.split(" the ")[-1])):
            kinds[k] -= many
    kinds = +kinds
    many = sum(kinds.values())
    return {"holder": foe, "low": many, "high": many, "looks": 1, "mean": many, "turn": 0,
            "kinds": {str(k): n for k, n in kinds.items()}} if many else None


def estimate(row: dict) -> tuple[float, float]:
    """How many men probably stand there, riders counted once, and how unsure that is, as a share of it."""
    if (row["holder"] or 0) > 4:
        return row["mean"], 1 / row["looks"]                # armies come and go: an average, and no trust in a single month
    return between(row["low"], row["high"], row["looks"])


def garrison(view, land: int, units: float | None = None) -> dict[int, float]:
    """Who stands there, by type, as far as scouts can tell: they name the types and guess how many there are in all.

    Those we know to be easier or harder than their equipment says count for less or more."""
    now = view.reports.get(land)
    kinds = [k for k in now.scouted.kinds if not gamedata.kind(k).mage] if now and now.scouted else []
    units = view.averages.get(land, now.scouted.units) if kinds and units is None else units
    if kinds and (met := view.counted.get(land)):
        return matchup.riders({k: units * n / sum(met.values()) * matchup.KNOWN.get(k, 1) for k, n in met.items() if not gamedata.kind(k).mage})
    return matchup.riders({k: units / len(kinds) * matchup.KNOWN.get(k, 1) for k in kinds})


def prey(view, start: int, aim: int = 0) -> dict[int, float]:
    """The sort of enemy that soldiers raised in *start* will meet: those around it, and as many again of those we gather for."""
    near = {n for m in (start, *view.near(start)) for n in view.near(m)} - set(view.mine)
    lands = [g for n in near if (view.holders.get(n) or 0) <= 4 and (g := garrison(view, n))] \
        or [g for m in view.mine for n in view.near(m) if n not in view.mine and (g := garrison(view, n))]
    out: Counter = Counter()
    for g, weight in [(g, 1 / len(lands)) for g in lands] + ([(g, 1)] if aim and (g := garrison(view, aim)) else []):
        whole = sum(g.values())
        out.update({k: weight * n / whole for k, n in g.items()} if whole else {})
    return dict(out)


GARRISONS = Part("garrisons", "how many stand in a land, from every report about it so far", scores="Scouting", keeps=("seen", "guard"))


@GARRISONS.version("narrowed")
def remember(m: Month) -> None:
    """Put this month's reports together with what we knew. Leaves `view.averages`, `view.unsure` and `view.counted` for everybody."""
    view, memory = m.view, m.memory
    seen, turn = memory.setdefault("seen", {}), view.orders.turn
    for n, now in view.reports.items():
        if n in view.mine or not now.scouted:
            continue
        old = seen.get(str(n))
        old = old if isinstance(old, dict) else None        # older saves kept a list
        holder, last = (old["holder"], old["turn"]) if old else (now.holder, 0)
        guard = memory.get("guard", {})
        if holder != now.holder:
            guard.pop(str(n), None)                     # someone else stands there now
        elif str(n) in guard and last != turn:
            guard[str(n)] *= 0.85                       # a lost battle counts for less every month that scouts look again
            if guard[str(n)] < 100:
                del guard[str(n)]
        seen[str(n)] = report(old, now.holder, now.scouted.units, now.scouted.accuracy, turn)
    known = {int(n): row for n, row in seen.items() if isinstance(row, dict)}
    guess = {n: estimate(row) for n, row in known.items()}
    view.averages, view.unsure = {n: men for n, (men, _) in guess.items()}, {n: off for n, (_, off) in guess.items()}
    view.counted = {n: {int(k): many for k, many in row["kinds"].items()} for n, row in known.items() if "kinds" in row}
