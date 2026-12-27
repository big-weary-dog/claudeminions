"""What staged fights say about the orders the bot gives and the soldiers it buys."""
from __future__ import annotations

from collections import Counter, defaultdict

import numpy as np

from ...battles import quick_battle, unit_roles
from ...battles.battle_forecast import RAW
from .fights import sides, squads
from .odds import MANY
from .stats import Cases, Row, average, ratio

def orders(drills: list[dict]) -> list[Row | None]:
    """Staged fights that differ only in what one squad was told."""
    lots = defaultdict(dict)
    for d in drills:
        army, words = squads(d["army"]), d["army"].split(", ")
        for i, s in enumerate(army):
            rest = *words[:i], (s.kind, s.count), *words[i + 1:]
            lots[rest, d["foe"]][s.order, s.target, s.formation] = d
    told = lambda part: (unit_roles.ORDERS[part].order, unit_roles.ORDERS[part].target, unit_roles.ORDERS[part].formation)      # noqa: E731
    sets = [(unit_roles.role(next(x[0] for x in rest if type(x) is tuple)), foe, lot) for (rest, foe), lot in lots.items() if len(lot) > 1]
    plain, rows = told("line"), []
    for part in unit_roles.ORDERS:
        some = [(foe, lot) for p, foe, lot in sets if p == part and told(part) in lot]
        if not some:
            continue
        c = Cases(foe for foe, _ in some)
        chosen = [lot[told(part)]["won"] for _, lot in some]
        rest = [np.mean([d["won"] for k, d in lot.items() if k != told(part)]) for _, lot in some]
        rows.append(c.row("Orders", f"won with the chosen ones, {part}", average(chosen), average(rest), None, fitted=True, note="baseline: the others tried"))
    some = [(p, foe, lot) for p, foe, lot in sets if told(p) != plain and told(p) in lot and plain in lot]
    if some:
        c = Cases(foe for _, foe, _ in some)
        gain = np.array([float(lot[told(p)]["won"]) - lot[plain]["won"] for p, _, lot in some])
        rows.append(c.row("Orders", "wins gained over plain ones", average(gain), 0.0, 0.1, fitted=True, form="{:+.0%}", note="hold, then attack the closest"))
    some = [(p, foe, lot) for p, foe, lot in sets if len(lot) >= MANY]
    if some:
        c = Cases(foe for _, foe, _ in some)
        picked = [max(lot.values(), key=lambda d: quick_battle.outlook(*sides(d)).edge)["won"] for _, _, lot in some]
        rows.append(c.row("Orders", "won if picked by playing through", average(picked), average([np.mean([d["won"] for d in lot.values()]) for *_, lot in some]),
                          None, fitted=True, note="baseline: any of them"))
    return rows


def purchases(drills: list[dict]) -> list[Row | None]:
    """Books in which armies of one price raced each other: does our estimate prefer the ones that win?"""
    books, rows = defaultdict(lambda: defaultdict(list)), []
    for d in drills:
        books[d["book"]][d["foe"]].append(d)
    lots = []
    for book in books.values():
        alike = Counter((tuple((s.count, s.kind) for s in squads(d["army"])), foe) for foe, lot in book.items() for d in lot)
        if max(alike.values()) == 1:                                    # no army came twice with other orders
            lots += [(foe, lot) for foe, lot in book.items() if len(lot) >= MANY]
    if not lots:
        return []
    c, best, first, pairs, total = Cases(foe for foe, _ in lots), [], [], [], []
    for _, lot in lots:
        odds = np.array([RAW.parts(*sides(d))[0] for d in lot])
        won = np.array([d["won"] for d in lot], bool)
        best.append(won[odds.argmax()])
        first.append(won.mean())
        apart = odds[won][:, None] - odds[~won][None, :]
        pairs.append((apart > 0).sum() + 0.5 * (apart == 0).sum())
        total.append(apart.size)
    rows.append(c.row("Recruiting", "better army of two rated higher", ratio(pairs, total), 0.5, 0.85, cases=int(sum(total)), fitted=True,
                      note="what one capital can buy in two months, the same enemy"))
    rows.append(c.row("Recruiting", "won by the purchase rated best", average(best), average(first), 0.9, fitted=True, note="baseline: any purchase"))
    return rows
