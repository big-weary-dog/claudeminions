"""What became of everybody who was ever bought: a month's recruits of one type are followed until they die.

    follow(recording)       # one row for each type and month they were recruited in

A turn file has no date of recruiting, and the game gives the number of a dead soldier to the next recruit at once. So a unit counts as new if its
number was not there a month ago, or belonged to somebody with more experience or to a dead one of another type. If a dead one of the same type had
it, or a living one of another, the queues decide: a recruit who was due is new, else the same one is back from death or has another shape. Whoever
is new and was not due came without being bought: "joined".
"""
from __future__ import annotations

from collections import Counter

from ..dominions import game_tables
from . import month_data
from .recording import Recording


def follow(game: Recording) -> list[dict]:
    """"from" says how they came: "start", "bought" or "joined". "alive" and "fallen" have a number for each month since: how many are there when it
    begins, and how many have died in battle up to then. Whoever is in neither was lost in another way."""
    months, rows, belongs, before = len(game.months), {}, {}, {}
    for i in range(months):
        f = game.seen(i).orders
        heads = {c.unit.number for c in f.commanders}
        now = {u.number: (u.kind, f.experience(u), u.province) for u in f.units.values() if u.owner == f.nation and not u.rider}
        dead = {number for b in (game.months[i - 1].get("battles", []) if i else []) for r in b.rounds for _, number, *_ in r.deaths}
        due = _due(game, i) if i else Counter()
        sure = {n for n, (kind, learnt, _) in now.items() if n not in before or learnt < before[n][1] or n in dead and kind != before[n][0]}
        new: dict[int, str] = {}
        for n in sorted(now, key=lambda n: n not in sure):          # those surely new take their places in the queues first
            kind, _, land = now[n]
            wanted = due[land, kind, n in heads] > 0
            if n in sure or wanted and (n in dead or kind != before[n][0]):
                due[land, kind, n in heads] -= wanted
                new[n] = "start" if not i else "bought" if wanted else "joined"
        fallen = Counter(belongs[n] for n in dead if n in belongs and (n not in now or n in new))
        belongs = {n: row for n, row in belongs.items() if n in now and n not in new}
        for n, how in new.items():
            kind = now[n][0]
            key = belongs[n] = kind, n in heads, max(0, i - 1), how
            row = rows.setdefault(key, {"kind": kind, "chief": n in heads, "month": game.months[max(0, i - 1)]["month"], "from": how, "count": 0, "since": i,
                                        "gold": game_tables.gold(kind, n in heads) if how == "bought" else 0, "alive": [], "fallen": []})
            row["count"] += 1
        there = Counter(belongs.values())
        for key, row in rows.items():
            row["alive"].append(there[key])
            row["fallen"].append((row["fallen"] or [0])[-1] + fallen[key])
        before = now
    return list(rows.values())


def _due(game: Recording, i: int) -> Counter:
    """Whom the queues of the month before promised for month *i*: (land, type, as a commander) -> how many."""
    view, _ = game.ordered(i - 1)
    out: Counter = Counter()
    for land in view.mine:
        told = month_data.recruiting(view, land, game.seen(i))
        for part in ("commanders", "troops"):
            for kind, arrive, _ in told[part]:
                out[land, kind, part == "commanders"] += arrive
    return out
